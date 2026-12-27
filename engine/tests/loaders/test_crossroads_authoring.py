"""Shipped Crossroads bundles through discovery, Service and JSON persistence."""
from collections import deque
from dataclasses import dataclass, fields
from pathlib import Path
import shutil
from uuid import UUID

import pytest
import yaml

from tangl.core import Selector
from tangl.journal.fragments import ChoiceFragment, ContentFragment
from tangl.persistence import PersistenceManagerFactory
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.service import ServiceManager, world_registry
from tangl.service.response import DirectEdgeRequest
from tangl.story import Action, Actor, Scene, World
from tangl.vm import Ledger
from tangl.vm.dispatch import do_provision


WORLDS = Path(__file__).resolve().parents[3] / "worlds"
TALK = "Ask Aria about the northern road"


def _choices(envelope):
    return {fragment.text: fragment for fragment in envelope.fragments
            if isinstance(fragment, ChoiceFragment)}


@pytest.mark.parametrize("variant", ["receiver", "sponsor"])
@pytest.mark.parametrize("caller", ["hearth", "table"])
def test_shipped_crossroads_service_json(variant, caller, tmp_path, monkeypatch):
    registry = world_registry.WorldRegistry(world_dirs=[WORLDS])
    assert {"crossroads_receiver", "crossroads_sponsor"} <= registry.openable.keys()
    monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [WORLDS])
    world_registry.clear_discovered_world_registries()
    service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path / "store"))
    user = UUID(service.create_user(secret=f"{variant}-{caller}").details["user_id"])
    world_id = f"crossroads_{variant}"
    envelope = service.create_story(user_id=user, world_id=world_id)
    assert not _choices(envelope)["Leave with the news"].available

    def choose(text):
        nonlocal envelope
        choice = _choices(envelope)[text]
        assert choice.available
        envelope = service.resolve_choice(user_id=user, request=DirectEdgeRequest(edge_id=choice.edge_id))

    if caller == "table":
        choose("Walk to the table")
    with service.open_session(user_id=user) as session:
        assert session.ledger.cursor.label == caller
        scene = session.ledger.graph.find_one(Selector(has_kind=Scene, label="aria.conversation"))
        aria = session.ledger.graph.find_one(Selector(has_kind=Actor, label="aria"))
        assert scene.owner is aria
        scene_id, aria_id = scene.uid, aria.uid
    choose(TALK)
    assert any("northern road is open again" in fragment.content for fragment in envelope.fragments
               if isinstance(fragment, ContentFragment))
    with service.open_session(user_id=user) as session:
        ledger = session.ledger
        assert ledger.cursor.label == caller
        assert ledger.graph.locals["rumors_heard"] == 1
        assert scene_id in ledger.cursor_history
        assert ledger.graph.get(scene_id).owner is ledger.graph.get(aria_id)
        assert len(list(ledger.graph.find_all(Selector(has_kind=Scene, label="aria.conversation")))) == 1
        restored = Ledger.structure(Json.deserialize(Json.serialize(ledger.unstructure())))
        restored_scene = restored.graph.get(scene_id)
        assert restored_scene.owner is restored.graph.get(aria_id)
        before = [edge.uid for edge in restored.cursor.edges_out(Selector(has_kind=Action))
                  if edge.successor_id == scene_id]
        do_provision(restored.cursor, ctx=restored.get_frame()._make_ctx())
        after = [edge.uid for edge in restored.cursor.edges_out(Selector(has_kind=Action))
                 if edge.successor_id == scene_id]
        assert before == after and len(after) == 1
        nav_text = "Walk to the table" if caller == "hearth" else "Return to the hearth"
        nav = next(edge for edge in restored.cursor.edges_out(Selector(has_kind=Action))
                   if edge.text == nav_text)
        restored.resolve_choice(nav.uid)
        assert restored.cursor.label == ("table" if caller == "hearth" else "hearth")
        (other_call,) = [edge for edge in restored.cursor.edges_out(Selector(has_kind=Action))
                         if edge.successor_id == scene_id]
        assert not other_call.available(ctx=restored.get_frame()._make_ctx())
    assert not _choices(envelope)[TALK].available
    assert _choices(envelope)["Leave with the news"].available
    choose("Walk to the table" if caller == "hearth" else "Return to the hearth")
    assert not _choices(envelope)[TALK].available
    choose("Step outside")
    with service.open_session(user_id=user) as session:
        ledger = session.ledger
        assert ledger.cursor.label == "yard"
        calls = [edge for edge in ledger.cursor.edges_out(Selector(has_kind=Action))
                 if edge.successor_id == scene_id]
        assert len(calls) == (1 if variant == "receiver" else 0)
        assert ledger.graph.get(scene_id).owner is ledger.graph.get(aria_id)
    if variant == "receiver":
        assert not _choices(envelope)[TALK].available
    else:
        assert TALK not in _choices(envelope)


@pytest.mark.parametrize("variant", ["receiver", "sponsor"])
def test_outside_control_before_conversation(variant, tmp_path, monkeypatch):
    monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [WORLDS])
    world_registry.clear_discovered_world_registries()
    service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path / "store"))
    user = UUID(service.create_user(secret=f"outside-{variant}").details["user_id"])
    envelope = service.create_story(user_id=user, world_id=f"crossroads_{variant}")
    edge_id = _choices(envelope)["Step outside"].edge_id
    envelope = service.resolve_choice(user_id=user, request=DirectEdgeRequest(edge_id=edge_id))
    with service.open_session(user_id=user) as session:
        graph = session.ledger.graph
        scene = graph.find_one(Selector(has_kind=Scene, label="aria.conversation"))
        assert graph.find_one(Selector(has_kind=Actor, label="aria")) is scene.owner
        calls = [edge for edge in session.ledger.cursor.edges_out(Selector(has_kind=Action))
                 if edge.successor_id == scene.uid]
        assert len(calls) == (1 if variant == "receiver" else 0)
    if variant == "receiver":
        assert not _choices(envelope)[TALK].available
    else:
        assert TALK not in _choices(envelope)


# Correspondence is by authored beat, independent of each ledger's IDs.
_CROSSROADS_BEATS = {
    ("inn", "hearth"): "hearth",
    ("inn", "table"): "table",
    ("outside", "yard"): "yard",
    ("outside", "done"): "ending",
}
_CHOICE_BOUND = 3


@dataclass(frozen=True)
class _CrossroadsObservation:
    beat: str | None
    offers: tuple[str, ...]
    rumors_heard: int
    journal: tuple[str, ...]
    open_calls: int
    continuation: str


def _observe_crossroads(
    service: ServiceManager, world_id: str, path: tuple[str, ...],
) -> _CrossroadsObservation:
    """Replay one prefix through Service and observe only its last response."""
    user = UUID(service.create_user().details["user_id"])
    envelope = service.create_story(user_id=user, world_id=world_id)
    for text in path:
        (choice,) = (
            f for f in envelope.fragments
            if isinstance(f, ChoiceFragment) and f.available and f.text == text
        )
        envelope = service.resolve_choice(
            user_id=user, request=DirectEdgeRequest(edge_id=choice.edge_id, as_of=envelope.step),
        )

    offers = tuple(sorted(
        f.text for f in envelope.fragments if isinstance(f, ChoiceFragment) and f.available
    ))
    assert len(offers) == len(set(offers)), (world_id, path, offers)
    journal = tuple(
        f.content for f in envelope.fragments
        if isinstance(f, ContentFragment) and isinstance(f.content, str)
    )
    with service.open_session(user_id=user) as session:
        ledger = session.ledger
        cursor = ledger.cursor
        parent = cursor.parent
        beat = _CROSSROADS_BEATS.get((parent.label, cursor.label)) if parent else None
        open_calls = len(ledger.call_stack_ids)
        if offers:
            continuation = "choices"
        elif beat == "ending" and open_calls == 0:
            continuation = "authored ending"
        else:
            continuation = "unknown"
        return _CrossroadsObservation(
            beat, offers, ledger.graph.locals["rumors_heard"], journal, open_calls, continuation,
        )


@pytest.mark.parametrize("changed_guard", [False, True], ids=["shipped", "guard-control"])
def test_bounded_crossroads_service_comparison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed_guard: bool,
) -> None:
    worlds = WORLDS
    if changed_guard:
        worlds = tmp_path / "worlds"
        for variant in ("receiver", "sponsor"):
            bundle = f"crossroads_{variant}"
            shutil.copytree(WORLDS / bundle, worlds / bundle)
        script_path = worlds / "crossroads_sponsor" / "script.yaml"
        script = yaml.safe_load(script_path.read_text(encoding="utf-8"))
        (leave,) = (
            action for action in script["scenes"]["inn"]["blocks"]["table"]["actions"]
            if action["text"] == "Leave with the news"
        )
        leave["conditions"] = ["graph.locals.get('rumors_heard', 0) > 1"]
        script_path.write_text(yaml.safe_dump(script, sort_keys=False), encoding="utf-8")

    monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [worlds])
    world_registry.clear_discovered_world_registries()
    service = ServiceManager(PersistenceManagerFactory.native_in_mem())
    frontier: deque[tuple[str, ...]] = deque([()])
    seen: set[tuple[str, int, str]] = set()
    compared = 0
    while frontier:
        path = frontier.popleft()
        receiver = _observe_crossroads(service, "crossroads_receiver", path)
        sponsor = _observe_crossroads(service, "crossroads_sponsor", path)
        compared += 1

        # A shared empty offer set or missing beat correspondence proves nothing.
        for observation in (receiver, sponsor):
            assert observation.beat is not None, ("unknown beat correspondence", path)
            assert observation.continuation != "unknown", ("unknown continuation", path)
            seen.add((observation.beat, observation.rumors_heard, observation.continuation))

        if receiver != sponsor:
            assert changed_guard, (path, receiver, sponsor)
            assert path == (TALK, "Walk to the table")
            assert [
                field.name for field in fields(receiver)
                if getattr(receiver, field.name) != getattr(sponsor, field.name)
            ] == ["offers"]
            assert set(receiver.offers) - set(sponsor.offers) == {"Leave with the news"}
            assert not set(sponsor.offers) - set(receiver.offers)
            return
        if len(path) < _CHOICE_BOUND:
            frontier.extend((*path, text) for text in receiver.offers)

    assert not changed_guard, "the guard control should diverge"
    assert seen == {
        (beat, rumors, "choices")
        for beat in ("hearth", "table", "yard") for rumors in (0, 1)
    } | {("ending", 1, "authored ending")}
    assert compared == 25  # includes repeated beats reached by distinct prefixes


def test_offered_local_action_through_service_json(tmp_path, monkeypatch):
    bundle = tmp_path / "worlds" / "crossroads_sponsor"
    shutil.copytree(WORLDS / "crossroads_sponsor", bundle)
    script_path = bundle / "script.yaml"
    script = yaml.safe_load(script_path.read_text())
    script["globals"]["lamp_lit"] = False
    script["scenes"]["inn"]["blocks"]["hearth"]["offered_actions"] = [{
        "text": "Light the lamp", "successor": "current",
        "conditions": ["not lamp_lit"], "journal_text": "The lamp glows.",
        "effects": ["graph.locals['lamp_lit'] = True"],
    }]
    script_path.write_text(yaml.safe_dump(script, sort_keys=False))
    monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [bundle.parent])
    world_registry.clear_discovered_world_registries()
    World.clear_instances()
    service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path / "store"))
    user = UUID(service.create_user(secret="offered-lamp").details["user_id"])
    envelope = service.create_story(user_id=user, world_id="crossroads_sponsor")
    choice = _choices(envelope)["Light the lamp"]
    assert choice.available
    envelope = service.resolve_choice(user_id=user, request=DirectEdgeRequest(edge_id=choice.edge_id))
    assert any(isinstance(f, ContentFragment) and f.content == "The lamp glows."
               for f in envelope.fragments)
    assert not _choices(envelope)["Light the lamp"].available
    assert _choices(envelope)["Light the lamp"].edge_id == choice.edge_id


def test_aria_busy_extension_keeps_offer_identity_and_once(tmp_path, monkeypatch):
    bundle = tmp_path / "worlds" / "crossroads_sponsor"
    shutil.copytree(WORLDS / "crossroads_sponsor", bundle)
    script_path = bundle / "script.yaml"
    script = yaml.safe_load(script_path.read_text())
    script["globals"]["aria_ready"] = False
    script["actors"]["aria"]["episodes"]["conversation"]["offer"]["availability"] = [
        {"expr": "aria_ready"},
    ]
    script["scenes"]["inn"]["blocks"]["hearth"]["actions"].append({
        "text": "Wait for Aria", "successor": "hearth",
        "effects": ["graph.locals['aria_ready'] = True"],
    })
    script_path.write_text(yaml.safe_dump(script, sort_keys=False))
    monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [bundle.parent])
    world_registry.clear_discovered_world_registries()
    World.clear_instances()
    service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path / "store"))
    user = UUID(service.create_user(secret="aria-busy").details["user_id"])
    envelope = service.create_story(user_id=user, world_id="crossroads_sponsor")
    initial = _choices(envelope)[TALK]
    assert not initial.available
    envelope = service.resolve_choice(
        user_id=user, request=DirectEdgeRequest(edge_id=_choices(envelope)["Wait for Aria"].edge_id),
    )
    ready = _choices(envelope)[TALK]
    assert ready.available and ready.edge_id == initial.edge_id
    envelope = service.resolve_choice(user_id=user, request=DirectEdgeRequest(edge_id=ready.edge_id))
    assert any("northern road is open again" in f.content for f in envelope.fragments
               if isinstance(f, ContentFragment))
    assert not _choices(envelope)[TALK].available
    assert _choices(envelope)[TALK].edge_id == initial.edge_id
    with service.open_session(user_id=user) as session:
        assert session.ledger.cursor.label == "hearth"
        assert session.ledger.graph.locals["aria_ready"] is True


def _call(owner):
    return {"successor": f"{owner}.conversation", "return": True, "once": True,
            "conditions": [f"'{owner}' in roles"]}


def _add_bram(script, variant):
    script["actors"]["bram"] = {"name": "Bram", "episodes": {"conversation": {
        "action_name": "Ask Bram about the bridge",
        "blocks": {"message": {"content": "Bram says the bridge is sound."}},
    }}}
    episode = script["actors"]["bram"]["episodes"]["conversation"]
    if variant == "sponsor":
        episode["offer"] = {"source_requirement": {"has_tags": ["crossroads_inn"]}, "once": True}
    script["scenes"]["inn"]["roles"]["bram"] = {"actor_ref": "bram"}
    if variant == "receiver":
        blocks = script["scenes"]["inn"]["blocks"]
        blocks["hearth"]["actions"].append(_call("bram"))
        blocks["table"]["actions"].append(_call("bram"))
        script["scenes"]["outside"]["blocks"]["yard"]["actions"].append(_call("bram"))
        if "porch" in blocks:
            blocks["porch"]["actions"].append(_call("bram"))


def _add_porch(script, variant):
    blocks = script["scenes"]["inn"]["blocks"]
    blocks["hearth"]["actions"].append({"text": "Walk to the porch", "successor": "porch"})
    blocks["porch"] = {"content": "The porch is sheltered from the rain.", "actions": [
        {"text": "Return to the hearth", "successor": "hearth"},
    ]}
    if variant == "receiver":
        aria_call = _call("bard")
        aria_call["successor"] = "aria.conversation"
        blocks["porch"]["actions"].append(aria_call)
        if "bram" in script["actors"]:
            blocks["porch"]["actions"].append(_call("bram"))


@pytest.mark.parametrize("variant", ["receiver", "sponsor"])
@pytest.mark.parametrize("order", [("bram", "porch"), ("porch", "bram")])
def test_authored_extensions_compose_in_either_order(variant, order, tmp_path, monkeypatch):
    world_id = f"crossroads_{variant}"
    bundle = tmp_path / "worlds" / world_id
    shutil.copytree(WORLDS / world_id, bundle)
    script_path = bundle / "script.yaml"
    script = yaml.safe_load(script_path.read_text())
    for addition in order:
        if addition == "bram":
            _add_bram(script, variant)
        else:
            _add_porch(script, variant)
    script_path.write_text(yaml.safe_dump(script, sort_keys=False))
    monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [bundle.parent])
    world_registry.clear_discovered_world_registries()
    World.clear_instances()
    service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path / "store"))
    user = UUID(service.create_user(secret=f"{variant}-{order}").details["user_id"])
    envelope = service.create_story(user_id=user, world_id=world_id)
    for move in ("Walk to the table", "Return to the hearth", "Walk to the porch"):
        choices = _choices(envelope)
        assert choices[TALK].available
        assert choices["Ask Bram about the bridge"].available
        envelope = service.resolve_choice(
            user_id=user, request=DirectEdgeRequest(edge_id=choices[move].edge_id),
        )
    assert _choices(envelope)[TALK].available
    assert _choices(envelope)["Ask Bram about the bridge"].available
    envelope = service.resolve_choice(
        user_id=user,
        request=DirectEdgeRequest(edge_id=_choices(envelope)["Ask Bram about the bridge"].edge_id),
    )
    assert any("bridge is sound" in fragment.content for fragment in envelope.fragments
               if isinstance(fragment, ContentFragment))
    assert _choices(envelope)[TALK].available
    assert not _choices(envelope)["Ask Bram about the bridge"].available
    with service.open_session(user_id=user) as session:
        assert session.ledger.cursor.label == "porch"
