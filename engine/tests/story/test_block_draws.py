"""A block's draws are settled once per visit and every reader shares the value."""
from __future__ import annotations

import pytest

from pydantic import ValidationError

from tangl.core import Selector
from tangl.ir.story_ir.scene_script_models import BlockScript
from tangl.journal.fragments import ContentFragment
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.story import Action, Block, Draw, InitMode, World
from tangl.story.episode.draw import draw_uid
from tangl.vm import Ledger, ResolutionPhase
from tangl.vm.dispatch import do_provision


def _script(sides: int = 3) -> dict:
    """``fork`` rolls a die and offers only the matching way on; each way loops back."""
    ways = [
        {
            "text": f"Way {face}",
            "successor": f"way{face}",
            "conditions": [f"lane == {face}"],
            "unavailable_choice_disclosure": "hide",
        }
        for face in range(1, sides + 1)
    ]
    return {
        "label": "draws",
        "metadata": {"start_at": "road.start"},
        "scenes": {
            "road": {
                "blocks": [
                    {"label": "start", "content": "Start", "actions": [{"text": "Go", "successor": "gate"}]},
                    {"label": "gate", "content": "Gate", "actions": [{"text": "On", "successor": "fork"}]},
                    {
                        "label": "fork",
                        "content": "You rolled {lane}.",
                        "draws": {"lane": sides},
                        "actions": [*ways, {"text": "Ask", "successor": "aside", "return": True}],
                    },
                    {
                        "label": "aside",
                        "content": "An aside.",
                        # Never open, but planning aside still plans fork as frontier.
                        "actions": [{"text": "Back", "successor": "fork", "conditions": ["False"]}],
                    },
                    *(
                        {
                            "label": f"way{face}",
                            "content": f"Lane {face}",
                            "actions": [{"text": "Again", "successor": "start"}],
                        }
                        for face in range(1, sides + 1)
                    ),
                ]
            }
        },
    }


def _ledger() -> Ledger:
    world = World.from_script_data(script_data=_script())
    return Ledger.from_graph(world.create_story("draws", init_mode=InitMode.EAGER).graph)


def _choose(ledger: Ledger, text: str) -> None:
    action = ledger.cursor.graph.find_one(
        Selector(has_kind=Action, predecessor=ledger.cursor, text=text),
    )
    ledger.resolve_choice(action.uid)


def _offered(ledger: Ledger) -> list[str]:
    """The ways on the draw leaves open."""
    ctx = ledger.get_frame()._make_ctx()
    return [
        action.text
        for action in ledger.cursor.edges_out(Selector(has_kind=Action))
        if action.text.startswith("Way") and action.available(ctx=ctx)
    ]


def _fork(ledger: Ledger) -> Block:
    return ledger.cursor.graph.find_one(Selector(has_kind=Block, label="fork"))


def test_frontier_planning_settles_the_draw_arrival_reads():
    ledger = _ledger()
    fork = _fork(ledger)
    _choose(ledger, "Go")
    draws = list(ledger.cursor.graph.find_all(Selector(has_kind=Draw)))
    assert len(draws) == 1, "planning gate plans its frontier, so fork's draw is already taken"
    (draw,) = draws
    assert draw.uid == draw_uid(fork, "lane", ctx=ledger.get_frame()._make_ctx())

    _choose(ledger, "On")
    assert list(ledger.cursor.graph.find_all(Selector(has_kind=Draw))) == [draw]
    assert _offered(ledger) == [f"Way {draw.value}"]
    told = [f.content for f in ledger.get_current_update() if isinstance(f, ContentFragment)]
    assert told == [f"You rolled {draw.value}."]


def test_planning_again_rolls_nothing():
    ledger = _ledger()
    _choose(ledger, "Go")
    _choose(ledger, "On")
    graph = ledger.cursor.graph
    before = graph.unstructure()
    frame = ledger.get_frame()
    state = frame._random.getstate()
    do_provision(ledger.cursor, ctx=frame._make_ctx())
    assert frame._random.getstate() == state
    assert graph.unstructure() == before


def test_the_draw_survives_a_json_reopen():
    ledger = _ledger()
    _choose(ledger, "Go")
    _choose(ledger, "On")
    (value,) = (draw.value for draw in ledger.cursor.graph.find_all(Selector(has_kind=Draw)))
    restored = Ledger.structure(Json.deserialize(Json.serialize(ledger.unstructure())))
    (draw,) = restored.cursor.graph.find_all(Selector(has_kind=Draw))
    assert draw.value == value
    assert _offered(restored) == [f"Way {value}"]
    _choose(restored, f"Way {value}")
    assert restored.cursor.label == f"way{value}"


def test_rollback_and_replay_take_the_same_way():
    ledger = _ledger()
    _choose(ledger, "Go")
    _choose(ledger, "On")
    (draw,) = ledger.cursor.graph.find_all(Selector(has_kind=Draw))
    _choose(ledger, f"Way {draw.value}")
    taken = ledger.cursor.label

    ledger.rollback_to_step(0)
    assert ledger.cursor.label == "start"
    assert not list(ledger.cursor.graph.find_all(Selector(has_kind=Draw)))
    _choose(ledger, "Go")
    _choose(ledger, "On")
    _choose(ledger, f"Way {draw.value}")
    assert ledger.cursor.label == taken


def test_each_visit_has_its_own_draw():
    ledger = _ledger()
    fork = _fork(ledger)
    seen = []
    for _ in range(4):
        _choose(ledger, "Go")
        _choose(ledger, "On")
        seen.append(draw_uid(fork, "lane", ctx=ledger.get_frame()._make_ctx()))
        (way,) = _offered(ledger)
        _choose(ledger, way)
        _choose(ledger, "Again")
    draws = {draw.uid for draw in ledger.cursor.graph.find_all(Selector(has_kind=Draw))}
    assert len(set(seen)) == 4
    assert draws == set(seen), "each finished visit keeps its own draw as the record of what was rolled"


@pytest.mark.parametrize("return_phase", [ResolutionPhase.PLANNING, ResolutionPhase.UPDATE])
def test_a_call_resumes_its_visit_and_keeps_its_draw(return_phase: ResolutionPhase):
    """Returning re-enters fork, which history counts as a visit; nothing re-rolls.

    Planning aside plans fork as its frontier through a closed edge, which takes
    a speculative draw at the address the return will use. The resumed visit
    claims that address with its own draw.
    """
    ledger = _ledger()
    ask = ledger.cursor.graph.find_one(Selector(has_kind=Action, text="Ask"))
    ask.return_phase = return_phase
    _choose(ledger, "Go")
    _choose(ledger, "On")
    (way,) = _offered(ledger)
    face = int(way.removeprefix("Way "))

    _choose(ledger, "Ask")

    assert ledger.cursor.label == "fork"
    assert _offered(ledger) == [way]
    told = [f.content for f in ledger.get_journal() if isinstance(f, ContentFragment)]
    assert told[-1] == f"You rolled {face}."
    resumed = ledger.cursor.graph.get(draw_uid(_fork(ledger), "lane", ctx=ledger.get_frame()._make_ctx()))
    assert resumed.value == face
    _choose(ledger, way)
    assert ledger.cursor.label == f"way{face}"


@pytest.mark.parametrize("sides", [0, -1])
def test_a_die_needs_at_least_one_side(sides: int):
    with pytest.raises(ValidationError):
        BlockScript(label="fork", draws={"lane": sides})
    with pytest.raises(ValidationError):
        Block(label="fork", draws={"lane": sides})
