"""Witnesses for eager-world assumptions that break when one template has many instances.

An eager world applies every declaration once, at its own site, so declaration,
placement and path all coincide. A lazy world may apply one template many times:
one lair template, one lair near each town. These tests make those applications
with the engine's own runtime primitives, since no authored vocabulary yet names
an anchor or existence inputs, then walk ordinary choices.

Each ``xfail(strict=True)`` names one assumption from the inventory in
``docs/src/design/planning/AFFORDANCE_MODEL.md`` ("Eager-world inheritances").
The unmarked controls run the same harness with one lair, so a witness fails
because the second application exists, not because the harness is wrong.
"""

from __future__ import annotations

import pytest

from tangl.core import Selector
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
            "south": {"content": "South"},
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


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "Assumption 1, declaration parent = runtime parent: Resolver._parent_for_chain_plan "
    "places the den under the node found at its declaration's parent path ('lair'), "
    "the first top-level lair, not the lair instance the reader is in."
))
def test_child_lands_in_the_instance_it_was_reached_from() -> None:
    walk = _Walk()
    walk.apply_lair(walk.cursor)  # north's lair, never visited
    walk.choose("Walk south")
    south_lair = walk.apply_lair(walk.cursor)

    den = walk.enter_den()

    assert den.parent is south_lair


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "Assumption 2, a template label is its path: 'lair.den' names one runtime node. "
    "Action wiring (_find_runtime_entity), FindProvisioner and _existing_target_provider "
    "each find the north lair's den by that path."
))
def test_each_instance_reaches_its_own_child() -> None:
    walk = _Walk()
    walk.apply_lair(walk.cursor)
    north_den = walk.enter_den()
    walk.choose("Leave")
    walk.apply_lair(walk.cursor)

    south_den = walk.enter_den()

    assert south_den is not north_den

