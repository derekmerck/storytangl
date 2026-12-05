"""Witnesses for one template applied many times in a lazy world.

An eager world applies every declaration once, at its own site, so declaration,
placement and path all coincide. A lazy world may apply one template many times:
one lair template, one lair near each town. A template is an affordance for
the provisioner: its ``receiver`` names which live node gets an instance (a
town), and the nearest one around the request receives it. Each town's "Seek the lair"
makes that town's lair in play, inside the step that needs it, at
``instance_uid(town, lair)``.

Each witness was a strict xfail for one assumption in the inventory in
``docs/src/design/planning/AFFORDANCE_MODEL.md`` ("Eager-world inheritances").
They pass through one identity rule: an instance lives at
``instance_uid(site, declaration)``, where the site is its receiver or its
parent instance, and is looked up inside the nearest enclosing instance first
(``in_scope``). The control runs the same harness with one lair.
"""

from __future__ import annotations

import pytest

import copy

from tangl.core import Selector, in_scope, instance_uid
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.story import Action, Block, InitMode, World
from tangl.story.episode import Scene
from tangl.story.fabula import StoryCompiler
from tangl.story.fabula.types import ResolutionError
from tangl.story.fabula.materializer import StoryMaterializer, action_destination_requirement
from tangl.vm import Dependency, Ledger, ProvisionPolicy, Requirement
from tangl.vm.provision import Resolver

import tangl.story  # noqa: F401 - ensure story handlers are registered

LAIR_WORLD = {
    "label": "lair_near_each_town",
    "metadata": {"start_at": "towns.north"},
    "scenes": {
        "towns": {"blocks": {
            "north": {"content": "North", "tags": ["town"], "actions": [
                {"text": "Walk south", "successor": "south"},
                {"text": "Seek the lair", "successor": "lair.mouth"},
            ]},
            "south": {"content": "South", "tags": ["town"], "actions": [
                {"text": "Walk north", "successor": "north"},
                {"text": "Seek the lair", "successor": "lair.mouth"},
            ]},
        }},
        # One lair per town: the town it is requested from receives it.
        "lair": {"receiver": {"has_tags": ["town"]}, "blocks": {
            "mouth": {"content": "The mouth", "actions": [{"text": "Go deeper", "successor": "den"}]},
            "den": {"content": "The den", "actions": [{"text": "Leave", "successor": "towns.south"}]},
        }},
    },
}


class _Walk:
    """A lazy story with a lair near each town, reached by ordinary choices."""

    def __init__(self, mode: InitMode = InitMode.LAZY) -> None:
        self.world = World.from_script_data(script_data=LAIR_WORLD)
        self.graph = self.world.create_story("lairs", init_mode=mode).graph
        self.ledger = Ledger.from_graph(self.graph, entry_id=self.graph.initial_cursor_id)
        self.lair_template = self.world.find_template("lair")

    @property
    def cursor(self) -> Block:
        return self.ledger.cursor

    def choose(self, text: str) -> None:
        edges = self.cursor.edges_out(Selector(has_kind=Action))
        self.ledger.resolve_choice(next(edge for edge in edges if edge.text == text).uid)

    def lair_of(self, town: Block) -> Scene:
        return self.ledger.graph.get(instance_uid(town.uid, self.lair_template.uid))

    def enter_den(self) -> Block:
        self.choose("Seek the lair")
        self.choose("Go deeper")
        return self.cursor


def test_control_one_lair_provisions_its_own_den() -> None:
    walk = _Walk()
    north = walk.cursor

    den = walk.enter_den()

    assert den.label == "den"
    assert den.parent is walk.lair_of(north)
    assert den.parent.receiver_id == north.uid


def test_child_lands_in_the_instance_it_was_reached_from() -> None:
    walk = _Walk()
    walk.choose("Walk south")
    south = walk.cursor

    den = walk.enter_den()

    assert den.parent is walk.lair_of(south)


@pytest.mark.parametrize("mode", [InitMode.EAGER, InitMode.LAZY])
def test_each_instance_reaches_its_own_child(mode: InitMode) -> None:
    walk = _Walk(mode)
    den_declaration = walk.world.find_template("lair.den")
    north_den = walk.enter_den()
    walk.choose("Leave")
    south_den = walk.enter_den()
    towns = {town.label: town for town in walk.graph.find_all(Selector(has_tags={"town"}))}

    # Both modes apply the lair to each town at the same address.
    for town, den in (("north", north_den), ("south", south_den)):
        assert den.uid == instance_uid(walk.lair_of(towns[town]).uid, den_declaration.uid)


def test_two_lairs_are_independent_through_reopen_and_replay() -> None:
    walk = _Walk()
    den_declaration = walk.world.find_template("lair.den")
    north_lair_id = instance_uid(walk.cursor.uid, walk.lair_template.uid)
    north_den = walk.enter_den()
    north_den.locals["hoard"] = "gold"
    before_south = walk.ledger.step
    walk.choose("Leave")
    south_lair_id = instance_uid(walk.cursor.uid, walk.lair_template.uid)
    south_den = walk.enter_den()

    # Each den lives at its address inside its own lair, with its own state.
    assert north_den.uid == instance_uid(north_lair_id, den_declaration.uid)
    assert south_den.uid == instance_uid(south_lair_id, den_declaration.uid)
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

    # The south lair was made in play, so it is part of the ledger: rolling
    # back to before the reader went south removes it, and replaying the walk
    # rebuilds it, and its den, at the same addresses.
    walk.ledger.rollback_to_step(before_south, reason="replay")
    assert walk.ledger.graph.get(south_lair_id) is None
    assert walk.ledger.graph.get(south_den.uid) is None
    walk.choose("Leave")
    assert walk.enter_den().uid == south_den.uid


def test_a_child_is_provisioned_in_its_requesters_instance_not_the_readers() -> None:
    """The den is prepared while the reader still stands in the south town.

    Choosing "Seek the lair" readies the mouth's own destinations before the
    reader arrives, so the requester (the mouth's action) is not the reader's
    cursor. Its derived context scopes the lookup to the south lair.
    """
    walk = _Walk()
    walk.choose("Walk south")
    south = walk.cursor

    walk.choose("Seek the lair")

    dens = list(walk.ledger.graph.find_all(Selector(has_kind=Block, label="den")))
    south_lair = walk.lair_of(south)
    assert [den.uid for den in dens] == [instance_uid(south_lair.uid, walk.world.find_template("lair.den").uid)]


def test_reprovisioning_a_declared_child_finds_it_without_rebuilding_it(monkeypatch) -> None:
    walk = _Walk()
    walk.choose("Walk south")
    south = walk.cursor
    made: list[str] = []
    finalized: list[str] = []
    materialize, post_materialize = (
        StoryMaterializer.story_materialize_template, StoryMaterializer.story_post_materialize,
    )
    monkeypatch.setattr(StoryMaterializer, "story_materialize_template", lambda self, template, *args: (
        made.append(template.get_label()) or materialize(self, template, *args)
    ))
    monkeypatch.setattr(StoryMaterializer, "story_post_materialize", lambda self, **kw: (
        finalized.append(kw["entity"].get_label()) or post_materialize(self, **kw)
    ))
    walk.choose("Seek the lair")
    south_lair = walk.lair_of(south)
    den = walk.ledger.graph.get(instance_uid(south_lair.uid, walk.world.find_template("lair.den").uid))
    assert (made.count("lair.den"), finalized.count("den")) == (1, 1)
    den.locals["hoard"] = "silver"

    # A second request for the same declaration from the same site, allowed
    # only to create: the address is found first, so nothing is made.
    go_deeper = next(e for e in walk.cursor.edges_out(Selector(has_kind=Action)) if e.text == "Go deeper")
    requirement = action_destination_requirement(go_deeper)
    requirement.provision_policy = ProvisionPolicy.CREATE
    again = Dependency(registry=walk.graph, label="destination", predecessor_id=go_deeper.uid,
                       requirement=requirement)
    ctx = walk.ledger.get_frame()._make_ctx().derive(cursor_id=walk.cursor.uid)
    allocations = walk.ledger.allocation_counter
    made.clear(), finalized.clear()

    assert Resolver.from_ctx(ctx).resolve_dependency(again, _ctx=ctx)

    assert again.successor is den and den.locals["hoard"] == "silver"
    assert (made, finalized) == ([], [])
    assert walk.ledger.allocation_counter == allocations


DECLARED_LAIR_WORLD = copy.deepcopy(LAIR_WORLD)
del DECLARED_LAIR_WORLD["scenes"]["lair"]["receiver"]  # the old lair: one, at its own site


@pytest.mark.parametrize("mode", [InitMode.EAGER, InitMode.LAZY])
def test_eager_and_lazy_place_the_declared_den_at_the_same_address(mode: InitMode) -> None:
    world = World.from_script_data(script_data=DECLARED_LAIR_WORLD)
    graph = world.create_story(f"declared_{mode.value}", init_mode=mode).graph
    ledger = Ledger.from_graph(graph, entry_id=graph.initial_cursor_id)
    for text in ("Seek the lair", "Go deeper"):
        edges = ledger.cursor.edges_out(Selector(has_kind=Action))
        ledger.resolve_choice(next(edge for edge in edges if edge.text == text).uid)

    lair = graph.get(instance_uid(graph.uid, world.find_template("lair").uid))
    assert ledger.cursor.uid == instance_uid(lair.uid, world.find_template("lair.den").uid)
    assert ledger.cursor.parent is lair


def _world_without_town_tag_on(label: str, *, scene_tag: bool = False) -> World:
    script = copy.deepcopy(LAIR_WORLD)
    del script["scenes"]["towns"]["blocks"][label]["tags"]
    if scene_tag:
        script["scenes"]["towns"]["tags"] = ["town"]
    return World.from_script_data(script_data=script)


def test_a_template_is_not_offered_where_nothing_receives_it() -> None:
    """No template is offered for "Seek the lair" from an untagged town.

    The choice is then a dangling destination, reported when the story starts
    rather than advertised and refused when taken.
    """
    world = _world_without_town_tag_on("north")
    with pytest.raises(ResolutionError, match="no_template.*lair.mouth"):
        world.create_story("unreceived", init_mode=InitMode.LAZY)


def test_the_nearest_receiver_gets_its_own_instance() -> None:
    """North is received by the towns scene; south, a nearer town, by itself."""
    world = _world_without_town_tag_on("north", scene_tag=True)
    graph = world.create_story("nested", init_mode=InitMode.LAZY).graph
    ledger = Ledger.from_graph(graph, entry_id=graph.initial_cursor_id)

    def choose(text: str) -> None:
        edges = ledger.cursor.edges_out(Selector(has_kind=Action))
        ledger.resolve_choice(next(edge for edge in edges if edge.text == text).uid)

    choose("Seek the lair")
    scene_lair = ledger.cursor.parent
    choose("Go deeper")
    choose("Leave")
    south = ledger.cursor
    choose("Seek the lair")

    assert scene_lair.receiver_id == south.parent.uid
    assert ledger.cursor.parent.uid == instance_uid(south.uid, world.find_template("lair").uid)


# The converse: one lair for the whole story, reached from many towns. The
# declaration has no receiver, so it lives at instance_uid(graph, lair).
# Access is separate from existence: south may seek it only once heard of.
SHARED_LAIR_WORLD = copy.deepcopy(DECLARED_LAIR_WORLD)
SHARED_LAIR_WORLD["scenes"]["towns"]["blocks"]["south"]["actions"][1]["conditions"] = [
    "graph.locals.get('heard_of_lair', False)",
]
SHARED_LAIR_WORLD["scenes"]["lair"]["blocks"]["den"]["effects"] = [
    "graph.locals['heard_of_lair'] = True",
]


def test_one_lair_for_the_story_is_shared_by_every_town() -> None:
    world = World.from_script_data(script_data=SHARED_LAIR_WORLD)
    graph = world.create_story("shared", init_mode=InitMode.LAZY).graph
    ledger = Ledger.from_graph(graph, entry_id=graph.initial_cursor_id)

    def choose(text: str) -> None:
        edges = ledger.cursor.edges_out(Selector(has_kind=Action))
        ledger.resolve_choice(next(edge for edge in edges if edge.text == text).uid)

    def dens() -> list[Block]:
        return list(ledger.graph.find_all(Selector(has_kind=Block, label="den")))

    lair_id = instance_uid(graph.uid, world.find_template("lair").uid)
    den_id = instance_uid(lair_id, world.find_template("lair.den").uid)

    # South may not seek a lair it has not heard of, though the lair exists
    # for the whole story.
    choose("Walk south")
    with pytest.raises(ValueError):
        choose("Seek the lair")
    before_hearing = ledger.step
    choose("Walk north")

    choose("Seek the lair")
    choose("Go deeper")
    assert ledger.cursor.uid == den_id
    ledger.cursor.locals["hoard"] = "taken"
    choose("Leave")

    # From south, now that it has heard, the same den, with north's change.
    ledger = Ledger.structure(Json.deserialize(Json.serialize(ledger.unstructure())))
    choose("Seek the lair")
    choose("Go deeper")
    assert ledger.cursor.uid == den_id and ledger.cursor.locals["hoard"] == "taken"
    assert [den.uid for den in dens()] == [den_id]
    assert ledger.cursor.parent.receiver_id is None

    # Rolling back to before anyone heard of it removes the den; replaying
    # through north rebuilds it at the same address.
    ledger.rollback_to_step(before_hearing, reason="replay")
    assert ledger.graph.get(den_id) is None
    choose("Walk north")
    choose("Seek the lair")
    choose("Go deeper")
    assert ledger.cursor.uid == den_id


def test_visibility_of_a_received_instance_needs_its_template() -> None:
    walk = _Walk()
    north = walk.cursor
    lair = walk.enter_den().parent
    walk.graph.bind_factory(None)

    with pytest.raises(LookupError, match="no template"):
        in_scope(lair, north)


@pytest.mark.parametrize("receiver, message", [
    ({"has_tagz": ["town"]}, "do not have"),
    ({}, "nonempty mapping"),
    (["town"], "nonempty mapping"),
    ({"has_kind": "Block"}, "does not evaluate"),  # kinds are not resolved here
])
def test_malformed_receiver_criteria_are_compile_errors(receiver, message) -> None:
    script = copy.deepcopy(LAIR_WORLD)
    script["scenes"]["lair"]["receiver"] = receiver
    with pytest.raises(ValueError, match=message):
        World.from_script_data(script_data=script)


def test_a_receiver_is_part_of_a_template_definition_and_absent_ones_change_nothing() -> None:
    received = World.from_script_data(script_data=LAIR_WORLD).find_template("lair")
    declared = World.from_script_data(
        script_data={**DECLARED_LAIR_WORLD, "label": "one_old_lair"},
    ).find_template("lair")
    assert received.content_hash() != declared.content_hash()
    assert "receiver" not in declared.get_hashable_content()
    assert received.get_hashable_content()["receiver"] == {"has_tags": ["town"]}


def test_a_receiver_survives_decompiling_and_recompiling() -> None:
    compiler = StoryCompiler()
    first = compiler.decompile(compiler.compile(LAIR_WORLD))
    assert first["scenes"]["lair"]["receiver"] == {"has_tags": ["town"]}
    assert "receiver" not in compiler.decompile(compiler.compile(DECLARED_LAIR_WORLD))["scenes"]["lair"]
    assert compiler.decompile(compiler.compile(first)) == first


def test_receiver_criteria_accept_fields_and_check_each_criterion() -> None:
    by_label = copy.deepcopy(LAIR_WORLD)
    by_label["label"] = "lair_by_label"
    by_label["scenes"]["lair"]["receiver"] = {"label": "north"}
    assert World.from_script_data(script_data=by_label).find_template("lair").receiver == {"label": "north"}

    # The tag misses the probe, but the bad kind is still found.
    mixed = copy.deepcopy(LAIR_WORLD)
    mixed["scenes"]["lair"]["receiver"] = {"has_tags": ["town"], "has_kind": "Block"}
    with pytest.raises(ValueError, match="has_kind does not evaluate"):
        World.from_script_data(script_data=mixed)


def test_a_received_template_asked_for_from_inside_its_instance_is_that_instance() -> None:
    walk = _Walk()
    north = walk.cursor
    walk.choose("Seek the lair")
    lair = walk.lair_of(north)
    requirement = Requirement(has_kind=Scene, has_identifier="lair", provision_policy=ProvisionPolicy.CREATE)
    ctx = walk.ledger.get_frame()._make_ctx().derive(cursor_id=walk.cursor.uid)

    assert Resolver.from_ctx(ctx).resolve_requirement(requirement, _ctx=ctx) is lair


def _south_with_no_lair_yet() -> tuple[World, Ledger, Block]:
    """South, in a world where no town offers the lair, so nothing has made one."""
    script = copy.deepcopy(LAIR_WORLD)
    script["label"] = "no_lair_sought"
    for town in script["scenes"]["towns"]["blocks"].values():
        town["actions"] = town["actions"][:1]
    world = World.from_script_data(script_data=script)
    graph = world.create_story("no_lair_sought", init_mode=InitMode.LAZY).graph
    ledger = Ledger.from_graph(graph, entry_id=graph.initial_cursor_id)
    ledger.resolve_choice(next(iter(ledger.cursor.edges_out(Selector(has_kind=Action)))).uid)
    assert not list(graph.find_all(Selector(templ_id=world.find_template("lair").uid)))
    return world, ledger, ledger.cursor


def test_resolving_a_received_template_without_a_dependency_still_addresses_it() -> None:
    world, ledger, south = _south_with_no_lair_yet()
    lair_template = world.find_template("lair")
    requirement = Requirement(has_kind=Scene, has_identifier="lair", provision_policy=ProvisionPolicy.CREATE)
    ctx = ledger.get_frame()._make_ctx().derive(cursor_id=south.uid)

    lair = Resolver.from_ctx(ctx).resolve_requirement(requirement, _ctx=ctx)

    assert lair.uid == instance_uid(south.uid, lair_template.uid)
    assert lair.receiver_id == south.uid


def test_a_received_fallback_template_is_addressed_like_any_other() -> None:
    world, ledger, south = _south_with_no_lair_yet()
    lair_template = world.find_template("lair")
    requirement = Requirement(
        has_kind=Scene, has_identifier="no_such_lair", provision_policy=ProvisionPolicy.CREATE,
        fallback_templ=lair_template,
    )
    ctx = ledger.get_frame()._make_ctx().derive(cursor_id=south.uid)

    lair = Resolver.from_ctx(ctx).resolve_requirement(requirement, _ctx=ctx)

    assert lair.uid == instance_uid(south.uid, lair_template.uid)
    assert lair.receiver_id == south.uid
