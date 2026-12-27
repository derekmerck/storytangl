"""Transaction offer tests over the neutral vehicle assembly example."""

from __future__ import annotations

from typing import ClassVar

import pytest
from pydantic import Field

from tangl.core import Graph, Node, Selector, Token
from tangl.mechanics.assembly import BudgetTracker, ComponentManager, Slot
from tangl.mechanics.assembly.examples.vehicle import (
    Vehicle,
    VehicleComponent,
    VehicleLoadout,
    VehiclePartType,
)
from tangl.mechanics.assembly.examples.vehicle_bay import VehiclePartInventory
from tangl.mechanics.progression import Stat
from tangl.mechanics.transaction import (
    AssetMoveCommitment,
    CallbackCommitment,
    CatalogAssetCommitment,
    ComponentAssignmentCommitment,
    ComponentSlotAssetHolder,
    CountableTransferCommitment,
    ListAssetHolder,
    MappingDeltaCommitment,
    RegistryAddCommitment,
    StatDeltaCommitment,
    TransactionCheck,
    TransactionOffer,
    TransactionRollbackError,
    ValueDeltaCommitment,
)
from tangl.story.concepts.asset import AssetType, HasAssets


class GarageActor(HasAssets, Node):
    """Graph actor with a fungible wallet for transaction proof tests."""


class ShopItemType(AssetType):
    """Small tokenizable asset type for transaction proof tests."""


class SelectiveGarageActor(GarageActor):
    """Graph actor that can restrict which discrete assets it receives."""

    accepted_assets: set[str] = Field(default_factory=set)

    def can_receive_asset(self, asset: Token, giver: HasAssets | None = None) -> bool:
        _ = giver
        return not self.accepted_assets or asset.token_from in self.accepted_assets


class FailingCommitment:
    """Commitment test double that fails after preflight accepts."""

    label = "fail late"

    def can_commit(self) -> TransactionCheck:
        return TransactionCheck.accept()

    def commit(self) -> None:
        raise RuntimeError("late failure")

    def rollback(self) -> None:
        return None


class TrackingCommitment:
    """Commitment test double that records rollback attempts."""

    def __init__(self, label: str, *, fail_rollback: bool = False) -> None:
        self.label = label
        self.fail_rollback = fail_rollback
        self.rolled_back = False

    def can_commit(self) -> TransactionCheck:
        return TransactionCheck.accept()

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        self.rolled_back = True
        if self.fail_rollback:
            raise RuntimeError(f"{self.label} rollback failed")


class BasicVehicleLoadout(ComponentManager[VehicleComponent]):
    """Single-slot manager without VehicleLoadout's replacement override."""

    slots: ClassVar[dict[str, Slot]] = {
        "tires": Slot.for_predicate(
            "tires",
            lambda component: (
                getattr(component, "part_type", None) is VehiclePartType.TIRES
            ),
        ),
    }


class RepairTarget:
    def __init__(self, hp: int, max_hp: int) -> None:
        self.hp = hp
        self.max_hp = max_hp


def part(label: str) -> VehicleComponent:
    return VehicleComponent(token_from=label, label=label)


@pytest.fixture(autouse=True)
def _clear_shop_item_types() -> None:
    ShopItemType.clear_instances()
    yield
    ShopItemType.clear_instances()


def shop_token(label: str, *, token_label: str | None = None) -> Token:
    ShopItemType(label=label)
    return Token[ShopItemType](token_from=label, label=token_label or label)


def install_baseline(loadout: VehicleLoadout) -> None:
    loadout.assign("chassis", part("mini_chassis"))
    loadout.assign("powerplant", part("cheap_powerplant"))
    loadout.assign("suspension", part("cheap_suspension"))
    loadout.assign("tires", part("cheap_tires"))


def test_transaction_offer_rejects_invalid_payload_before_mutation() -> None:
    graph = Graph()
    buyer = graph.add_node(kind=GarageActor, label="buyer")
    shop = graph.add_node(kind=GarageActor, label="shop")
    vehicle = graph.add_node(kind=Vehicle, label="car")
    slicks = part("slicks")
    buyer.gain_countable("cash", 100)

    offer = TransactionOffer(
        label="buy impossible powerplant",
        commitments=[
            CountableTransferCommitment(buyer, shop, "cash", 350),
            RegistryAddCommitment(graph, slicks),
            ComponentAssignmentCommitment(vehicle.loadout, "powerplant", slicks),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "transfer countable: giver cannot provide countable asset"
    assert buyer.wallet["cash"] == 100
    assert shop.wallet["cash"] == 0
    assert graph.get(slicks.uid) is None
    assert vehicle.loadout.get_slot("powerplant") == []

    with pytest.raises(ValueError, match="giver cannot provide countable asset"):
        offer.accept()


def test_transaction_offer_rolls_back_applied_commitments_after_late_failure() -> None:
    graph = Graph()
    buyer = graph.add_node(kind=GarageActor, label="buyer")
    shop = graph.add_node(kind=GarageActor, label="shop")
    tires = part("slicks")
    buyer.gain_countable("cash", 1000)

    offer = TransactionOffer(
        label="buy tires then fail",
        commitments=[
            CountableTransferCommitment(buyer, shop, "cash", 350),
            RegistryAddCommitment(graph, tires),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    assert buyer.wallet["cash"] == 1000
    assert shop.wallet["cash"] == 0
    assert graph.get(tires.uid) is None


def test_transaction_offer_attempts_all_rollbacks_before_reporting_failure() -> None:
    first = TrackingCommitment("first")
    second = TrackingCommitment("second", fail_rollback=True)
    offer = TransactionOffer(
        label="rollback failure",
        commitments=[
            first,
            second,
            FailingCommitment(),
        ],
    )

    with pytest.raises(TransactionRollbackError, match="second"):
        offer.accept()

    assert first.rolled_back
    assert second.rolled_back


def test_component_assignment_callable_supplier_resolves_once() -> None:
    graph = Graph()
    vehicle = graph.add_node(kind=Vehicle, label="car")
    created: list[VehicleComponent] = []

    def make_tires() -> VehicleComponent:
        component = part("slicks")
        created.append(component)
        return component

    offer = TransactionOffer(
        label="install generated tires",
        commitments=[
            ComponentAssignmentCommitment(vehicle.loadout, "tires", make_tires),
        ],
    )

    assert offer.can_accept().accepted
    offer.accept()

    assert len(created) == 1
    assert vehicle.loadout.get_slot("tires") == [created[0]]
    assert graph.get(created[0].uid) is created[0]


def test_component_assignment_allow_replace_works_for_base_manager() -> None:
    loadout = BasicVehicleLoadout()
    cheap_tires = part("cheap_tires")
    slicks = part("slicks")
    loadout.assign("tires", cheap_tires)

    offer = TransactionOffer(
        label="replace base-manager tires",
        commitments=[
            ComponentAssignmentCommitment(
                loadout,
                "tires",
                slicks,
                allow_replace=True,
            ),
        ],
    )

    assert offer.can_accept().accepted
    offer.accept()

    assert loadout.get_slot("tires") == [slicks]


def test_callback_commitment_binds_domain_local_inventory_moves() -> None:
    graph = Graph()
    vehicle = graph.add_node(kind=Vehicle, label="car")
    inventory = [part("slicks")]
    tires = inventory[0]

    def remove_from_inventory() -> dict[str, object]:
        inventory.remove(tires)
        return {"kind": "inventory_remove", "item_id": tires.uid}

    offer = TransactionOffer(
        label="install inventory tires",
        commitments=[
            CallbackCommitment(
                "remove from inventory",
                apply=remove_from_inventory,
                can_apply=lambda: tires in inventory,
                undo=lambda: inventory.append(tires),
            ),
            ComponentAssignmentCommitment(vehicle.loadout, "tires", tires),
        ],
    )

    receipt = offer.accept()

    assert inventory == []
    assert vehicle.loadout.get_slot("tires") == [tires]
    assert receipt.details[0]["kind"] == "inventory_remove"


def test_callback_commitment_rolls_back_domain_local_inventory_moves() -> None:
    graph = Graph()
    vehicle = graph.add_node(kind=Vehicle, label="car", max_price=50)
    inventory = [part("truck_chassis")]
    chassis = inventory[0]
    install_baseline(vehicle.loadout)

    offer = TransactionOffer(
        label="failed inventory install",
        commitments=[
            CallbackCommitment(
                "remove from inventory",
                apply=lambda: inventory.remove(chassis),
                can_apply=lambda: chassis in inventory,
                undo=lambda: inventory.append(chassis),
            ),
            ComponentAssignmentCommitment(
                vehicle.loadout,
                "chassis",
                chassis,
                validate_after=True,
                allow_replace=True,
            ),
        ],
    )

    with pytest.raises(ValueError, match="Price exceeds budget"):
        offer.accept()

    assert inventory == [chassis]
    assert vehicle.loadout.get_slot("chassis")[0].token_from == "mini_chassis"


def test_asset_move_commitment_moves_existing_token_between_holders() -> None:
    graph = Graph()
    giver = graph.add_node(kind=GarageActor, label="shop")
    receiver = graph.add_node(
        kind=SelectiveGarageActor,
        label="buyer",
        accepted_assets={"medkit"},
    )
    medkit = shop_token("medkit")
    graph.add(medkit)
    giver.add_asset(medkit)

    offer = TransactionOffer(
        label="buy held medkit",
        commitments=[
            AssetMoveCommitment(giver, receiver, "medkit"),
        ],
    )

    receipt = offer.accept()

    assert not giver.has_asset("medkit")
    assert receiver.has_asset("medkit")
    assert receipt.details[0]["kind"] == "asset_move"
    assert receipt.details[0]["asset_id"] == medkit.uid


def test_asset_move_commitment_rejects_receiver_policy_before_mutation() -> None:
    graph = Graph()
    giver = graph.add_node(kind=GarageActor, label="shop")
    receiver = graph.add_node(
        kind=SelectiveGarageActor,
        label="buyer",
        accepted_assets={"permit"},
    )
    medkit = shop_token("medkit")
    graph.add(medkit)
    giver.add_asset(medkit)

    offer = TransactionOffer(
        label="buy rejected medkit",
        commitments=[
            AssetMoveCommitment(giver, receiver, "medkit"),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "move asset: receiver cannot receive asset"
    assert giver.has_asset("medkit")
    assert not receiver.has_asset("medkit")


def test_asset_move_commitment_rejects_duplicate_planned_move() -> None:
    graph = Graph()
    giver = graph.add_node(kind=GarageActor, label="shop")
    first_receiver = graph.add_node(kind=GarageActor, label="first buyer")
    second_receiver = graph.add_node(kind=GarageActor, label="second buyer")
    medkit = shop_token("medkit")
    graph.add(medkit)
    giver.add_asset(medkit)

    offer = TransactionOffer(
        label="sell one medkit twice",
        commitments=[
            AssetMoveCommitment(giver, first_receiver, "medkit"),
            AssetMoveCommitment(giver, second_receiver, "medkit"),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "move asset: asset already planned for move"
    with pytest.raises(ValueError, match="asset already planned for move"):
        offer.accept()
    assert giver.has_asset("medkit")
    assert not first_receiver.has_asset("medkit")
    assert not second_receiver.has_asset("medkit")


def test_asset_move_commitment_rejects_duplicate_planned_receiver_key() -> None:
    graph = Graph()
    giver = graph.add_node(kind=GarageActor, label="shop")
    receiver = graph.add_node(kind=GarageActor, label="buyer")
    medkit = shop_token("medkit")
    permit = shop_token("permit")
    graph.add(medkit)
    graph.add(permit)
    giver.add_asset(medkit)
    giver.add_asset(permit)

    offer = TransactionOffer(
        label="sell two items into one slot",
        commitments=[
            AssetMoveCommitment(giver, receiver, "medkit", receiver_label="promo"),
            AssetMoveCommitment(giver, receiver, "permit", receiver_label="promo"),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "move asset: receiver already planned for asset key"
    assert giver.has_asset("medkit")
    assert giver.has_asset("permit")
    assert not receiver.has_asset("promo")


def test_asset_move_commitment_rolls_back_after_late_failure() -> None:
    graph = Graph()
    giver = graph.add_node(kind=GarageActor, label="shop")
    receiver = graph.add_node(kind=GarageActor, label="buyer")
    medkit = shop_token("medkit")
    graph.add(medkit)
    giver.add_asset(medkit, label="sale-bin")

    offer = TransactionOffer(
        label="buy then fail",
        commitments=[
            AssetMoveCommitment(giver, receiver, "medkit"),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    assert giver.has_asset("medkit")
    assert giver.get_asset_key("medkit") == "sale-bin"
    assert not receiver.has_asset("medkit")


def test_list_asset_holder_moves_tokens_and_restores_order_on_rollback() -> None:
    ShopItemType(label="medkit")
    ShopItemType(label="permit")
    medkit = Token[ShopItemType](token_from="medkit", label="medkit")
    permit = Token[ShopItemType](token_from="permit", label="permit")
    source_items = [medkit, permit]
    receiver_items: list[Token] = []
    source = ListAssetHolder(source_items)
    receiver = ListAssetHolder(receiver_items)
    source.add_asset(medkit, label="front-bin")

    offer = TransactionOffer(
        label="move then fail",
        commitments=[
            AssetMoveCommitment(
                source,
                receiver,
                "front-bin",
                receiver_label="new-arrival",
            ),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    assert source_items == [medkit, permit]
    assert receiver_items == []
    assert source.get_asset_key(medkit) == "front-bin"


def test_list_asset_holder_rejects_empty_runtime_lookup_key() -> None:
    asset = Node()
    holder = ListAssetHolder([asset])

    assert holder.get_asset("") is None
    assert holder.get_asset(None) is None  # type: ignore[arg-type]
    assert holder.get_asset(asset.get_label()) is asset
    assert holder.has_asset(asset)


def test_list_asset_holder_shares_local_labels_across_wrappers() -> None:
    ShopItemType(label="medkit")
    ShopItemType(label="permit")
    medkit = Token[ShopItemType](token_from="medkit", label="medkit")
    permit = Token[ShopItemType](token_from="permit", label="permit")
    items = [medkit]

    ListAssetHolder(items).add_asset(medkit, label="promo")
    second_wrapper = ListAssetHolder(items)

    assert second_wrapper.get_asset("promo") is medkit
    with pytest.raises(ValueError, match="already contains key: promo"):
        second_wrapper.add_asset(permit, label="promo")


def test_list_asset_holder_accepts_catalog_asset_without_losing_order() -> None:
    graph = Graph()
    ShopItemType(label="medkit")
    ShopItemType(label="permit")
    permit = Token[ShopItemType](token_from="permit", label="permit")
    items: list[Token] = [permit]
    holder = ListAssetHolder(items)
    created: list[Token] = []

    def make_medkit() -> Token:
        token = Token[ShopItemType](token_from="medkit", label="medkit")
        created.append(token)
        return token

    offer = TransactionOffer(
        label="buy catalog medkit",
        commitments=[
            CatalogAssetCommitment(
                holder,
                make_medkit,
                registry=graph,
                preview=Token[ShopItemType](token_from="medkit", label="medkit"),
            ),
        ],
    )

    receipt = offer.accept()

    assert items == [permit, created[0]]
    assert holder.has_asset("medkit")
    assert graph.get(created[0].uid) is created[0]
    assert receipt.details[0]["kind"] == "catalog_asset"


def test_list_asset_holder_rejects_duplicate_catalog_key_before_creation() -> None:
    ShopItemType(label="medkit")
    medkit = Token[ShopItemType](token_from="medkit", label="medkit")
    holder = ListAssetHolder([medkit])
    created: list[Token] = []

    def make_medkit() -> Token:
        token = Token[ShopItemType](token_from="medkit", label="medkit")
        created.append(token)
        return token

    offer = TransactionOffer(
        label="buy duplicate medkit",
        commitments=[
            CatalogAssetCommitment(
                holder,
                make_medkit,
                preview=Token[ShopItemType](token_from="medkit", label="medkit"),
            ),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "create catalog asset: receiver already holds asset key"
    assert created == []
    assert holder.has_asset(medkit)


def test_list_asset_holder_rolls_back_catalog_asset_and_registry() -> None:
    graph = Graph()
    ShopItemType(label="medkit")
    ShopItemType(label="permit")
    permit = Token[ShopItemType](token_from="permit", label="permit")
    items: list[Token] = [permit]
    holder = ListAssetHolder(items)
    created: list[Token] = []

    def make_medkit() -> Token:
        token = Token[ShopItemType](token_from="medkit", label="medkit")
        created.append(token)
        return token

    offer = TransactionOffer(
        label="buy catalog medkit then fail",
        commitments=[
            CatalogAssetCommitment(
                holder,
                make_medkit,
                registry=graph,
                preview=Token[ShopItemType](token_from="medkit", label="medkit"),
            ),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    assert items == [permit]
    assert not holder.has_asset("medkit")
    assert graph.get(created[0].uid) is None


def test_catalog_asset_commitment_creates_registers_and_holds_token_on_accept() -> None:
    graph = Graph()
    buyer = graph.add_node(kind=GarageActor, label="buyer")
    created: list[Token] = []
    ShopItemType(label="medkit")

    def make_medkit() -> Token:
        token = Token[ShopItemType](token_from="medkit", label="catalog_medkit")
        created.append(token)
        return token

    offer = TransactionOffer(
        label="buy catalog medkit",
        commitments=[
            CatalogAssetCommitment(buyer, make_medkit, registry=graph),
        ],
    )

    assert offer.can_accept().accepted
    assert created == []
    receipt = offer.accept()

    medkit = created[0]
    assert buyer.has_asset("medkit")
    assert graph.get(medkit.uid) is medkit
    assert receipt.details[0]["kind"] == "catalog_asset"


def test_catalog_asset_commitment_rejects_unavailable_stock_before_creation() -> None:
    graph = Graph()
    buyer = graph.add_node(kind=GarageActor, label="buyer")
    stock = {"medkit": 0}
    created: list[Token] = []
    ShopItemType(label="medkit")

    def make_medkit() -> Token:
        token = Token[ShopItemType](token_from="medkit", label="catalog_medkit")
        created.append(token)
        return token

    offer = TransactionOffer(
        label="buy unavailable medkit",
        commitments=[
            MappingDeltaCommitment(stock, "medkit", -1),
            CatalogAssetCommitment(buyer, make_medkit, registry=graph),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "mutate mapping value: value below minimum: -1 < 0"
    assert created == []
    assert stock == {"medkit": 0}
    assert not buyer.has_asset("medkit")


def test_catalog_asset_commitment_rolls_back_stock_holder_and_registry() -> None:
    graph = Graph()
    buyer = graph.add_node(kind=GarageActor, label="buyer")
    stock = {"medkit": 1}
    created: list[Token] = []
    ShopItemType(label="medkit")
    before = graph.value_hash(), len(graph.members)

    def make_medkit() -> Token:
        token = Token[ShopItemType](token_from="medkit", label="catalog_medkit")
        created.append(token)
        return token

    offer = TransactionOffer(
        label="buy catalog medkit then fail",
        commitments=[
            MappingDeltaCommitment(stock, "medkit", -1),
            CatalogAssetCommitment(buyer, make_medkit, registry=graph),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    medkit = created[0]
    assert stock == {"medkit": 1}
    assert not buyer.has_asset("medkit")
    assert graph.get(medkit.uid) is None
    assert buyer.discrete_wallet_id is None
    assert (graph.value_hash(), len(graph.members)) == before


def test_transaction_offer_buys_installs_and_round_trips_vehicle_component() -> None:
    graph = Graph()
    buyer = graph.add_node(kind=GarageActor, label="buyer")
    shop = graph.add_node(kind=GarageActor, label="shop")
    vehicle = graph.add_node(kind=Vehicle, label="car")
    tires = part("slicks")
    buyer.gain_countable("cash", 1000)
    install_baseline(vehicle.loadout)

    offer = TransactionOffer(
        label="buy and install slicks",
        commitments=[
            CountableTransferCommitment(buyer, shop, "cash", 350),
            RegistryAddCommitment(graph, tires),
            ComponentAssignmentCommitment(
                vehicle.loadout,
                "tires",
                tires,
                validate_after=True,
                allow_replace=True,
            ),
        ],
    )

    receipt = offer.accept()

    assert buyer.wallet["cash"] == 650
    assert shop.wallet["cash"] == 350
    assert graph.get(tires.uid) is tires
    assert vehicle.loadout.get_slot("tires") == [tires]
    assert receipt.offer_label == "buy and install slicks"
    assert receipt.commitment_labels == [
        "transfer countable",
        "add registry item",
        "assign component",
    ]

    restored = Graph.structure(graph.unstructure())
    restored_vehicle = restored.find_one(Selector(label="car"))
    restored_tires = restored.find_one(Selector(label="slicks"))

    assert restored_vehicle.loadout.owner is restored_vehicle
    assert restored_vehicle.loadout.get_slot("tires") == [restored_tires]
    assert restored_vehicle.loadout.validate() == []


def test_transaction_offer_rolls_back_component_assignment_validation_failure() -> None:
    graph = Graph()
    buyer = graph.add_node(kind=GarageActor, label="buyer")
    shop = graph.add_node(kind=GarageActor, label="shop")
    vehicle = graph.add_node(kind=Vehicle, label="car", max_price=800)
    truck_chassis = part("truck_chassis")
    buyer.gain_countable("cash", 3000)
    install_baseline(vehicle.loadout)

    offer = TransactionOffer(
        label="buy too expensive chassis",
        commitments=[
            CountableTransferCommitment(buyer, shop, "cash", 1600),
            ComponentAssignmentCommitment(
                vehicle.loadout,
                "chassis",
                truck_chassis,
                validate_after=True,
                allow_replace=True,
            ),
        ],
    )

    with pytest.raises(ValueError, match="Price exceeds budget"):
        offer.accept()

    assert buyer.wallet["cash"] == 3000
    assert shop.wallet["cash"] == 0
    assert graph.get(truck_chassis.uid) is None
    assert vehicle.loadout.get_slot("chassis")[0].token_from == "mini_chassis"


def test_value_delta_commitment_binds_repair_service_state() -> None:
    vehicle = RepairTarget(hp=3, max_hp=10)
    service = {"repair_capacity": 10}

    offer = TransactionOffer(
        label="repair vehicle",
        commitments=[
            MappingDeltaCommitment(service, "repair_capacity", -5),
            ValueDeltaCommitment(
                get_value=lambda: vehicle.hp,
                set_value=lambda value: setattr(vehicle, "hp", int(value)),
                delta=5,
                max_value=vehicle.max_hp,
                detail_label="vehicle.hp",
            ),
        ],
    )

    receipt = offer.accept()

    assert service["repair_capacity"] == 5
    assert vehicle.hp == 8
    assert receipt.details[0]["kind"] == "mapping_delta"
    assert receipt.details[1]["label"] == "vehicle.hp"


def test_value_delta_commitment_rejects_over_repair_before_mutation() -> None:
    vehicle = RepairTarget(hp=8, max_hp=10)
    service = {"repair_capacity": 10}

    offer = TransactionOffer(
        label="over repair vehicle",
        commitments=[
            MappingDeltaCommitment(service, "repair_capacity", -5),
            ValueDeltaCommitment(
                get_value=lambda: vehicle.hp,
                set_value=lambda value: setattr(vehicle, "hp", int(value)),
                delta=5,
                max_value=vehicle.max_hp,
                detail_label="vehicle.hp",
            ),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "mutate value: value above maximum: 13 > 10"
    assert service["repair_capacity"] == 10
    assert vehicle.hp == 8


def test_value_delta_commitment_rolls_back_repair_service_state() -> None:
    vehicle = RepairTarget(hp=3, max_hp=10)
    service = {"repair_capacity": 10}

    offer = TransactionOffer(
        label="repair then fail",
        commitments=[
            MappingDeltaCommitment(service, "repair_capacity", -5),
            ValueDeltaCommitment(
                get_value=lambda: vehicle.hp,
                set_value=lambda value: setattr(vehicle, "hp", int(value)),
                delta=5,
                max_value=vehicle.max_hp,
                detail_label="vehicle.hp",
            ),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    assert service["repair_capacity"] == 10
    assert vehicle.hp == 3


def test_value_delta_commitment_preflights_cumulative_same_target_deltas() -> None:
    vehicle = RepairTarget(hp=7, max_hp=10)

    def get_hp() -> int:
        return vehicle.hp

    def set_hp(value: int | float) -> None:
        vehicle.hp = int(value)

    offer = TransactionOffer(
        label="over repair in pieces",
        commitments=[
            ValueDeltaCommitment(
                get_value=get_hp,
                set_value=set_hp,
                delta=2,
                max_value=vehicle.max_hp,
                planning_key=("vehicle", id(vehicle), "hp"),
            ),
            ValueDeltaCommitment(
                get_value=get_hp,
                set_value=set_hp,
                delta=2,
                max_value=vehicle.max_hp,
                planning_key=("vehicle", id(vehicle), "hp"),
            ),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "mutate value: value above maximum: 11 > 10"
    assert vehicle.hp == 7


def test_value_delta_commitment_requires_key_for_multiple_unkeyed_deltas() -> None:
    vehicle = RepairTarget(hp=7, max_hp=10)

    offer = TransactionOffer(
        label="ambiguous scalar repair",
        commitments=[
            ValueDeltaCommitment(
                get_value=lambda: vehicle.hp,
                set_value=lambda value: setattr(vehicle, "hp", int(value)),
                delta=2,
                max_value=vehicle.max_hp,
            ),
            ValueDeltaCommitment(
                get_value=lambda: vehicle.hp,
                set_value=lambda value: setattr(vehicle, "hp", int(value)),
                delta=2,
                max_value=vehicle.max_hp,
            ),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == (
        "mutate value: multiple unkeyed value deltas require planning_key"
    )
    assert vehicle.hp == 7


def test_mapping_delta_commitment_rolls_back_resource_mutations() -> None:
    station = {"fuel": 20}
    vehicle = {"fuel": 2}

    offer = TransactionOffer(
        label="refuel then fail",
        commitments=[
            MappingDeltaCommitment(station, "fuel", -8),
            MappingDeltaCommitment(vehicle, "fuel", 8, max_value=10),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    assert station["fuel"] == 20
    assert vehicle["fuel"] == 2


def test_mapping_delta_commitment_preflights_cumulative_same_key_deltas() -> None:
    service = {"repair_capacity": 5}

    offer = TransactionOffer(
        label="overspend repair capacity",
        commitments=[
            MappingDeltaCommitment(service, "repair_capacity", -4),
            MappingDeltaCommitment(service, "repair_capacity", -4),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "mutate mapping value: value below minimum: -3 < 0"
    assert service["repair_capacity"] == 5


def test_mapping_delta_commitment_can_drop_zero_and_restore_missing_key() -> None:
    ammo = {"rockets": 2}
    station: dict[str, int] = {}

    offer = TransactionOffer(
        label="reload rockets",
        commitments=[
            MappingDeltaCommitment(ammo, "rockets", -2, drop_zero=True),
            MappingDeltaCommitment(station, "spent_rockets", 2),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    assert ammo == {"rockets": 2}
    assert station == {}


def test_stat_delta_commitment_mutates_progression_stat() -> None:
    patient = {"health": Stat(fv=50.0)}
    clinic = {"healing_capacity": 20}

    offer = TransactionOffer(
        label="heal patient",
        commitments=[
            MappingDeltaCommitment(clinic, "healing_capacity", -10),
            StatDeltaCommitment(
                patient,
                "health",
                10.0,
                min_value=0.0,
                max_value=100.0,
            ),
        ],
    )

    receipt = offer.accept()

    assert clinic["healing_capacity"] == 10
    assert patient["health"].fv == 60.0
    assert receipt.details[1]["kind"] == "stat_delta"


def test_stat_delta_commitment_rolls_back_after_late_failure() -> None:
    patient = {"health": Stat(fv=50.0)}
    clinic = {"healing_capacity": 20}

    offer = TransactionOffer(
        label="heal then fail",
        commitments=[
            MappingDeltaCommitment(clinic, "healing_capacity", -10),
            StatDeltaCommitment(
                patient,
                "health",
                10.0,
                min_value=0.0,
                max_value=100.0,
            ),
            FailingCommitment(),
        ],
    )

    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()

    assert clinic["healing_capacity"] == 20
    assert patient["health"].fv == 50.0


def test_stat_delta_commitment_preflights_cumulative_same_stat_deltas() -> None:
    patient = {"health": Stat(fv=85.0)}

    offer = TransactionOffer(
        label="over heal in pieces",
        commitments=[
            StatDeltaCommitment(
                patient,
                "health",
                10.0,
                max_value=100.0,
            ),
            StatDeltaCommitment(
                patient,
                "health",
                10.0,
                max_value=100.0,
            ),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "mutate stat: value above maximum: 105.0 > 100.0"
    assert patient["health"].fv == 85.0


def test_stat_delta_commitment_rejects_missing_stat_before_mutation() -> None:
    patient = {"health": Stat(fv=50.0)}
    clinic = {"healing_capacity": 20}

    offer = TransactionOffer(
        label="heal missing stat",
        commitments=[
            MappingDeltaCommitment(clinic, "healing_capacity", -10),
            StatDeltaCommitment(patient, "morale", 10.0),
        ],
    )

    check = offer.can_accept()

    assert not check.accepted
    assert check.reason == "mutate stat: missing stat: morale"
    assert clinic["healing_capacity"] == 20
    assert patient["health"].fv == 50.0


# -- a trade is judged by where it ends up ----------------------------------------


class WeighedRack(ComponentManager[VehicleComponent]):
    """Two single places under one weight limit; ``far`` needs ``near`` filled."""

    slots: ClassVar[dict[str, Slot]] = {
        "near": Slot(name="near", selection_criteria={}, max_count=1),
        "far": Slot(name="far", selection_criteria={}, max_count=1, prerequisite_slots=["near"]),
    }


def rack(capacity: float, **parts: VehicleComponent) -> WeighedRack:
    held = WeighedRack(budgets=BudgetTracker())
    held.budgets.add_budget("weight", capacity)
    for slot_name, item in parts.items():
        held.assign(slot_name, item)
    return held


def two_actors() -> tuple[Graph, GarageActor, GarageActor]:
    graph = Graph()
    return graph, graph.add_node(kind=GarageActor, label="a"), graph.add_node(
        kind=GarageActor, label="b")


def refuses(offer: TransactionOffer, reason: str) -> None:
    """The check and the trade say the same thing."""
    assert reason in (offer.can_accept().reason or "")
    with pytest.raises(ValueError, match=reason):
        offer.accept()


def test_payments_from_one_purse_are_added_up() -> None:
    _, a, b = two_actors()
    a.gain_countable("cash", 10)
    refuses(TransactionOffer(commitments=[
        CountableTransferCommitment(a, b, "cash", 7),
        CountableTransferCommitment(a, b, "cash", 7),
    ]), "giver cannot provide")
    assert (a.wallet["cash"], b.wallet["cash"]) == (10, 0)


def test_a_seller_cannot_promise_the_last_one_twice() -> None:
    graph, shop, first = two_actors()
    second = graph.add_node(kind=GarageActor, label="c")
    shop.gain_countable("potion", 1)
    refuses(TransactionOffer(commitments=[
        CountableTransferCommitment(shop, first, "potion", 1),
        CountableTransferCommitment(shop, second, "potion", 1),
    ]), "giver cannot provide")
    assert shop.wallet["potion"] == 1


@pytest.mark.parametrize("pays_first", [True, False])
def test_a_trade_in_helps_pay_whichever_leg_comes_first(pays_first: bool) -> None:
    _, a, b = two_actors()
    a.gain_countable("cash", 3)
    b.gain_countable("cash", 5)
    legs = [CountableTransferCommitment(a, b, "cash", 8), CountableTransferCommitment(b, a, "cash", 5)]
    offer = TransactionOffer(commitments=legs if pays_first else legs[::-1])
    assert offer.can_accept().accepted
    receipt = offer.accept()
    assert (a.wallet["cash"], b.wallet["cash"]) == (0, 8)
    assert [d["amount"] for d in receipt.details] == [leg.amount for leg in offer.commitments]


@pytest.mark.parametrize("order", [("near", "far"), ("far", "near")])
def test_parts_trade_places_under_a_limit_with_no_room_for_both(order: tuple[str, str]) -> None:
    light, heavy = part("cheap_tires"), part("racing_suspension")
    held = rack(260, near=light, far=heavy)
    coming = {"near": part("racing_suspension"), "far": part("cheap_tires")}
    offer = TransactionOffer(commitments=[
        ComponentAssignmentCommitment(held, name, coming[name], allow_replace=True)
        for name in order
    ])
    assert offer.can_accept().accepted
    offer.accept()
    assert {name: held.get_slot(name) for name in held.slots} == {
        name: [item] for name, item in coming.items()}


def test_a_replacement_over_the_limit_says_so() -> None:
    held = rack(200, near=part("cheap_tires"))
    refuses(TransactionOffer(commitments=[
        ComponentAssignmentCommitment(held, "near", part("mini_chassis"), allow_replace=True),
    ]), "Insufficient weight")


def test_a_slot_may_need_another_that_the_same_trade_fills() -> None:
    held = rack(1000)
    offer = TransactionOffer(commitments=[
        ComponentAssignmentCommitment(held, "far", part("slicks")),
        ComponentAssignmentCommitment(held, "near", part("cheap_tires")),
    ])
    assert offer.can_accept().accepted
    offer.accept()
    assert held.validate() == []


def test_two_parts_cannot_share_a_place_and_neither_is_lost() -> None:
    held = rack(1000)
    # Both answer to the same name, which is how one used to go missing.
    items = [part("slicks"), part("slicks")]
    before = list(items)
    refuses(TransactionOffer(commitments=[
        AssetMoveCommitment(ListAssetHolder(items), ComponentSlotAssetHolder(held, "near"), item,
                            receiver_label=name)
        for item, name in zip(before, ("one", "two"), strict=True)
    ]), "Slot full")
    assert items == before


def test_same_named_things_change_hands_both_ways() -> None:
    graph, a, b = two_actors()
    mine = shop_token("sword")
    yours = Token[ShopItemType](token_from="sword", label="sword")
    graph.add(mine)
    graph.add(yours)
    a.add_asset(mine)
    b.add_asset(yours)
    offer = TransactionOffer(commitments=[
        AssetMoveCommitment(a, b, mine), AssetMoveCommitment(b, a, yours)])
    assert offer.can_accept().accepted
    offer.accept()
    assert a.has_asset(yours) and b.has_asset(mine)
    assert not a.has_asset(mine)


def test_a_failed_trade_puts_same_named_things_back_in_order() -> None:
    first, second, third = part("slicks"), part("cheap_tires"), part("slicks")
    items = [first, second, third]
    source, taker = ListAssetHolder(items), []
    with pytest.raises(RuntimeError, match="late failure"):
        TransactionOffer(commitments=[
            AssetMoveCommitment(source, ListAssetHolder(taker), first, receiver_label="one"),
            AssetMoveCommitment(source, ListAssetHolder(taker), third, receiver_label="two"),
            FailingCommitment(),
        ]).accept()
    assert [item.uid for item in items] == [first.uid, second.uid, third.uid]
    assert taker == []


def test_a_failed_trade_returns_a_part_the_rules_would_no_longer_admit() -> None:
    old = part("mini_chassis")
    held = rack(600, near=old)
    held.budgets.budgets["weight"].capacity = 100
    offer = TransactionOffer(commitments=[
        ComponentAssignmentCommitment(held, "near", part("cheap_tires"), allow_replace=True),
        FailingCommitment(),
    ])
    assert offer.can_accept().accepted
    with pytest.raises(RuntimeError, match="late failure"):
        offer.accept()
    assert held.get_slot("near") == [old]


def test_check_reports_what_the_finished_assembly_would_break() -> None:
    graph = Graph()
    vehicle = graph.add_node(kind=Vehicle, label="car", max_price=800)
    install_baseline(vehicle.loadout)
    before = graph.value_hash()
    refuses(TransactionOffer(commitments=[ComponentAssignmentCommitment(
        vehicle.loadout, "chassis", part("truck_chassis"),
        validate_after=True, allow_replace=True)]), "Price exceeds budget")
    assert graph.value_hash() == before


def test_a_full_container_still_loses_nothing() -> None:
    """Its own rule sees only what it holds, so the trade refuses where the check did not."""

    class RoomForOne(GarageActor):
        def can_receive_asset(self, asset: Token, giver: HasAssets | None = None) -> bool:
            return not self.assets

    graph = Graph()
    giver = graph.add_node(kind=GarageActor, label="giver")
    box = graph.add_node(kind=RoomForOne, label="box")
    things = [shop_token("medkit"), shop_token("permit")]
    for thing in things:
        graph.add(thing)
        giver.add_asset(thing)
    before = graph.value_hash()
    with pytest.raises(ValueError, match="receiver cannot receive asset"):
        TransactionOffer(commitments=[
            AssetMoveCommitment(giver, box, thing) for thing in things]).accept()
    assert list(giver.assets.values()) == things
    assert box.discrete_wallet_id is None
    assert graph.value_hash() == before


@pytest.mark.parametrize("preview", [None, "slicks"])
def test_a_catalog_item_cannot_push_out_what_already_has_its_name(preview: str | None) -> None:
    """The check can only go by a preview, so the item itself is asked about once it exists."""
    mine = part("cheap_tires")
    inventory = VehiclePartInventory(items={"cheap_tires": mine})
    offer = TransactionOffer(commitments=[
        CatalogAssetCommitment(
            inventory, lambda: part("cheap_tires"), preview=part(preview) if preview else None),
        FailingCommitment(),
    ])
    with pytest.raises(ValueError, match="receiver already holds asset key"):
        offer.accept()
    assert inventory.all_items() == [mine]
    assert inventory.get_asset("cheap_tires") is mine
