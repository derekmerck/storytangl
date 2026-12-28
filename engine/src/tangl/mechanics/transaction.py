from __future__ import annotations

from collections.abc import Callable, Container, Iterable, Mapping, MutableMapping
from dataclasses import dataclass, field
from functools import partial
from typing import ClassVar, Protocol, TypeVar
from uuid import UUID

from pydantic import Field

from tangl.core import Entity, Registry, Token
from tangl.core.bases import BaseModelPlus
from tangl.story.concepts.asset import HasDiscreteAssets
from tangl.story.concepts.asset.wallet import AssetKey

from .assembly import ComponentManager


class TransactionCheck(BaseModelPlus):
    """Pure preflight result for one transaction offer or commitment."""

    accepted: bool
    reason: str | None = None

    @classmethod
    def accept(cls) -> "TransactionCheck":
        return cls(accepted=True)

    @classmethod
    def reject(cls, reason: str) -> "TransactionCheck":
        return cls(accepted=False, reason=reason)


class TransactionReceipt(BaseModelPlus):
    """Plain result data from accepting an ephemeral transaction offer."""

    offer_label: str | None = None
    commitment_labels: list[str] = Field(default_factory=list)
    details: list[object] = Field(default_factory=list)


class TransactionRollbackError(RuntimeError):
    """Raised when rollback fails while recovering from a commit error."""


class TransactionCommitment(Protocol):
    """One ordered, rollback-capable writeback leg inside a transaction offer."""

    label: str

    def can_commit(self) -> TransactionCheck:
        ...

    def commit(self) -> object | None:
        ...

    def rollback(self) -> None:
        ...


SpecT = TypeVar("SpecT")
Number = int | float
_PLAN_MISSING = object()


class TransactionHandler(Protocol[SpecT]):
    """Structural protocol for helpers that produce validated transaction offers."""

    def get_transaction_offers(self, spec: SpecT) -> Iterable["TransactionOffer"]:
        ...


@dataclass
class CallbackCommitment:
    """Domain-local commitment backed by explicit preflight, apply, and undo callbacks."""

    label: str
    apply: Callable[[], object | None]
    can_apply: Callable[[], TransactionCheck | bool] | None = None
    undo: Callable[[], None] | None = None
    _committed: bool = False

    def can_commit(self) -> TransactionCheck:
        if self.can_apply is None:
            return TransactionCheck.accept()
        result = self.can_apply()
        if isinstance(result, bool):
            return (
                TransactionCheck.accept()
                if result
                else TransactionCheck.reject("rejected")
            )
        return result

    def commit(self) -> object | None:
        check = self.can_commit()
        if not check.accepted:
            raise ValueError(check.reason or f"{self.label} rejected")
        detail = self.apply()
        self._committed = True
        return detail

    def rollback(self) -> None:
        if not self._committed:
            return
        if self.undo is not None:
            self.undo()
        self._committed = False


def _unwind(
    undos: list[tuple[str, Callable[[], None]]],
    *,
    cause: BaseException | None = None,
) -> None:
    """Undo everything, last first, and only then report what couldn't be undone."""
    failures: list[tuple[str, Exception]] = []
    while undos:
        label, undo = undos.pop()
        try:
            undo()
        except Exception as failure:
            failures.append((label, failure))
    if not failures:
        return
    labels = ", ".join(label for label, _ in failures)
    error = TransactionRollbackError(f"transaction rollback failed for: {labels}")
    if cause is not None:
        error.add_note(f"original commit error: {cause!r}")
    for label, failure in failures:
        error.add_note(f"{label}: {failure!r}")
    raise error from cause


class _Refused(ValueError):
    """One leg's reason for refusing the whole settlement."""

    def __init__(self, label: str, reason: str) -> None:
        super().__init__(reason)
        self.label = label
        self.reason = reason


@dataclass
class _Settlement:
    """Legs that shift holdings, judged by where they end up and made as one.

    ``_undo`` holds one step back for every write, so undoing never asks a
    holder's permission to have what it had.
    """

    legs: list
    _undo: list[tuple[str, Callable[[], None]]] = field(default_factory=list, init=False)

    @property
    def label(self) -> str:
        return ", ".join(leg.label for leg in self.legs)

    def _judge(self) -> None:
        """Raise :class:`_Refused` unless the outcome is one every holder accepts."""
        raise NotImplementedError

    def _make(self) -> list[Mapping[str, object]]:
        """Write the outcome and return one detail for each leg."""
        raise NotImplementedError

    def refusal(self) -> tuple[str, str] | None:
        try:
            self._judge()
        except _Refused as refused:
            return refused.label, refused.reason
        return None

    def commit(self) -> list[Mapping[str, object]]:
        if refusal := self.refusal():
            raise ValueError(refusal[1])
        try:
            return self._make()
        except Exception as exc:
            _unwind(self._undo, cause=exc)
            raise

    def rollback(self) -> None:
        _unwind(self._undo)


class _SettledLeg:
    """A leg that can also be made alone, as a settlement of one."""

    settles_by: ClassVar[type[_Settlement]]
    _settlement: _Settlement | None = None

    def can_commit(self) -> TransactionCheck:
        refusal = self.settles_by([self]).refusal()
        return TransactionCheck.reject(refusal[1]) if refusal else TransactionCheck.accept()

    def commit(self) -> Mapping[str, object]:
        self._settlement = self.settles_by([self])
        return self._settlement.commit()[0]

    def rollback(self) -> None:
        if self._settlement is not None:
            self._settlement.rollback()
            self._settlement = None


@dataclass
class TransactionOffer:
    """Ephemeral, preflighted promise to apply ordered commitments.

    Legs that shift holdings (:class:`CountableTransferCommitment`,
    :class:`AssetMoveCommitment`, :class:`CatalogAssetCommitment`, and
    :class:`ComponentAssignmentCommitment`) are judged together, by what every
    holder would have once all of them are made. Their order doesn't matter: a
    purse may be paid before it pays, and two parts may trade places in a slot
    with room for one. Every other commitment is judged and made in the order
    given.

    Offers deliberately carry live objects and rollback callbacks. They are not
    persistence records; serialize the originating spec and returned receipt instead.
    """

    label: str | None = None
    commitments: list[TransactionCommitment] = field(default_factory=list)

    guard_unstructure: ClassVar[bool] = True

    def _steps(self) -> list[tuple[TransactionCommitment | _Settlement, list[int]]]:
        """What to run, in order, with the commitments each step answers for.

        Legs that shift holdings are settled together, where the first of them
        stood. Everything else runs by itself, in the order given.
        """
        steps: list[tuple[TransactionCommitment | _Settlement, list[int]]] = []
        settling: dict[type[_Settlement], list[int]] = {}
        for index, commitment in enumerate(self.commitments):
            kind = getattr(commitment, "settles_by", None)
            if kind is None:
                steps.append((commitment, [index]))
            elif kind in settling:
                settling[kind].append(index)
            else:
                settling[kind] = [index]
                steps.append((kind([]), settling[kind]))
        for step, indices in steps:
            if isinstance(step, _Settlement):
                step.legs = [self.commitments[index] for index in indices]
        return steps

    def can_accept(self) -> TransactionCheck:
        """Whether the whole offer can go through. Never writes."""
        planned_deltas: dict[object, Number] = {}
        unkeyed_value_delta_seen = False
        for step, _indices in self._steps():
            label = step.label
            if isinstance(step, _Settlement):
                refusal = step.refusal()
                if refusal is None:
                    continue
                label, reason = refusal
                check = TransactionCheck.reject(reason)
            elif isinstance(
                step,
                (ValueDeltaCommitment, MappingDeltaCommitment, StatDeltaCommitment),
            ):
                if isinstance(step, ValueDeltaCommitment) and step.planning_key is None:
                    if unkeyed_value_delta_seen:
                        prefix = f"{label}: " if label else ""
                        return TransactionCheck.reject(
                            prefix + "multiple unkeyed value deltas require planning_key"
                        )
                    unkeyed_value_delta_seen = True
                check = step.can_commit_with_plan(planned_deltas)
            else:
                check = step.can_commit()
            if not check.accepted:
                prefix = f"{label}: " if label else ""
                return TransactionCheck.reject(prefix + (check.reason or "rejected"))
        return TransactionCheck.accept()

    def accept(self) -> TransactionReceipt:
        """Make every commitment, or raise and leave everything as it was."""
        check = self.can_accept()
        if not check.accepted:
            raise ValueError(check.reason or "transaction offer rejected")

        applied: list[TransactionCommitment | _Settlement] = []
        details: dict[int, object] = {}
        try:
            for step, indices in self._steps():
                applied.append(step)
                detail = step.commit()
                results = detail if isinstance(step, _Settlement) else [detail]
                details.update(zip(indices, results, strict=True))
        except Exception as exc:
            _unwind([(step.label, step.rollback) for step in applied], cause=exc)
            raise

        return TransactionReceipt(
            offer_label=self.label,
            commitment_labels=[commitment.label for commitment in self.commitments],
            details=[details[index] for index in sorted(details) if details[index] is not None],
        )


class CountableHolder(Protocol):
    """Minimal fungible-wallet surface used by countable transfer commitments."""

    def can_give_countable(
        self,
        asset_label: AssetKey,
        amount: int,
        receiver: object | None = None,
    ) -> bool:
        ...

    def can_receive_countable(
        self,
        asset_label: AssetKey,
        amount: int,
        giver: object | None = None,
    ) -> bool:
        ...

    def spend_countable(self, asset_label: AssetKey, amount: int) -> None:
        ...

    def gain_countable(self, asset_label: AssetKey, amount: int) -> None:
        ...


class AssetHolder(Protocol):
    """Minimal discrete-asset holder surface for move/create commitments."""

    def get_asset(self, label: str) -> Entity | None:
        ...

    def get_asset_key(self, asset: Entity | str) -> str | None:
        ...

    def can_give_asset(
        self,
        asset: Entity,
        receiver: object | None = None,
    ) -> bool:
        ...

    def can_receive_asset(
        self,
        asset: Entity,
        giver: object | None = None,
    ) -> bool:
        ...

    def add_asset(self, asset: Entity, *, label: str | None = None) -> None:
        ...

    def remove_asset(self, asset: Entity | str) -> Entity:
        ...


@dataclass
class ListAssetHolder:
    """Adapter that exposes an ordered entity list as a discrete asset holder.

    The adapter does not own persistence or graph membership. It is a
    transaction-facing view over a domain list, useful when a mechanic wants to
    preserve list order for UI projection while using `AssetMoveCommitment` or
    `CatalogAssetCommitment` for preflight, commit, and rollback.
    """

    items: list[Entity]
    _labels_by_uid: ClassVar[dict[UUID, str]] = {}

    def _item_key(self, item: Entity, label: str | None = None) -> str:
        key = _asset_holder_key(item, label)
        if key is None:
            raise ValueError("List asset holder item requires a label")
        return key

    def _local_label(self, item: Entity) -> str | None:
        return self._labels_by_uid.get(item.uid)

    def _index_of(self, asset: Entity) -> int | None:
        for index, item in enumerate(self.items):
            if item is asset:
                return index
        return None

    def get_asset(self, label: str) -> Entity | None:
        if not label:
            return None
        for item in self.items:
            if label == self._local_label(item):
                return item
            if label == item.get_label():
                return item
            if isinstance(item, Token) and label == item.token_from:
                return item
        return None

    def get_asset_key(self, asset: Entity | str) -> str | None:
        resolved = self.get_asset(asset) if isinstance(asset, str) else asset
        if resolved is None or not self.has_asset(resolved):
            return None
        local = self._local_label(resolved)
        if local is not None:
            return local
        return _asset_holder_key(resolved)

    def can_give_asset(
        self,
        asset: Entity,
        receiver: object | None = None,
    ) -> bool:
        _ = receiver
        return self.has_asset(asset)

    def can_receive_asset(
        self,
        asset: Entity,
        giver: object | None = None,
    ) -> bool:
        _ = asset, giver
        return True

    def add_asset(self, asset: Entity, *, label: str | None = None) -> None:
        key = self._item_key(asset, label)
        existing = self.get_asset(key)
        if existing is not None and existing is not asset:
            raise ValueError(f"List asset holder already contains key: {key}")
        if self._index_of(asset) is None:
            self.items.append(asset)
        if label is not None:
            self._labels_by_uid[asset.uid] = label

    def remove_asset(self, asset: Entity | str) -> Entity:
        resolved = self.get_asset(asset) if isinstance(asset, str) else asset
        if resolved is None:
            raise KeyError(asset)
        index = self._index_of(resolved)
        if index is None:
            key = resolved.get_label() or repr(resolved)
            raise KeyError(f"Unknown list asset holder item: {key}")
        self.items.pop(index)
        self._labels_by_uid.pop(resolved.uid, None)
        return resolved

    def has_asset(self, asset: Entity | str) -> bool:
        if isinstance(asset, str):
            return self.get_asset(asset) is not None
        return any(item is asset for item in self.items)


@dataclass
class ComponentSlotAssetHolder:
    """Expose one component-manager slot as a transaction asset holder.

    Holder labels are live transaction aliases, not constructor-form state.
    Persist durable item identity through the manager's component UUIDs.
    """

    manager: ComponentManager
    slot_name: str

    def _item_key(self, item: Entity, label: str | None = None) -> str:
        key = _asset_holder_key(item, label)
        if key is None:
            raise ValueError("Component slot holder item requires a label")
        return key

    def _local_label(self, item: Entity) -> str | None:
        return self._slot_labels().get(item.uid)

    def _slot_labels(self) -> dict[UUID, str]:
        return self.manager._holder_labels.get(self.slot_name, {})

    def _index_of(self, asset: Entity) -> int | None:
        for index, item in enumerate(self.manager.get_slot(self.slot_name)):
            if item is asset:
                return index
        return None

    def get_asset(self, label: str) -> Entity | None:
        if not label:
            return None
        slot_labels = self._slot_labels()
        for item in self.manager.get_slot(self.slot_name):
            if label == slot_labels.get(item.uid):
                return item
            if label == item.get_label():
                return item
            if isinstance(item, Token) and label == item.token_from:
                return item
        return None

    def get_asset_key(self, asset: Entity | str) -> str | None:
        resolved = self.get_asset(asset) if isinstance(asset, str) else asset
        if resolved is None or not self.has_asset(resolved):
            return None
        local = self._local_label(resolved)
        if local is not None:
            return local
        return _asset_holder_key(resolved)

    def can_give_asset(
        self,
        asset: Entity,
        receiver: object | None = None,
    ) -> bool:
        _ = receiver
        return self.has_asset(asset)

    def can_receive_asset(
        self,
        asset: Entity,
        giver: object | None = None,
    ) -> bool:
        _ = giver
        if self.has_asset(asset):
            return False
        can_accept_registry, _reason = self.manager.can_accept_component_registry(asset)
        if not can_accept_registry:
            return False
        can_assign, _reason = self.manager.can_assign(self.slot_name, asset)
        return can_assign

    def add_asset(self, asset: Entity, *, label: str | None = None) -> None:
        key = self._item_key(asset, label)
        existing = self.get_asset(key)
        if existing is not None and existing is not asset:
            raise ValueError(f"Component slot holder already contains key: {key}")

        if self._index_of(asset) is not None:
            raise ValueError("Component is already assigned to this slot")
        self.manager.assign(self.slot_name, asset)
        if label is not None:
            self.manager._holder_labels.setdefault(self.slot_name, {})[asset.uid] = label

    def remove_asset(self, asset: Entity | str) -> Entity:
        resolved = self.get_asset(asset) if isinstance(asset, str) else asset
        if resolved is None:
            raise KeyError(asset)
        index = self._index_of(resolved)
        if index is None:
            key = resolved.get_label() or repr(resolved)
            raise KeyError(f"Unknown component slot holder item: {key}")
        self.manager.unassign(self.slot_name, resolved)
        self._slot_labels().pop(resolved.uid, None)
        return resolved

    def has_asset(self, asset: Entity | str) -> bool:
        if isinstance(asset, str):
            return self.get_asset(asset) is not None
        return any(item is asset for item in self.manager.get_slot(self.slot_name))

    def all_items(self) -> list[Entity]:
        return list(self.manager.get_slot(self.slot_name))


class StatLike(Protocol):
    """Minimal stat surface for transaction-backed stat deltas."""

    fv: float


@dataclass
class _CountSettlement(_Settlement):
    """Settle what each holder gains or loses of each asset, once, as one net amount."""

    def _nets(self) -> list[tuple[str, CountableHolder, AssetKey, int, object | None]]:
        nets: dict[tuple[int, AssetKey], int] = {}
        parties: dict[tuple[int, AssetKey], tuple[str, CountableHolder, list[object]]] = {}
        for leg in self.legs:
            for holder, other, amount in (
                (leg.giver, leg.receiver, -leg.amount),
                (leg.receiver, leg.giver, leg.amount),
            ):
                key = (id(holder), leg.asset_label)
                nets[key] = nets.get(key, 0) + amount
                _, _, others = parties.setdefault(key, (leg.label, holder, []))
                if not any(other is known for known in others):
                    others.append(other)
        return [
            (label, holder, key[1], nets[key], others[0] if len(others) == 1 else None)
            for key, (label, holder, others) in parties.items()
        ]

    def _judge(self) -> None:
        for leg in self.legs:
            if leg.amount < 0:
                raise _Refused(leg.label, "amount must be non-negative")
        for label, holder, asset, net, other in self._nets():
            if net < 0 and not holder.can_give_countable(asset, -net, other):
                raise _Refused(label, "giver cannot provide countable asset")
            if net > 0 and not holder.can_receive_countable(asset, net, other):
                raise _Refused(label, "receiver cannot accept countable asset")

    def _make(self) -> list[Mapping[str, object]]:
        for label, holder, asset, net, _other in sorted(self._nets(), key=lambda row: row[3] > 0):
            if net < 0:
                holder.spend_countable(asset, -net)
                self._undo.append((label, partial(holder.gain_countable, asset, -net)))
            elif net > 0:
                holder.gain_countable(asset, net)
                self._undo.append((label, partial(holder.spend_countable, asset, net)))
        return [
            {"kind": "countable_transfer", "asset": leg.asset_label, "amount": leg.amount}
            for leg in self.legs
        ]


@dataclass
class CountableTransferCommitment(_SettledLeg):
    """Transfer one fungible asset count between two holders."""

    settles_by = _CountSettlement

    giver: CountableHolder
    receiver: CountableHolder
    asset_label: AssetKey
    amount: int
    label: str = "transfer countable"


def _asset_holder_key(asset: Entity, label: str | None = None) -> str | None:
    if label is not None:
        return label
    key = asset.get_label()
    if key:
        return key
    if isinstance(asset, Token) and asset.token_from:
        return asset.token_from
    return None


def _holder_id(holder: AssetHolder) -> object:
    """What two holders share when they are views of the same holdings."""
    if isinstance(holder, ComponentSlotAssetHolder):
        return id(holder.manager), holder.slot_name
    if isinstance(holder, ListAssetHolder):
        return id(holder.items)
    return id(holder)


@dataclass
class _Departure:
    """One thing leaving one holder."""

    label: str
    holder: AssetHolder
    item: Entity


@dataclass
class _Arrival:
    """One thing coming to one holder, under ``key`` if the holder goes by keys."""

    label: str
    holder: AssetHolder
    item: Entity
    giver: AssetHolder | None = None
    name: str | None = None
    key: str | None = None
    validate: bool = False


@dataclass
class _HoldingSettlement(_Settlement):
    """Settle discrete holdings: everything leaves first, and then everything arrives.

    A slot manager is asked about the arrangement it would end with. Any other
    holder is asked about each arrival by itself, before the trade and again as
    it is made, because its own rule can only see what it holds at the time.
    """

    def _plan(self) -> tuple[list[_Departure], list[_Arrival]]:
        departures: list[_Departure] = []
        arrivals: list[_Arrival] = []
        for leg in self.legs:
            departures += leg.departures()
        for leg in self.legs:
            gone = {(_holder_id(out.holder), out.item.uid) for out in departures}
            departures += [
                out for out in leg.displaced() if (_holder_id(out.holder), out.item.uid) not in gone
            ]
            arrivals += leg.arrivals()
        return departures, arrivals

    def _judge(self) -> None:
        departures, arrivals = self._plan()
        gone: set[object] = set()
        for out in departures:
            if (key := (_holder_id(out.holder), out.item.uid)) in gone:
                raise _Refused(out.label, "asset already planned for move")
            gone.add(key)

        taken: dict[object, Entity] = {}
        for arrival in arrivals:
            if arrival.key is None:
                continue
            _ask_for_key(arrival, gone)
            key = (_holder_id(arrival.holder), arrival.key)
            if taken.setdefault(key, arrival.item) is not arrival.item:
                raise _Refused(arrival.label, "receiver already planned for asset key")

        slotted: dict[int, list[_Arrival]] = {}
        for arrival in arrivals:
            if isinstance(arrival.holder, ComponentSlotAssetHolder):
                slotted.setdefault(id(arrival.holder.manager), []).append(arrival)
            else:
                _ask_to_receive(arrival, gone)
        for coming in slotted.values():
            self._judge_slots(coming, departures)

    def _judge_slots(self, coming: list[_Arrival], departures: list[_Departure]) -> None:
        manager = coming[0].holder.manager
        proposed = {name: list(manager.get_slot(name)) for name in manager.slots}
        for out in departures:
            if isinstance(out.holder, ComponentSlotAssetHolder) and out.holder.manager is manager:
                slot = proposed[out.holder.slot_name]
                slot[:] = [item for item in slot if item is not out.item]
        for arrival in coming:
            proposed.setdefault(arrival.holder.slot_name, []).append(arrival.item)
        for arrival in coming:
            accepted, reason = manager.can_hold(
                proposed, arrival.holder.slot_name, arrival.item)
            if not accepted:
                raise _Refused(arrival.label, reason)
        checked = next((arrival for arrival in coming if arrival.validate), None)
        if checked and (errors := manager.holding(proposed).validate()):
            raise _Refused(checked.label, "; ".join(errors))

    def _make(self) -> list[Mapping[str, object]]:
        departures, _ = self._plan()
        for out in departures:
            self._undo.append((out.label, _take(out)))
        pending = [(leg, arrival) for leg in self.legs for arrival in leg.create(self._undo)]
        details = [leg.detail(arrival.item) for leg, arrival in pending]
        while pending:
            # A slot may need another filled first, whatever order the legs came in.
            index = next((i for i, (_, arrival) in enumerate(pending) if _fits_now(arrival)), 0)
            _, arrival = pending.pop(index)
            self._undo.append((arrival.label, _put(arrival)))
        return details


def _keeps(holder: AssetHolder, key: str, gone: Container[object]) -> Entity | None:
    """What ``holder`` still has under ``key`` when everything in ``gone`` has left."""
    if isinstance(holder, HasDiscreteAssets):
        items = list(holder.member_sources())
    elif isinstance(holder, ListAssetHolder):
        items = holder.items
    elif isinstance(holder, ComponentSlotAssetHolder):
        items = holder.all_items()
    else:
        existing = holder.get_asset(key)
        items = [] if existing is None else [existing]
    return next((
        item for item in items
        if (_holder_id(holder), item.uid) not in gone
        and key in (holder.get_asset_key(item), item.get_label(), getattr(item, "token_from", None))
    ), None)


def _ask_for_key(arrival: _Arrival, gone: Container[object] = ()) -> None:
    """Refuse an arrival whose key the holder still has something else under."""
    if arrival.key is None:
        return
    existing = _keeps(arrival.holder, arrival.key, gone)
    if existing is not None and existing is not arrival.item:
        raise _Refused(arrival.label, "receiver already holds asset key")


def _ask_to_receive(arrival: _Arrival, gone: Container[object] = ()) -> None:
    """Ask a holder's own rule, and a graph holder whether the item can be a member."""
    holder, item = arrival.holder, arrival.item
    accepted = holder.can_receive_asset(item, arrival.giver)
    is_preview = arrival.giver is None and item.registry is None
    if accepted and isinstance(holder, HasDiscreteAssets) and not is_preview:
        occupant = holder.get_asset(arrival.key)
        if occupant is not None and (_holder_id(holder), occupant.uid) in gone:
            accepted = holder.discrete_wallet.can_add_asset(item)
        else:
            accepted = holder.can_add_asset(item, label=arrival.name)
    if not accepted:
        raise _Refused(arrival.label, "receiver cannot receive asset")


def _fits_now(arrival: _Arrival) -> bool:
    holder = arrival.holder
    return not isinstance(holder, ComponentSlotAssetHolder) or (
        holder.manager.can_assign(holder.slot_name, arrival.item)[0])


def _take(out: _Departure) -> Callable[[], None]:
    """Take one thing out and return the way to put it back exactly where it was."""
    holder, item = out.holder, out.item
    if isinstance(holder, ComponentSlotAssetHolder):
        manager, name = holder.manager, holder.slot_name
        index = manager.get_slot(name).index(item)
        alias = holder._local_label(item)
        wallet_ids = dict(manager.slot_wallet_ids)
        manager.unassign(name, item)

        def undo() -> None:
            manager.put_back(name, item, index)
            manager.slot_wallet_ids = wallet_ids
            if alias is not None:
                manager._holder_labels.setdefault(name, {})[item.uid] = alias
    elif isinstance(holder, ListAssetHolder):
        index = holder._index_of(item)
        alias = holder._local_label(item)
        holder.remove_asset(item)

        def undo() -> None:
            holder.items.insert(index, item)
            if alias is not None:
                holder._labels_by_uid[item.uid] = alias
    elif isinstance(holder, HasDiscreteAssets):
        wallet = holder.discrete_wallet
        index = wallet.member_ids.index(item.uid)
        aliases = dict(holder.asset_aliases)
        holder.remove_asset(item)

        def undo() -> None:
            wallet.add_asset(item)
            wallet.member_ids.remove(item.uid)
            wallet.member_ids.insert(index, item.uid)
            holder.asset_aliases = aliases
    else:
        alias = holder.get_asset_key(item)
        holder.remove_asset(item)

        def undo() -> None:
            holder.add_asset(item, label=alias)
    return undo


def _put(arrival: _Arrival) -> Callable[[], None]:
    """Put one thing in and return the way to leave no trace of it."""
    holder, item = arrival.holder, arrival.item
    _ask_for_key(arrival)
    if isinstance(holder, ComponentSlotAssetHolder):
        manager, name = holder.manager, holder.slot_name
        graph = manager._owner_registry()
        wallet_ids = dict(manager.slot_wallet_ids)
        is_new = graph is not None and graph.get(item.uid) is None
        manager.assign(name, item)
        if arrival.name is not None:
            manager._holder_labels.setdefault(name, {})[item.uid] = arrival.name

        def undo() -> None:
            manager.unassign(name, item)
            if graph is not None and name not in wallet_ids:
                graph.remove(manager.slot_wallet_ids[name])
            manager.slot_wallet_ids = wallet_ids
            if is_new:
                graph.remove(item.uid)
        return undo

    _ask_to_receive(arrival)
    had_wallet = not isinstance(holder, HasDiscreteAssets) or holder.discrete_wallet is not None
    holder.add_asset(item, label=arrival.name)

    def undo() -> None:
        holder.remove_asset(item)
        if not had_wallet:
            holder.discrete_wallet.graph.remove(holder.discrete_wallet_id)
            holder.discrete_wallet_id = None
    return undo


class _HoldingLeg(_SettledLeg):
    """A leg that moves discrete things. Says what leaves and what arrives."""

    settles_by = _HoldingSettlement

    def departures(self) -> list[_Departure]:
        """What this leg takes from its holder. Refuses if it can't be had."""
        return []

    def displaced(self) -> list[_Departure]:
        """What has to make way for this leg, unless another leg moves it."""
        return []

    def arrivals(self) -> list[_Arrival]:
        """What this leg brings, as far as it can be known before it is made."""
        raise NotImplementedError

    def create(self, undo: list[tuple[str, Callable[[], None]]]) -> list[_Arrival]:
        """What this leg brings, made if it has to be."""
        return self.arrivals()

    def detail(self, item: Entity) -> Mapping[str, object]:
        raise NotImplementedError


AssetRef = Entity | str


@dataclass
class AssetMoveCommitment(_HoldingLeg):
    """Move one existing discrete graph asset between holder-like objects."""

    giver: AssetHolder
    receiver: AssetHolder
    asset: AssetRef
    label: str = "move asset"
    receiver_label: str | None = None
    _moving: Entity | None = field(default=None, init=False, repr=False)

    def departures(self) -> list[_Departure]:
        item = self.giver.get_asset(self.asset) if isinstance(self.asset, str) else self.asset
        if item is None:
            raise _Refused(self.label, "giver does not hold asset")
        if not self.giver.can_give_asset(item, self.receiver):
            raise _Refused(self.label, "giver cannot give asset")
        self._moving = item
        return [_Departure(self.label, self.giver, item)]

    def arrivals(self) -> list[_Arrival]:
        item = self._moving
        return [_Arrival(
            self.label, self.receiver, item, giver=self.giver, name=self.receiver_label,
            key=_asset_holder_key(item, self.receiver_label),
        )]

    def detail(self, item: Entity) -> Mapping[str, object]:
        return {"kind": "asset_move", "asset_id": item.uid, "asset_label": item.get_label()}


AssetSupplier = Callable[[], Entity]


@dataclass
class CatalogAssetCommitment(_HoldingLeg):
    """Create one discrete graph asset from a supplier and add it to a holder.

    Without a ``preview`` the check can only ask ``can_create``. The receiver is
    then first asked about the asset once it exists.
    """

    receiver: AssetHolder
    supplier: AssetSupplier
    registry: Registry | None = None
    label: str = "create catalog asset"
    receiver_label: str | None = None
    preview: Entity | None = None
    can_create: Callable[[], TransactionCheck | bool] | None = None

    def _arrival(self, item: Entity) -> _Arrival:
        if self.registry is not None and self.registry.get(item.uid) is not None:
            raise _Refused(self.label, "registry already contains item uid")
        return _Arrival(
            self.label, self.receiver, item, name=self.receiver_label,
            key=_asset_holder_key(item, self.receiver_label),
        )

    def arrivals(self) -> list[_Arrival]:
        if self.can_create is not None:
            result = self.can_create()
            if isinstance(result, bool):
                result = TransactionCheck(accepted=result, reason="catalog cannot create asset")
            if not result.accepted:
                raise _Refused(self.label, result.reason or "catalog cannot create asset")
        return [] if self.preview is None else [self._arrival(self.preview)]

    def create(self, undo: list[tuple[str, Callable[[], None]]]) -> list[_Arrival]:
        arrival = self._arrival(self.supplier())
        if self.registry is not None:
            self.registry.add(arrival.item)
            undo.append((self.label, partial(self.registry.remove, arrival.item.uid)))
        return [arrival]

    def detail(self, item: Entity) -> Mapping[str, object]:
        return {"kind": "catalog_asset", "asset_id": item.uid, "asset_label": item.get_label()}


def _check_delta(
    current: Number,
    delta: Number,
    min_value: Number | None,
    max_value: Number | None,
) -> TransactionCheck:
    next_value = current + delta
    if min_value is not None and next_value < min_value:
        return TransactionCheck.reject(
            f"value below minimum: {next_value} < {min_value}"
        )
    if max_value is not None and next_value > max_value:
        return TransactionCheck.reject(
            f"value above maximum: {next_value} > {max_value}"
        )
    return TransactionCheck.accept()


def _is_zero(value: Number) -> bool:
    if isinstance(value, float):
        return abs(value) < 1e-9
    return value == 0


@dataclass
class ValueDeltaCommitment:
    """Apply one bounded numeric delta through explicit getter/setter callbacks."""

    get_value: Callable[[], Number]
    set_value: Callable[[Number], None]
    delta: Number
    label: str = "mutate value"
    detail_label: str | None = None
    min_value: Number | None = None
    max_value: Number | None = None
    planning_key: object | None = None
    _previous: Number = field(default=0, init=False, repr=False)
    _committed: bool = field(default=False, init=False, repr=False)

    def _plan_key(self) -> object:
        if self.planning_key is not None:
            return self.planning_key
        return ("value_delta", id(self))

    def can_commit(self) -> TransactionCheck:
        return _check_delta(
            self.get_value(),
            self.delta,
            self.min_value,
            self.max_value,
        )

    def can_commit_with_plan(
        self,
        planned_deltas: MutableMapping[object, Number],
    ) -> TransactionCheck:
        key = self._plan_key()
        planned_current = planned_deltas.get(key, _PLAN_MISSING)
        current = (
            self.get_value()
            if planned_current is _PLAN_MISSING
            else planned_current
        )
        check = _check_delta(
            current,
            self.delta,
            self.min_value,
            self.max_value,
        )
        if check.accepted:
            planned_deltas[key] = current + self.delta
        return check

    def commit(self) -> Mapping[str, object]:
        current = self.get_value()
        check = _check_delta(
            current,
            self.delta,
            self.min_value,
            self.max_value,
        )
        if not check.accepted:
            raise ValueError(check.reason or "value delta rejected")
        next_value = current + self.delta
        self.set_value(next_value)
        self._previous = current
        self._committed = True
        return {
            "kind": "value_delta",
            "label": self.detail_label or self.label,
            "delta": self.delta,
            "previous_value": current,
            "value": next_value,
        }

    def rollback(self) -> None:
        if not self._committed:
            return
        self.set_value(self._previous)
        self._previous = 0
        self._committed = False


@dataclass
class MappingDeltaCommitment:
    """Apply one bounded numeric delta to a mutable resource mapping."""

    values: MutableMapping[str, Number]
    key: str
    delta: Number
    label: str = "mutate mapping value"
    min_value: Number | None = 0
    max_value: Number | None = None
    default: Number = 0
    drop_zero: bool = False
    _previous: Number = field(default=0, init=False, repr=False)
    _had_previous: bool = field(default=False, init=False, repr=False)
    _committed: bool = field(default=False, init=False, repr=False)

    def _plan_key(self) -> object:
        return ("mapping_delta", id(self.values), self.key)

    def can_commit(self) -> TransactionCheck:
        return _check_delta(
            self.values.get(self.key, self.default),
            self.delta,
            self.min_value,
            self.max_value,
        )

    def can_commit_with_plan(
        self,
        planned_deltas: MutableMapping[object, Number],
    ) -> TransactionCheck:
        key = self._plan_key()
        planned_current = planned_deltas.get(key, _PLAN_MISSING)
        current = (
            self.values.get(self.key, self.default)
            if planned_current is _PLAN_MISSING
            else planned_current
        )
        check = _check_delta(
            current,
            self.delta,
            self.min_value,
            self.max_value,
        )
        if check.accepted:
            planned_deltas[key] = current + self.delta
        return check

    def commit(self) -> Mapping[str, object]:
        self._had_previous = self.key in self.values
        current = self.values.get(self.key, self.default)
        check = _check_delta(
            current,
            self.delta,
            self.min_value,
            self.max_value,
        )
        if not check.accepted:
            raise ValueError(check.reason or "mapping delta rejected")
        next_value = current + self.delta
        if self.drop_zero and _is_zero(next_value):
            self.values.pop(self.key, None)
        else:
            self.values[self.key] = next_value
        self._previous = current
        self._committed = True
        return {
            "kind": "mapping_delta",
            "key": self.key,
            "delta": self.delta,
            "previous_value": current,
            "value": next_value,
        }

    def rollback(self) -> None:
        if not self._committed:
            return
        if self._had_previous:
            self.values[self.key] = self._previous
        else:
            self.values.pop(self.key, None)
        self._previous = 0
        self._had_previous = False
        self._committed = False


@dataclass
class StatDeltaCommitment:
    """Apply one bounded delta to a stat-like value in a stat mapping."""

    stats: MutableMapping[str, StatLike]
    stat_name: str
    delta: float
    label: str = "mutate stat"
    min_value: float | None = None
    max_value: float | None = None
    _previous: float = field(default=0.0, init=False, repr=False)
    _committed: bool = field(default=False, init=False, repr=False)

    def _plan_key(self) -> object:
        return ("stat_delta", id(self.stats), self.stat_name)

    def can_commit(self) -> TransactionCheck:
        if self.stat_name not in self.stats:
            return TransactionCheck.reject(f"missing stat: {self.stat_name}")
        return _check_delta(
            self.stats[self.stat_name].fv,
            self.delta,
            self.min_value,
            self.max_value,
        )

    def can_commit_with_plan(
        self,
        planned_deltas: MutableMapping[object, Number],
    ) -> TransactionCheck:
        if self.stat_name not in self.stats:
            return TransactionCheck.reject(f"missing stat: {self.stat_name}")
        key = self._plan_key()
        planned_current = planned_deltas.get(key, _PLAN_MISSING)
        current = (
            self.stats[self.stat_name].fv
            if planned_current is _PLAN_MISSING
            else planned_current
        )
        check = _check_delta(
            current,
            self.delta,
            self.min_value,
            self.max_value,
        )
        if check.accepted:
            planned_deltas[key] = current + self.delta
        return check

    def commit(self) -> Mapping[str, object]:
        if self.stat_name not in self.stats:
            raise ValueError(f"missing stat: {self.stat_name}")
        stat = self.stats[self.stat_name]
        current = stat.fv
        check = _check_delta(
            current,
            self.delta,
            self.min_value,
            self.max_value,
        )
        if not check.accepted:
            raise ValueError(check.reason or "stat delta rejected")
        next_value = current + self.delta
        stat.fv = next_value
        self._previous = current
        self._committed = True
        return {
            "kind": "stat_delta",
            "stat": self.stat_name,
            "delta": self.delta,
            "previous_value": current,
            "value": next_value,
        }

    def rollback(self) -> None:
        if not self._committed:
            return
        self.stats[self.stat_name].fv = self._previous
        self._previous = 0.0
        self._committed = False


@dataclass
class RegistryAddCommitment:
    """Add a newly prepared entity to a registry during offer acceptance."""

    registry: Registry
    item: Entity
    label: str = "add registry item"
    _committed: bool = False

    def can_commit(self) -> TransactionCheck:
        existing = self.registry.get(self.item.uid)
        if existing is not None and existing is not self.item:
            return TransactionCheck.reject("registry already contains item uid")
        return TransactionCheck.accept()

    def commit(self) -> Mapping[str, object]:
        check = self.can_commit()
        if not check.accepted:
            raise ValueError(check.reason or "registry add rejected")
        if self.registry.get(self.item.uid) is None:
            self.registry.add(self.item)
            self._committed = True
        return {
            "kind": "registry_add",
            "item_id": self.item.uid,
            "item_label": self.item.get_label(),
        }

    def rollback(self) -> None:
        if not self._committed:
            return
        self.registry.remove(self.item.uid)
        self._committed = False


ComponentSupplier = Entity | Callable[[], Entity]


@dataclass
class ComponentAssignmentCommitment(_HoldingLeg):
    """Assign a graph component to an owner-bound component manager slot.

    ``allow_replace`` lets it take the place of whatever fills a single slot.
    ``validate_after`` also asks the manager to validate everything it would hold.
    """

    manager: ComponentManager
    slot_name: str
    component: ComponentSupplier
    label: str = "assign component"
    validate_after: bool = False
    allow_replace: bool = False
    _resolved: Entity | None = field(default=None, init=False, repr=False)
    _replaced: list[Entity] = field(default_factory=list, init=False, repr=False)

    def _component(self) -> Entity:
        if self._resolved is None:
            self._resolved = self.component() if callable(self.component) else self.component
        return self._resolved

    def displaced(self) -> list[_Departure]:
        slot = self.manager.slots.get(self.slot_name)
        replaces = self.allow_replace and slot is not None and slot.max_count == 1
        self._replaced = list(self.manager.get_slot(self.slot_name)) if replaces else []
        holder = ComponentSlotAssetHolder(self.manager, self.slot_name)
        return [_Departure(self.label, holder, item) for item in self._replaced]

    def arrivals(self) -> list[_Arrival]:
        holder = ComponentSlotAssetHolder(self.manager, self.slot_name)
        return [_Arrival(self.label, holder, self._component(), validate=self.validate_after)]

    def detail(self, item: Entity) -> Mapping[str, object]:
        return {
            "kind": "component_assignment",
            "slot": self.slot_name,
            "component_id": item.uid,
            "component_label": item.get_label(),
            "replaced_ids": [replaced.uid for replaced in self._replaced],
        }


__all__ = [
    "AssetHolder",
    "AssetMoveCommitment",
    "CallbackCommitment",
    "CatalogAssetCommitment",
    "ComponentAssignmentCommitment",
    "ComponentSlotAssetHolder",
    "CountableHolder",
    "CountableTransferCommitment",
    "ListAssetHolder",
    "MappingDeltaCommitment",
    "RegistryAddCommitment",
    "StatDeltaCommitment",
    "StatLike",
    "TransactionCheck",
    "TransactionCommitment",
    "TransactionHandler",
    "TransactionOffer",
    "TransactionReceipt",
    "TransactionRollbackError",
    "ValueDeltaCommitment",
]
