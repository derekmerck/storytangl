"""Prototype: generic hubs and one desk, parameterized by profile keys on each node.

A 2 x 2 space (places x topics) with three nodes instead of 2 + 2 + 2 * 2. A
``Profiled`` block names the profile keys it binds. On arrival it takes them from
the node it came from, and the arrival edge's payload overrides: a hub that knows
the place sends you on with only the topic, or the other way round. The keys live
in the node's own locals, so templates read them as its own namespace, self-loops
keep them, and nothing is left behind in any shared scope.

The binding handler stands in for a visit-scoped arrival record on the phase
context (storytangl #754); these tests are that issue's acceptance witness, and
``worlds/balance_of_power`` uses the same rule for its country and policy pages.
"""
from __future__ import annotations

from collections import ChainMap
from collections.abc import Iterator

import pytest
from pydantic import Field

from tangl.core import DispatchLayer, Priority, Selector
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.story import InitMode
from tangl.story.episode import Action, Block
from tangl.story.fabula.world import World
from tangl.vm import Ledger, on_update
from tangl.vm.dispatch import dispatch

PLACES, TOPICS = ("north", "south"), ("weather", "trade")


class Profiled(Block):
    """A block that binds profile keys from where it was entered from, and how."""

    binds: list[str] = Field(default_factory=list)


def bind_profile(*, caller: Profiled, ctx, **_kw) -> None:
    """Record the whole subject on entry; a self-loop keeps the one it has.

    The same rule as the Balance of Power world's ``bind_subject``: the entering
    edge's authored payload over the namespace of the node it left, never what a
    client sends. Reading is gather_ns at both ends.
    """
    edge = ctx.incoming_edge
    payload = edge.payload or {}
    if edge.predecessor is not caller:
        known = ChainMap(payload, ctx.get_ns(edge.predecessor))
        if missing := [key for key in caller.binds if key not in known]:
            raise ValueError(f"{caller.label} entered without its subject {missing}")
        caller.locals.update({key: known[key] for key in caller.binds})
    if "level" in payload:  # the desk's move: a setting, keyed by its own profile
        scope, key = caller.parent, f"{caller.locals['place']}/{caller.locals['topic']}"
        scope.locals["settings"] = {**scope.locals["settings"], key: payload["level"]}


@pytest.fixture(autouse=True)
def _profile_handler() -> Iterator[None]:
    behavior = on_update(wants_caller_kind=Profiled, wants_exact_kind=False,
                         dispatch_layer=DispatchLayer.AUTHOR, priority=Priority.EARLY)(bind_profile)
    try:
        yield
    finally:
        dispatch.remove(behavior._behavior.uid)


def _script() -> dict:
    blocks = {
        "room": {"content": "The room.", "actions": [
            *({"text": f"Visit {p}", "successor": "place", "payload": {"place": p}} for p in PLACES),
            *({"text": f"Browse {t}", "successor": "topic", "payload": {"topic": t}} for t in TOPICS)]},
        "place": {"kind": Profiled, "binds": ["place"], "content": "Place {place}.", "actions": [
            *({"text": f"{t} here", "successor": "desk", "payload": {"topic": t}} for t in TOPICS),
            {"text": "Back to the room", "successor": "room"}]},
        "topic": {"kind": Profiled, "binds": ["topic"], "content": "Topic {topic}.", "actions": [
            *({"text": f"{t} at {p}", "successor": "desk", "payload": {"place": p}}
              for t in ("it",) for p in PLACES),
            {"text": "Back to the room", "successor": "room"}]},
        "desk": {"kind": Profiled, "binds": ["place", "topic"],
                 "content": "Desk: {topic} at {place}, set to {settings}.", "actions": [
            *({"text": f"Set to {level}", "successor": "desk", "payload": {"level": level}}
              for level in (1, 2)),
            {"text": "Back to the place", "successor": "place"},
            {"text": "Back to the topic", "successor": "topic"}]},
    }
    return {"label": "profile_story", "metadata": {"start_at": "s.room"},
            "scenes": {"s": {"locals": {"settings": {}},
                             "blocks": blocks}}}


def _ledger() -> Ledger:
    World.clear_instances()
    graph = World.from_script_data(script_data=_script()).create_story(
        "profile_story", init_mode=InitMode.EAGER).graph
    return Ledger.from_graph(graph=graph, entry_id=graph.initial_cursor_id)


def _play(ledger: Ledger, *texts: str) -> Ledger:
    for text in texts:
        edge = next(e for e in ledger.cursor.edges_out(Selector(has_kind=Action)) if e.text == text)
        ledger.resolve_choice(edge.uid)
    return ledger


def _last_text(ledger: Ledger) -> str:
    return [f.content for f in ledger.get_journal() if hasattr(f, "content")
            and isinstance(f.content, str)][-1]


def test_one_desk_is_reached_by_place_or_by_topic_with_the_same_subject() -> None:
    by_place = _play(_ledger(), "Visit north", "trade here")
    by_topic = _play(_ledger(), "Browse trade", "it at north")
    for ledger in (by_place, by_topic):
        assert ledger.cursor.label == "desk"
        assert _last_text(ledger) == "Desk: trade at north, set to {}."


def test_a_setting_is_a_self_loop_that_keeps_its_subject() -> None:
    ledger = _play(_ledger(), "Visit south", "weather here", "Set to 2", "Set to 1")
    assert _last_text(ledger) == "Desk: weather at south, set to {'south/weather': 1}."
    _play(ledger, "Back to the place", "trade here", "Set to 2")
    assert ledger.cursor.parent.locals["settings"] == {"south/weather": 1, "south/trade": 2}
    assert set(ledger.cursor.parent.locals) == {"settings"}, "no profile leaks into the scope"


def test_the_subject_survives_a_json_restore_at_the_desk() -> None:
    ledger = _play(_ledger(), "Browse weather", "it at south")
    restored = Ledger.structure(Json.deserialize(Json.serialize(ledger.unstructure())))
    _play(restored, "Set to 2")
    assert _last_text(restored) == "Desk: weather at south, set to {'south/weather': 2}."


def test_a_later_route_rebinds_only_what_it_names() -> None:
    """Order does not matter: each route to the desk names the key its hub did not bind."""
    ledger = _play(_ledger(), "Visit north", "weather here", "Back to the topic", "it at south")
    assert _last_text(ledger) == "Desk: weather at south, set to {}."


def test_going_back_by_the_other_index_keeps_the_subject() -> None:
    """Reached by place, a desk sends you to its topic's hub, not an empty or stale one."""
    ledger = _play(_ledger(), "Browse weather", "Back to the room", "Visit north",
                   "trade here", "Back to the topic")
    assert ledger.cursor.label == "topic" and _last_text(ledger) == "Topic trade."


def test_a_self_loop_ignores_a_subject_the_client_sends() -> None:
    ledger = _play(_ledger(), "Visit north", "weather here")
    edge = next(e for e in ledger.cursor.edges_out(Selector(has_kind=Action)) if e.text == "Set to 2")
    ledger.resolve_choice(edge.uid, choice_payload={"place": "south", "topic": "trade"})
    assert _last_text(ledger) == "Desk: weather at north, set to {'north/weather': 2}."
