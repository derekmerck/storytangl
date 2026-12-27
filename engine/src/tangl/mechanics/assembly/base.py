from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping
from enum import Enum
from inspect import isclass
from numbers import Real
from typing import Any, ClassVar, Generic, Optional, Protocol, Self, TypeVar, cast
from uuid import UUID

from pydantic import BaseModel, Field, PrivateAttr, model_validator

from tangl.core import Entity, Graph, GraphItem, Selector
from tangl.core.bases import Unstructurable
from tangl.story import StoryGraph
from tangl.story.concepts.asset import DiscreteAssetWallet
from tangl.type_hints import Tag, UnstructuredData
from .budget import BudgetTracker
from .component import Component, ComponentFacet
from .slot import Slot, SlotGroup

CT = TypeVar("CT", bound=Entity)
FacetComponentT = TypeVar("FacetComponentT", bound=Component)


class HasResourceCost(Protocol):
    """Protocol for components that consume named resources."""

    def get_cost(self, resource: str) -> float:
        ...


class SlottedContainer(BaseModel, Generic[CT]):
    """Generic container that assigns components into named slots.

    Slots declare selector criteria so eligibility is resolved through
    :class:`tangl.core.Selector`. Subclasses define ``slots`` and may enable
    resource tracking via ``tracked_resources``.
    """

    slots: ClassVar[dict[str, Slot]] = {}
    slot_groups: ClassVar[list[SlotGroup]] = []
    tracked_resources: ClassVar[list[str]] = []

    assignments: dict[str, list[CT]] = Field(default_factory=lambda: defaultdict(list))
    budgets: Optional[BudgetTracker] = Field(
        default=None,
        json_schema_extra={"include": True},
    )
    owner: Any = Field(default=None, exclude=True)

    def _slot_names(self) -> list[str]:
        return list(self.assignments)

    def _slot_components(self, slot_name: str) -> list[CT]:
        return self.assignments.get(slot_name, [])

    def _has_slot_components(self, slot_name: str) -> bool:
        return bool(self._slot_components(slot_name))

    def _slot_count(self, slot_name: str) -> int:
        return len(self._slot_components(slot_name))

    def _add_to_slot(self, slot_name: str, component: CT) -> None:
        self.assignments[slot_name].append(component)

    def _remove_from_slot(self, slot_name: str, component: CT) -> bool:
        if component not in self.assignments.get(slot_name, []):
            return False
        self.assignments[slot_name].remove(component)
        return True

    @model_validator(mode="after")
    def _initialize_budgets(self) -> "SlottedContainer[CT]":
        if self.tracked_resources and not self.budgets:
            self.budgets = BudgetTracker()
            for resource in self.tracked_resources:
                capacity = None
                if self.owner:
                    capacity = getattr(self.owner, f"max_{resource}", None)
                if capacity is not None:
                    self.budgets.add_budget(resource, capacity)
        return self

    def assign(self, slot_name: str, component: CT) -> None:
        can_assign, reason = self.can_assign(slot_name, component)
        if not can_assign:
            raise ValueError(f"Cannot assign {component.label!r} to {slot_name}: {reason}")

        self._add_to_slot(slot_name, component)

        if self.budgets:
            self.budgets.recalculate(self.all_components())

    def unassign(self, slot_name: str, component: CT) -> None:
        if self._remove_from_slot(slot_name, component):
            if self.budgets:
                self.budgets.recalculate(self.all_components())

    def get_slot(self, slot_name: str) -> list[CT]:
        return self._slot_components(slot_name)

    def all_components(self) -> list[CT]:
        result: list[CT] = []
        for slot_name in self._slot_names():
            result.extend(self._slot_components(slot_name))
        return result

    def component_facets(
        self: "SlottedContainer[FacetComponentT]",
        *,
        channel: str | None = None,
        facet_type: str | None = None,
    ) -> list[ComponentFacet]:
        """Discover matching facets from currently assigned components."""

        facets: list[ComponentFacet] = []
        slot_names = list(self.slots)
        slot_names.extend(name for name in self._slot_names() if name not in self.slots)
        for slot_name in slot_names:
            components = self._slot_components(slot_name)
            for component in components:
                facets.extend(
                    component.component_facets(
                        channel=channel,
                        facet_type=facet_type,
                        subject_id=slot_name,
                    )
                )
        return facets

    def fold_giver_payloads(
        self: "SlottedContainer[FacetComponentT]",
        channel: str,
    ) -> list[object | None]:
        """Return payloads from active ``giver`` facets on one channel."""

        return [
            facet.payload
            for facet in self.component_facets(channel=channel, facet_type="giver")
        ]

    def materialize_defaults(self) -> list[CT]:
        """Opt-in population of enabled empty slots that declare defaults."""

        pending = [
            slot_name
            for slot_name, slot in self.slots.items()
            if slot.default_factory is not None and not self._has_slot_components(slot_name)
        ]
        materialized: list[CT] = []
        while pending:
            progressed = False
            for slot_name in list(pending):
                slot = self.slots[slot_name]
                if self._has_slot_components(slot_name) or not self.is_slot_enabled(slot_name):
                    pending.remove(slot_name)
                    continue
                if any(
                    not self._has_slot_components(prerequisite)
                    for prerequisite in slot.prerequisite_slots
                ):
                    continue

                component = cast(CT, slot.default_factory())
                self.assign(slot_name, component)
                materialized.append(component)
                pending.remove(slot_name)
                progressed = True
            if not progressed:
                break
        return materialized

    def get_aggregate(self, name: str, default: float = 0.0) -> float:
        """Sum one direct numeric attribute across assigned components.

        Aggregates operate over :meth:`all_components` exactly as returned by
        the container. Missing or ``None`` values contribute nothing.
        """

        total = float(default)
        for component in self.all_components():
            value = getattr(component, name, None)
            if value is None:
                continue
            if not isinstance(value, Real) or isinstance(value, bool):
                raise TypeError(
                    f"Aggregate '{name}' expected numeric values, got {type(value).__name__}"
                )
            total += float(value)
        return total

    def get_aggregate_cost(self, name: str, default: float = 0.0) -> float:
        """Sum one named resource cost across assigned components.

        Aggregates operate over :meth:`all_components` exactly as returned by
        the container. Components without ``get_cost`` contribute nothing.
        """

        total = float(default)
        for component in self.all_components():
            if not hasattr(component, "get_cost"):
                continue
            value = getattr(component, "get_cost")(name)
            if value is None:
                continue
            if not isinstance(value, Real) or isinstance(value, bool):
                raise TypeError(
                    f"Aggregate cost '{name}' expected numeric values, got {type(value).__name__}"
                )
            total += float(value)
        return total

    @staticmethod
    def _is_tag_value(value: object) -> bool:
        return isinstance(value, (Enum, str, int))

    def get_aggregate_tags(self, name: str = "tags") -> set[Tag]:
        """Union one tag or tag collection attribute across assigned components.

        Aggregates operate over :meth:`all_components` exactly as returned by
        the container. Missing or ``None`` values contribute nothing.
        """

        tags: set[Tag] = set()
        for component in self.all_components():
            value = getattr(component, name, None)
            if value is None:
                continue
            if self._is_tag_value(value):
                tags.add(value)
                continue
            if not isinstance(value, (list, tuple, set, frozenset)):
                raise TypeError(
                    f"Aggregate tags '{name}' expected a tag or tag collection, got {type(value).__name__}"
                )
            for item in value:
                if not self._is_tag_value(item):
                    raise TypeError(
                        f"Aggregate tags '{name}' expected Tag entries, got {type(item).__name__}"
                    )
                tags.add(item)
        return tags

    def can_assign(self, slot_name: str, component: CT) -> tuple[bool, str]:
        if slot_name not in self.slots:
            return False, f"No such slot: {slot_name}"

        slot = self.slots[slot_name]
        if not self.is_slot_enabled(slot_name):
            return False, f"Slot disabled: {slot_name}"

        selects, reason = slot.selects_for(component)
        if not selects:
            return False, reason

        missing_prerequisites = [
            prerequisite
            for prerequisite in slot.prerequisite_slots
            if not self._has_slot_components(prerequisite)
        ]
        if missing_prerequisites:
            return False, f"Missing prerequisite slots: {', '.join(missing_prerequisites)}"

        current_count = self._slot_count(slot_name)
        if current_count >= slot.max_count:
            return False, f"Slot full ({current_count}/{slot.max_count})"

        if self.budgets and hasattr(component, "get_cost"):
            for name, budget in self.budgets.budgets.items():
                cost = getattr(component, "get_cost")(name)
                if not budget.can_afford(cost):
                    return False, f"Insufficient {name}: need {cost}, have {budget.available}"

        return True, ""

    def holding(self, proposed: Mapping[str, list[CT]]) -> Self:
        """This container as it would be with ``proposed`` in its slots.

        A draft to put questions to. It holds the components by value, and
        nothing done to it reaches this container, its owner, or a graph.
        """
        draft = self.model_copy(update={
            "assignments": defaultdict(
                list, {name: list(items) for name, items in proposed.items() if items}),
            "budgets": self.budgets.model_copy(deep=True) if self.budgets else None,
        })
        if draft.budgets:
            draft.budgets.recalculate(draft.all_components())
        return draft

    def can_hold(
        self, proposed: Mapping[str, list[CT]], slot_name: str, component: CT,
    ) -> tuple[bool, str]:
        """Whether ``component`` belongs in ``proposed``, given everything else there.

        This is :meth:`can_assign` with the component arriving last, so several
        changes can be judged by where they end up and not one at a time.
        """
        rest = {name: list(items) for name, items in proposed.items()}
        rest[slot_name].remove(component)
        return self.holding(rest).can_assign(slot_name, component)

    def is_slot_enabled(self, slot_name: str) -> bool:
        if slot_name not in self.slots:
            raise KeyError(f"No such slot: {slot_name}")

        slot = self.slots[slot_name]
        if not slot.enablement_criteria:
            return True
        if self.owner is None:
            return False
        return Selector(**slot.enablement_criteria).matches(self.owner)

    def validate(self) -> list[str]:
        errors: list[str] = []

        for slot_name, slot in self.slots.items():
            enabled = self.is_slot_enabled(slot_name)
            if not enabled and self._has_slot_components(slot_name):
                errors.append(f"Disabled slot occupied: {slot_name}")
            if enabled and slot.required and not self._has_slot_components(slot_name):
                errors.append(f"Required slot empty: {slot_name}")
            if enabled and self._has_slot_components(slot_name):
                for prerequisite in slot.prerequisite_slots:
                    if not self._has_slot_components(prerequisite):
                        errors.append(
                            f"Slot '{slot_name}' missing prerequisite slot: {prerequisite}"
                        )

        for group in self.slot_groups:
            total = sum(self._slot_count(name) for name in group.slot_names)
            if group.min_total is not None and total < group.min_total:
                errors.append(f"Group '{group.name}': {total} < {group.min_total} (min)")
            if group.max_total is not None and total > group.max_total:
                errors.append(f"Group '{group.name}': {total} > {group.max_total} (max)")

        if self.budgets:
            errors.extend(self.budgets.get_errors())

        errors.extend(self._validate_custom())
        return errors

    def _validate_custom(self) -> list[str]:
        return []

    @property
    def is_valid(self) -> bool:
        return len(self.validate()) == 0


class ComponentManager(Unstructurable, SlottedContainer[CT], Generic[CT]):
    """Owner-bound slotted manager that persists graph-member assignments by UUID.

    A manager whose owner is on a graph keeps each slot as a graph-owned
    :class:`DiscreteAssetWallet`. A manager with no graph owner is plain
    slot policy over the components it holds, and is never adopted: a
    graph-bound assembly is built on its owner's graph, at setup or an accepted
    provisioning/materialization boundary, not off the graph and moved in.
    """

    assignments: dict[str, list[CT]] = Field(
        default_factory=lambda: defaultdict(list),
        exclude=True,
    )
    slot_wallet_ids: dict[str, UUID] = Field(
        default_factory=dict,
        json_schema_extra={"include": True},
    )
    _holder_labels: dict[str, dict[UUID, str]] = PrivateAttr(default_factory=dict)
    _is_draft: bool = PrivateAttr(default=False)

    def bind_owner(self, owner: Any) -> "ComponentManager[CT]":
        registry = getattr(owner, "registry", None) if owner is not None else None
        if registry is not None:
            if self._holds_unbound_values():
                raise ValueError(
                    "Cannot bind a manager holding unbound components to a graph owner; "
                    "build graph-bound assemblies on the owner's graph"
                )
            current = self._owner_registry()
            if current is not None and current is not registry and self._holds_graph_state():
                raise ValueError(
                    "Cannot rebind a populated graph-bound manager to an owner on another graph"
                )
        self.owner = owner
        return self

    def _holds_unbound_values(self) -> bool:
        """Whether this manager holds component values directly (no graph owner)."""
        return bool(self.assignments)

    def _holds_graph_state(self) -> bool:
        """Whether this manager references members of its owner's graph."""
        return bool(self.slot_wallet_ids)

    def _held_components(self) -> Iterator[CT]:
        for components in self.assignments.values():
            yield from components

    def _slot_names(self) -> list[str]:
        return list(self.slot_wallet_ids) if self._owner_registry() is not None else list(self.assignments)

    def _owner_registry(self):
        if self.owner is None or self._is_draft:
            return None
        return getattr(self.owner, "registry", None)

    def holding(self, proposed: Mapping[str, list[CT]]) -> Self:
        draft = self.model_copy(update={"slot_wallet_ids": {}})
        draft._is_draft = True
        draft._holder_labels = {}
        return super(ComponentManager, draft).holding(proposed)

    def can_hold(
        self, proposed: Mapping[str, list[CT]], slot_name: str, component: CT,
    ) -> tuple[bool, str]:
        accepted, reason = super().can_hold(proposed, slot_name, component)
        return self._can_join_graph(slot_name, component) if accepted else (accepted, reason)

    def _resolve_component(self, component_id: UUID) -> CT:
        registry = self._owner_registry()
        if registry is not None:
            component = registry.get(component_id)
        else:
            component = next(
                (item for item in self._held_components() if item.uid == component_id),
                None,
            )
        if component is None:
            raise KeyError(f"Component {component_id} is not held by this manager or its owner graph")
        return cast(CT, component)

    def slot_wallet(self, slot_name: str) -> DiscreteAssetWallet | None:
        wallet_id = self.slot_wallet_ids.get(slot_name)
        if wallet_id is None:
            return None
        graph = self._owner_registry()
        if graph is None:
            raise ValueError("Slot wallet requires a graph owner")
        wallet = graph.get(wallet_id)
        if not isinstance(wallet, DiscreteAssetWallet):
            raise KeyError(f"Slot wallet {wallet_id} is missing from the owner graph")
        return wallet

    def prepare_slot(self, slot_name: str) -> DiscreteAssetWallet:
        """Create a graph-owned slot group at setup or an accepted mutation."""
        if slot_name not in self.slots:
            raise KeyError(f"No such slot: {slot_name}")
        wallet = self.slot_wallet(slot_name)
        if wallet is None:
            graph = self._owner_registry()
            if not isinstance(graph, Graph):
                raise ValueError("Slot wallet requires a graph owner")
            wallet = graph.add_subgraph(kind=DiscreteAssetWallet)
            self.slot_wallet_ids[slot_name] = wallet.uid
        return wallet

    def _slot_components(self, slot_name: str) -> list[CT]:
        if self._owner_registry() is None:
            return list(self.assignments.get(slot_name, []))
        wallet = self.slot_wallet(slot_name)
        return list(wallet.members()) if wallet else []

    def _has_slot_components(self, slot_name: str) -> bool:
        return bool(self._slot_components(slot_name))

    def _slot_count(self, slot_name: str) -> int:
        return len(self._slot_components(slot_name))

    def move_within_slot(self, slot_name: str, component: CT, index: int) -> None:
        """Restore the position of an assigned component after a transfer."""
        if self._owner_registry() is None:
            items = self.assignments[slot_name]
            items.remove(component)
            items.insert(min(index, len(items)), component)
        else:
            members = self.slot_wallet(slot_name).member_ids
            members.remove(component.uid)
            members.insert(min(index, len(members)), component.uid)

    def put_back(self, slot_name: str, component: CT, index: int) -> None:
        """Undo :meth:`unassign`. What was there may return, whatever the rules say now."""
        if self.can_assign(slot_name, component)[0]:
            self.assign(slot_name, component)
        else:
            self._add_to_slot(slot_name, component)
            if self.budgets:
                self.budgets.recalculate(self.all_components())
        self.move_within_slot(slot_name, component, index)

    def can_assign(self, slot_name: str, component: CT) -> tuple[bool, str]:
        accepted, reason = super().can_assign(slot_name, component)
        if not accepted:
            return accepted, reason
        if any(item.uid == component.uid for item in self._slot_components(slot_name)):
            return False, "Component is already assigned to this slot"
        return self._can_join_graph(slot_name, component)

    def _can_join_graph(self, slot_name: str, component: CT) -> tuple[bool, str]:
        """Whether the owner's graph, if there is one, can take ``component`` here."""
        accepted, reason = self.can_accept_component_registry(component)
        if not accepted:
            return accepted, reason
        graph = self._owner_registry()
        if isinstance(graph, StoryGraph) and graph.frozen_shape and slot_name not in self.slot_wallet_ids:
            return False, "Slot wallet must be prepared before graph shape is frozen"
        return True, ""

    def can_accept_component_registry(self, component: CT) -> tuple[bool, str]:
        registry = self._owner_registry()
        if registry is None:
            return True, ""
        if not isinstance(registry, Graph) or not isinstance(component, GraphItem):
            return False, "Graph-bound components must be graph items"
        component_registry = component.registry
        registered_component = registry.get(component.uid)
        if component_registry is None:
            if registered_component is not None and registered_component is not component:
                return False, "Assigned component UID is already registered to another item"
            return True, ""
        if component_registry is not registry:
            return False, "Assigned component must belong to the owner's registry"
        if registered_component is not None and registered_component is not component:
            return False, "Assigned component UID is already registered to another item"
        return True, ""

    def _validate_component_registry(self, component: CT) -> None:
        can_accept, reason = self.can_accept_component_registry(component)
        if not can_accept:
            raise ValueError(reason)

        registry = self._owner_registry()
        if registry is not None and (
            component.registry is None or registry.get(component.uid) is None
        ):
            registry.add(component)

    def _add_to_slot(self, slot_name: str, component: CT) -> None:
        if self._owner_registry() is None:
            self.assignments[slot_name].append(component)
        else:
            self._validate_component_registry(component)
            wallet = self.prepare_slot(slot_name)
            if not wallet.member_ids:
                self.slot_wallet_ids.pop(slot_name)
                self.slot_wallet_ids[slot_name] = wallet.uid
            wallet.add_asset(component)

    def _remove_from_slot(self, slot_name: str, component: CT) -> bool:
        if self._owner_registry() is None:
            components = self.assignments.get(slot_name, [])
            if component not in components:
                return False
            components.remove(component)
            if not components:
                self.assignments.pop(slot_name, None)
        else:
            wallet = self.slot_wallet(slot_name)
            if wallet is None or not wallet.has_asset(component):
                return False
            wallet.remove_asset(component)
        self._holder_labels.get(slot_name, {}).pop(component.uid, None)
        return True

    @classmethod
    def structure(cls, data: UnstructuredData, _ctx: Any = None) -> "ComponentManager[CT]":
        _ = _ctx
        payload = dict(data)
        cls_ = payload.pop("kind", cls)
        if isinstance(cls_, str):
            if cls_ in {
                cls.__name__,
                cls.__qualname__,
                f"{cls.__module__}.{cls.__name__}",
            }:
                cls_ = cls
            else:
                cls_ = Entity.dereference_cls_name(cls_) or cls_
        if not isclass(cls_) or not issubclass(cls_, cls):
            raise TypeError(f"Expected a subclass of {cls.__name__}, got {cls_!r}")
        return cls_(**payload)


class HasSlottedContainer:
    """Mixin for entities that own a :class:`SlottedContainer`.

    Place the mixin *before* Pydantic models in the inheritance list so its
    serialization helpers run (e.g., ``class Vehicle(HasSlottedContainer, Node)``).
    """

    _container_class: ClassVar[type[SlottedContainer]] = SlottedContainer
    _container: Optional[SlottedContainer] = None

    @property
    def loadout(self) -> SlottedContainer:
        if self._container is None:
            self._container = self._container_class(owner=self)
        return self._container

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:  # type: ignore[override]
        data = super().model_dump(**kwargs)  # type: ignore[misc]
        if self._container:
            data["_container"] = self._container.model_dump()
        return data

    @classmethod
    def model_validate(cls, obj: Any, **kwargs: Any):  # type: ignore[override]
        instance = super().model_validate(obj, **kwargs)  # type: ignore[misc]
        if "_container" in obj:
            instance._container = instance._container_class.model_validate(obj["_container"])
            instance._container.owner = instance
        return instance
