"""Authored role and setting criteria reach the compiled Requirement (#801).

A Role narrows its provider with ``actor_criteria``. EAGER casting must honour
it: an Actor that fails the criteria is never cast, even when it ranks first or
when the role names it by reference.
"""
from __future__ import annotations

import pytest

from tangl.core import Selector
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.story import Actor, InitMode, Location, Scene, World
from tangl.story.concepts import Role, Setting
from tangl.story.fabula.types import GraphInitializationError
from tangl.vm import Ledger


def _script(label: str, *, role: dict, actors: dict | None = None) -> dict:
    return {
        "label": label, "metadata": {"start_at": "committee.session"},
        # Madeleine comes first, so a criteria-blind cast picks her.
        "actors": actors or {"madeleine": {"name": "Madeleine"},
                             "lucien": {"name": "Lucien", "tags": ["proxy"]}},
        "scenes": {"committee": {
            "roles": {"proxy": role},
            "blocks": {"session": {"content": "{{ proxy.name }}"}}}},
    }


def _cast(label: str, **kwargs):
    world = World.from_script_data(script_data=_script(label, **kwargs))
    graph = world.create_story(f"{label}_run", init_mode=InitMode.EAGER).graph
    scene = graph.find_one(Selector(has_kind=Scene, label="committee"))
    return graph, next(scene.edges_out(Selector(has_kind=Role, label="proxy")))


def test_eager_casting_honours_actor_criteria_and_survives_json_restore():
    graph, role = _cast("criteria_cast", role={"actor_criteria": {"has_tags": ["proxy"]}})
    madeleine = graph.find_one(Selector(has_kind=Actor, label="madeleine"))
    lucien = graph.find_one(Selector(has_kind=Actor, label="lucien"))

    assert role.requirement.has_tags == ["proxy"]
    assert not role.requirement.satisfied_by(madeleine)
    assert role.provider is lucien

    ledger = Ledger.from_graph(graph, entry_id=graph.initial_cursor_id)
    restored = Ledger.structure(Json.deserialize(Json.serialize(ledger.unstructure())))
    restored_role = restored.graph.get(role.uid)
    assert restored_role.provider is restored.graph.get(lucien.uid)
    assert restored_role.requirement.has_tags == ["proxy"]
    assert not restored_role.requirement.satisfied_by(restored.graph.get(madeleine.uid))


@pytest.mark.parametrize(
    ("label", "role", "actors"),
    [
        ("criteria_none", {"actor_criteria": {"has_tags": ["proxy"]}},
         {"madeleine": {"name": "Madeleine"}}),
        # A reference does not override the criteria: the named actor must match too.
        ("criteria_ref", {"actor_ref": "madeleine", "actor_criteria": {"has_tags": ["proxy"]}},
         None),
    ],
)
def test_eager_refuses_to_cast_an_actor_that_fails_the_criteria(label, role, actors):
    world = World.from_script_data(
        script_data=_script(label, role={**role, "policy": "EXISTING"}, actors=actors),
    )
    with pytest.raises(GraphInitializationError) as raised:
        world.create_story(f"{label}_run", init_mode=InitMode.EAGER)

    (unresolved,) = raised.value.report.unresolved_hard
    assert unresolved.label == "proxy"


def test_setting_criteria_reach_the_requirement():
    script = _script("setting_criteria", role={"actor_ref": "lucien"})
    script["locations"] = {"salon": {"name": "Salon"}, "hall": {"name": "Hall", "tags": ["hall"]}}
    script["scenes"]["committee"]["settings"] = {"venue": {"location_criteria": {"has_tags": ["hall"]}}}
    graph = World.from_script_data(script_data=script).create_story(
        "setting_criteria_run", init_mode=InitMode.EAGER,
    ).graph
    scene = graph.find_one(Selector(has_kind=Scene, label="committee"))
    venue = next(scene.edges_out(Selector(has_kind=Setting, label="venue")))

    assert venue.provider is graph.find_one(Selector(has_kind=Location, label="hall"))


@pytest.mark.parametrize(
    ("role", "message"),
    [
        ({"has_tags": ["proxy"]}, r"keys no roles spec honours: \['has_tags'\]"),
        ({"actor_conditions": ["ready"]}, r"keys no roles spec honours: \['actor_conditions'\]"),
        ({"actor_criteria": {"has_kind": "Suitor"}}, r"cannot set \['has_kind'\]"),
        # Requirement bookkeeping would be taken as state, never matched.
        ({"actor_criteria": {"resolution_reason": "proxy"}}, r"cannot set \['resolution_reason'\]"),
        ({"actor_criteria": {"provider_id": None}}, r"cannot set \['provider_id'\]"),
        # The matcher skips these, so they would constrain nothing.
        ({"actor_criteria": {"adapted_spec": "proxy"}}, r"cannot set \['adapted_spec'\]"),
        ({"actor_criteria": {}}, "nonempty mapping"),
    ],
)
def test_role_keys_nothing_honours_are_refused(role, message):
    with pytest.raises(ValueError, match=message):
        World.from_script_data(script_data=_script(f"refused_{len(message)}", role=role))
