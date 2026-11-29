"""A template's id is its content; runtime entities find their templates by that id."""
from __future__ import annotations

from pathlib import Path

import pytest

from tangl.core import EntityTemplate, Selector, TemplateRegistry
from tangl.journal.fragments import ChoiceFragment
from tangl.persistence import PersistenceManagerFactory
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.service import ServiceManager
from tangl.service.response import DirectEdgeRequest
from tangl.story import Action, Block, InitMode, World
from tangl.story.concepts import Actor
from tangl.story.fabula.compiler import StoryCompiler
from tangl.vm import Ledger


def _action(graph, text: str) -> Action:
    return next(edge for edge in graph.find_all(Selector(has_kind=Action)) if edge.text == text)


def _block_templates(script: dict):
    registry = StoryCompiler().compile(script).template_registry
    return registry, lambda label: registry.find_one(Selector(label=label))


def test_restore_against_recompiled_world_finds_every_template_by_id(monkeypatch) -> None:
    script = {
        "label": "content_id_world", "metadata": {"start_at": "intro.start"},
        "scenes": {
            "intro": {"blocks": {
                "start": {"actions": [{"text": "Enter", "successor": "middle"}]},
                "middle": {"actions": [{"text": "Go", "successor": "shared.hall"}]},
            }},
            "shared": {"blocks": {
                "hall": {"actions": [{"text": "Onward", "successor": "room"}]},
                "room": {"content": "Room"},
            }},
        },
    }
    world = World.from_script_data(script_data=script)
    ledger = Ledger.from_graph(world.create_story("story", init_mode=InitMode.LAZY).graph)
    ledger.resolve_choice(_action(ledger.graph, "Enter").uid)
    assert ledger.graph.find_one(Selector(has_kind=Block, label="room")) is None
    # Every realized node (Actions keep their declarations on the Block template).
    realized = [entity for entity in ledger.graph.values()
                if entity.templ_hash is not None and not isinstance(entity, Action)]
    expected = {entity.uid: ledger.graph.template_for(entity).uid for entity in realized}
    assert {entity.label for entity in realized} >= {"intro", "start", "middle"}
    saved = Json.serialize(ledger.unstructure())

    recompiled = StoryCompiler().compile(script).template_registry
    assert set(recompiled.keys()) == set(world.templates.keys())
    monkeypatch.setitem(world.__dict__, "templates", recompiled)

    def no_template_work(*_args, **_kwargs):
        pytest.fail("restore hashed or scanned templates")

    with monkeypatch.context() as patch:
        # Restore is one id lookup per entity: no hashing, no registry scans.
        patch.setattr(EntityTemplate, "get_hashable_content", no_template_work)
        patch.setattr(TemplateRegistry, "find_all", no_template_work)
        restored = Ledger.structure(Json.deserialize(saved))
        graph = restored.graph
        found = {uid: graph.template_for(graph.get(uid)) for uid in expected}
    assert all(found[uid] is recompiled.get(template_id) for uid, template_id in expected.items())
    restored.resolve_choice(_action(graph, "Go").uid)
    restored.resolve_choice(_action(graph, "Onward").uid)
    assert restored.cursor.label == "room"


def test_template_from_extra_registry_restores() -> None:
    script = {
        "label": "extra_registry_world", "metadata": {"start_at": "inn.hall"},
        "scenes": {"inn": {
            "roles": {"guest": {"actor_ref": "visitor"}},
            "blocks": {"hall": {"content": "Hall"}},
        }},
    }
    extra = TemplateRegistry(label="extra_cast")
    visitor = EntityTemplate(label="visitor", payload=Actor(label="visitor"), registry=extra)
    world = World.from_script_data(script_data=script, templates=extra)
    graph = world.create_story("story", init_mode=InitMode.EAGER).graph
    actor = graph.find_one(Selector(has_kind=Actor, label="visitor"))
    assert actor.templ_hash == visitor.content_hash()

    restored = Ledger.structure(Json.deserialize(Json.serialize(
        Ledger.from_graph(graph).unstructure(),
    )))
    assert restored.graph.template_for(restored.graph.get(actor.uid)) is visitor


def test_identical_bare_name_declarations_share_one_template() -> None:
    go = {"actions": [{"text": "Go", "successor": "y"}]}
    script = {"label": "shared_declaration", "metadata": {"start_at": "a.x"}, "scenes": {
        "a": {"blocks": {"x": go, "y": {"content": "Y"}}},
        "b": {"blocks": {"z": go, "y": {"content": "Y"}}},
    }}
    _, template = _block_templates(script)
    first = template("a.x").action_templates["actions"][0]
    second = template("b.z").action_templates["actions"][0]
    assert first.uid == second.uid
    assert template("a.y").uid != template("b.y").uid

    graph = World.from_script_data(script_data=script).create_story("story").graph
    placed = {edge.successor_ref for edge in graph.find_all(Selector(has_kind=Action))}
    assert placed == {"a.y", "b.y"}
    assert {edge.successor.parent.label for edge in graph.find_all(Selector(has_kind=Action))} == {
        "a", "b",
    }


def test_inferred_next_is_content() -> None:
    script = {"label": "inferred_next", "metadata": {"start_at": "a.p"}, "scenes": {
        "a": {"blocks": {"p": {"actions": [{"text": "On"}, {"text": "On"}]}, "q": {}}},
        "b": {"blocks": {"p": {"actions": [{"text": "On"}]}, "r": {}}},
    }}
    _, template = _block_templates(script)
    same_first, same_second = template("a.p").action_templates["actions"]
    other = template("b.p").action_templates["actions"][0]
    assert same_first.payload.successor_ref == "a.q"
    assert other.payload.successor_ref == "b.r"
    assert same_first.uid == same_second.uid
    assert same_first.uid != other.uid


def test_unchanged_service_choices_do_no_template_work(tmp_path: Path, monkeypatch) -> None:
    script = {
        "label": "provenance_service", "metadata": {"start_at": "scene.block_0"},
        "scenes": {"scene": {"blocks": {
            f"block_{i}": {"content": "Room", "actions": [{"text": "Next",
                "successor": f"block_{(i + 1) % 20}"}]}
            for i in range(20)
        }}},
    }
    world = World.from_script_data(script_data=script)
    service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path))
    user = service.create_user(secret="provenance").details["user_id"]
    envelope = service.create_story(user_id=user, world_id=world.label, world=world)
    original_hash = EntityTemplate.get_hashable_content
    original_init = EntityTemplate.__init__
    original_choice = ServiceManager.resolve_choice
    calls = 0
    counts = []

    def counted_hash(self):
        nonlocal calls
        calls += 1
        return original_hash(self)

    def counted_init(self, *args, **kwargs):
        nonlocal calls
        calls += 1
        original_init(self, *args, **kwargs)

    def counted_choice(self, *args, **kwargs):
        nonlocal calls
        calls = 0
        result = original_choice(self, *args, **kwargs)
        counts.append(calls)
        return result

    monkeypatch.setattr(EntityTemplate, "get_hashable_content", counted_hash)
    monkeypatch.setattr(EntityTemplate, "__init__", counted_init)
    monkeypatch.setattr(ServiceManager, "resolve_choice", counted_choice)
    for _ in range(3):
        choice = next(fragment for fragment in envelope.fragments
                      if isinstance(fragment, ChoiceFragment) and fragment.available)
        envelope = service.resolve_choice(user_id=user, request=DirectEdgeRequest(edge_id=choice.edge_id))
    assert counts == [0, 0, 0]


def test_identical_declarations_in_two_scenes_stay_two_declarations() -> None:
    hub = {"content": "Hub", "actions": [{"text": "Go", "successor": "y"}]}
    script = {"label": "two_declarations", "metadata": {"start_at": "a.x"}, "scenes": {
        "a": {"blocks": {"x": hub, "y": {"content": "A-Y",
                                         "actions": [{"text": "Cross", "successor": "b.x"}]}}},
        "b": {"blocks": {"x": hub, "y": {"content": "B-Y"}}},
    }}
    _, template = _block_templates(script)
    a_x, b_x = template("a.x"), template("b.x")
    assert a_x.content_hash() == b_x.content_hash()  # one definition
    assert a_x.uid != b_x.uid  # two declarations
    assert (a_x.parent.label, b_x.parent.label) == ("a", "b")

    world = World.from_script_data(script_data=script)
    for mode in (InitMode.EAGER, InitMode.LAZY):
        graph = world.create_story(f"s_{mode.value}", init_mode=mode).graph
        ledger = Ledger.from_graph(graph)
        trail = []
        for text in ("Go", "Cross", "Go"):
            action = next(edge for edge in ledger.cursor.edges_out(Selector(has_kind=Action))
                          if edge.text == text)
            ledger.resolve_choice(action.uid)
            trail.append(ledger.cursor.content)
        assert trail == ["A-Y", "Hub", "B-Y"], mode
        for block in graph.find_all(Selector(has_kind=Block, label="x")):
            assert graph.template_for(block).parent.label == block.parent.label
