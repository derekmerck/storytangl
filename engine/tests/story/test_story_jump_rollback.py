"""Rollback across a forced jump (#757).

- Update boundary: rolling back to a jump shows only the jumped page.
- Truncation: rolling back to before a jump removes its forced record and tag.
"""

from __future__ import annotations

from tangl.core import Selector
from tangl.story import Action, Block, InitMode, World
from tangl.vm.replay import ForcedJumpRecord
from tangl.vm.runtime.ledger import Ledger


def _ledger() -> Ledger:
    world = World.from_script_data(script_data={
        "label": "jump_rollback", "metadata": {"start_at": "intro.a"},
        "scenes": {"intro": {"blocks": {
            "a": {"content": "Page A.", "actions": [{"text": "To B", "successor": "b"}]},
            "b": {"content": "Page B.", "actions": [{"text": "To C", "successor": "c"}]},
            "c": {"content": "Page C.", "actions": [{"text": "To D", "successor": "d"}]},
            "d": {"content": "Page D."},
        }}},
    })
    ledger = Ledger.from_graph(world.create_story("run", init_mode=InitMode.EAGER).graph)
    ledger.enter_node(ledger.cursor)
    return ledger


def _choose(ledger: Ledger) -> None:
    ledger.resolve_choice(next(ledger.cursor.edges_out(Selector(has_kind=Action))).uid)


def _block(ledger: Ledger, label: str) -> Block:
    return ledger.graph.find_one(Selector(has_kind=Block, label=label))


def _page_text(ledger: Ledger) -> list[str]:
    return [f.content for f in ledger.get_current_update() if getattr(f, "content", None)]


def test_rollback_to_a_jump_shows_only_the_jumped_page() -> None:
    ledger = _ledger()
    _choose(ledger)  # a -> b
    ledger.jump_to_node(_block(ledger, "c").uid)
    jump_step = ledger.cursor_steps
    _choose(ledger)  # c -> d

    ledger.rollback_to_step(jump_step)

    assert _page_text(ledger) == ["Page C."]


def test_rollback_to_before_a_jump_drops_its_record_and_tag() -> None:
    ledger = _ledger()
    _choose(ledger)  # a -> b
    source_step = ledger.cursor_steps
    c_id = _block(ledger, "c").uid
    ledger.jump_to_node(c_id)

    ledger.rollback_to_step(source_step)

    assert ledger.cursor.label == "b"
    assert "forced" not in ledger.graph.get(c_id).tags
    assert not [r for r in ledger.output_stream if isinstance(r, ForcedJumpRecord)]
    assert _page_text(ledger) == ["Page B."]
