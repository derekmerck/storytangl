"""Chance a block settles once per visit and keeps.

A block may declare ``draws``: names for dice it rolls when planned, each with
its number of sides. PLANNING takes each draw once, from the frame's seeded
RNG, and keeps the result in the graph as a :class:`Draw`. Everything that
depends on the outcome reads that one value: a choice's availability, its
text, the journal that tells the roll. Nothing re-rolls, so planning the block
again, reading it again, rolling back and replaying, or reopening a saved story
cannot change what was rolled.

The draw lives at an address computed from the visit it belongs to,
``instance_uid(block, "name#n")``, where ``n`` counts the visits to the block
already completed. A block is planned while it is still on the frontier and
again when the cursor arrives, and both plannings address the same draw. A
later visit has its own address and rolls afresh; an earlier visit's draw stays
in the graph as the record of what was rolled.

A call does not end a visit. The cursor history counts the return into the
block as a visit of its own, so when a call completes, the visit it resumes
carries its draws to that address (:func:`resume_draws`) and nothing is rolled
again, whichever phase the return enters at.
"""
from __future__ import annotations

from uuid import UUID

from tangl.core import GraphItem, instance_uid
from tangl.vm import VmPhaseCtx
from tangl.vm.ctx import cursor_history_from

from .block import Block


class Draw(GraphItem):
    """Draw()

    One settled chance outcome, kept at the address of the visit it decides.

    The value is a fact, not a prediction: whatever reads it reads the same
    number, and the draw is never taken again.
    """

    value: int


def _completed_visits(block: Block, *, ctx: VmPhaseCtx) -> int:
    history = cursor_history_from(ctx)
    return history.count(block.uid) - int(bool(history) and history[-1] == block.uid)


def draw_uid(block: Block, name: str, *, ctx: VmPhaseCtx) -> UUID:
    """Address of ``name``'s draw for the block's current or next visit."""
    return instance_uid(block.uid, f"{name}#{_completed_visits(block, ctx=ctx)}")


def settle_draws(block: Block, *, ctx: VmPhaseCtx) -> None:
    """Take each of the block's draws this visit does not have yet."""
    for name, sides in block.draws.items():
        uid = draw_uid(block, name, ctx=ctx)
        if block.graph.get(uid) is None:
            Draw(uid=uid, label=name, value=ctx.get_random().randint(1, sides), registry=block.graph)


def resume_draws(block: Block, *, ctx: VmPhaseCtx) -> None:
    """Carry the suspended visit's draws to the visit a completing call returns to.

    Called while the call completes, from inside it: the visit that made the
    call is the last one completed, and the return will be addressed as the
    next. Planning inside the call may have planned the block as frontier and
    taken a draw at that address for a visit that never began; the resumed
    visit claims the address, so that draw is replaced.
    """
    resumed = _completed_visits(block, ctx=ctx)
    for name in block.draws:
        draw = block.graph.get(instance_uid(block.uid, f"{name}#{resumed - 1}"))
        uid = instance_uid(block.uid, f"{name}#{resumed}")
        if draw is None:
            continue
        if block.graph.get(uid) is not None:
            block.graph.remove(uid, _ctx=ctx)
        Draw(uid=uid, label=name, value=draw.value, registry=block.graph)


def settled_draws(block: Block, *, ctx: VmPhaseCtx) -> dict[str, Draw]:
    """The draws this visit has settled, by name."""
    draws = {name: block.graph.get(draw_uid(block, name, ctx=ctx)) for name in block.draws}
    return {name: draw for name, draw in draws.items() if draw is not None}


__all__ = ["Draw", "draw_uid", "resume_draws", "settle_draws", "settled_draws"]
