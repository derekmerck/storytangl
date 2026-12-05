"""Witnesses for one template applied many times in a lazy world.

An eager world applies every declaration once, at its own site, so declaration,
placement and path all coincide. A lazy world may apply one template many times:
one lair template, one lair near each town. These tests make those applications
with the engine's own runtime primitives, since no authored vocabulary yet names
an anchor or existence inputs, then walk ordinary choices.

Each witness was a strict xfail for one assumption in the inventory in
``docs/src/design/planning/AFFORDANCE_MODEL.md`` ("Eager-world inheritances").
They pass through one identity rule: a declared child lives at
``instance_uid(instance, declaration)`` and is looked up inside the nearest
enclosing instance first (``in_scope``). The control runs the same harness with
one lair.
"""

from __future__ import annotations

import pytest

from tangl.core import Selector, instance_uid
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.story import Action, Block, InitMode, World
from tangl.story.episode import Scene
from tangl.story.fabula.materializer import StoryMaterializer
from tangl.vm import Ledger
from tangl.vm.provision import MaterializeRole
from tangl.vm.provision.materialization import materialize_template_entity
from tangl.vm.runtime.frame import PhaseCtx

import tangl.story  # noqa: F401 - ensure story handlers are registered

LAIR_WORLD = {
    "label": "lair_near_each_town",
    "metadata": {"start_at": "towns.north"},
    "scenes": {
        "towns": {"blocks": {
            "north": {"content": "North", "actions": [{"text": "Walk south", "successor": "south"}]},
            "south": {"content": "South", "actions": [{"text": "Walk north", "successor": "north"}]},
        }},
        "lair": {"blocks": {
            "mouth": {"content": "The mouth", "actions": [{"text": "Go deeper", "successor": "den"}]},
            "den": {"content": "The den", "actions": [{"text": "Leave", "successor": "towns.south"}]},
        }},
    },
}


class _Walk:
    """A lazy story whose test applies the lair template at chosen towns."""

    def __init__(self) -> None:
        self.world = World.from_script_data(script_data=LAIR_WORLD)
        self.graph = self.world.create_story("lairs", init_mode=InitMode.LAZY).graph
        self.ledger = Ledger.from_graph(self.graph)
        self.lair_template = self.world.templates.find_one(Selector(label="lair"))

    @property
    def cursor(self) -> Block:
        return self.ledger.cursor

    def choose(self, text: str) -> None:
        edges = self.cursor.edges_out(Selector(has_kind=Action))
        self.ledger.resolve_choice(next(edge for edge in edges if edge.text == text).uid)

    def apply_lair(self, town: Block) -> Scene:
        """Apply the lair template near ``town`` and offer its mouth from there."""
        ctx = PhaseCtx(graph=self.graph, cursor_id=town.uid)
        lair = materialize_template_entity(
            self.lair_template, _ctx=ctx, role=MaterializeRole.PROVISION_INTERMEDIATE,
        )
        self.graph.add(lair)
        lair.locals["near"] = town.label
        mouth = StoryMaterializer()._ensure_runtime_container_entry(
            graph=self.graph, template=self.lair_template, container=lair, _ctx=ctx,
        )
        Action(registry=self.graph, predecessor_id=town.uid, successor_id=mouth.uid,
               text="Seek the lair")
        return lair

    def enter_den(self) -> Block:
        self.choose("Seek the lair")
        self.choose("Go deeper")
        return self.cursor


def test_control_one_lair_provisions_its_own_den() -> None:
    walk = _Walk()
    lair = walk.apply_lair(walk.cursor)

    den = walk.enter_den()

    assert den.label == "den"
    assert den.parent is lair


def test_child_lands_in_the_instance_it_was_reached_from() -> None:
    walk = _Walk()
    walk.apply_lair(walk.cursor)  # north's lair, never visited
    walk.choose("Walk south")
    south_lair = walk.apply_lair(walk.cursor)

    den = walk.enter_den()

    assert den.parent is south_lair


def test_each_instance_reaches_its_own_child() -> None:
    walk = _Walk()
    walk.apply_lair(walk.cursor)
    north_den = walk.enter_den()
    walk.choose("Leave")
    walk.apply_lair(walk.cursor)

    south_den = walk.enter_den()

    assert south_den is not north_den



def test_two_lairs_are_independent_through_reopen_and_replay() -> None:
    walk = _Walk()
    den_declaration = walk.world.find_template("lair.den")
    north_lair = walk.apply_lair(walk.cursor)
    north_den = walk.enter_den()
    north_den.locals["hoard"] = "gold"
    walk.choose("Leave")
    south_lair = walk.apply_lair(walk.cursor)
    # Hand-made applications are not ledger events; step once so the south
    # lair is part of the state that rollback returns to.
    walk.choose("Walk north")
    walk.choose("Walk south")
    before_south = walk.ledger.step
    south_den = walk.enter_den()

    # Each den lives at its address inside its own lair, with its own state.
    assert north_den.uid == instance_uid(north_lair.uid, den_declaration.uid)
    assert south_den.uid == instance_uid(south_lair.uid, den_declaration.uid)
    assert "hoard" not in south_den.locals

    # Reopen from JSON, then revisit both dens by play.
    walk.ledger = Ledger.structure(Json.deserialize(Json.serialize(walk.ledger.unstructure())))
    walk.choose("Leave")
    walk.choose("Walk north")
    assert walk.enter_den().uid == north_den.uid
    assert walk.cursor.locals["hoard"] == "gold"
    walk.choose("Leave")
    assert walk.enter_den().uid == south_den.uid
    assert len(list(walk.ledger.graph.find_all(Selector(has_kind=Block, label="den")))) == 2

    # Roll back to before the south den existed; replaying the descent
    # rebuilds it at the same address.
    walk.ledger.rollback_to_step(before_south, reason="replay")
    assert walk.ledger.graph.get(south_den.uid) is None
    assert walk.enter_den().uid == south_den.uid
