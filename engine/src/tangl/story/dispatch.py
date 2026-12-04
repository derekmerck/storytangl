from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from tangl.core import BehaviorRegistry, CallReceipt, DispatchLayer, Selector
from tangl.vm.ctx import VmPhaseCtx

from .episode import Action

if TYPE_CHECKING:
    from tangl.vm import TraversableNode
    from .fabula.types import InitMode
    from .story_graph import StoryGraph

story_dispatch = BehaviorRegistry(
    label="story_dispatch",
    default_dispatch_layer=DispatchLayer.APPLICATION,
)


def on_story_ready(func=None, **kwargs):
    """Register construction-only work for a newly realized scope.

    EAGER setup calls it once with the whole ``StoryGraph``; runtime
    materialization calls it with each new node before ``story_materialized``.
    """
    if func is None:
        return lambda f: story_dispatch.register(func=f, task="story_ready", **kwargs)
    return story_dispatch.register(func=func, task="story_ready", **kwargs)


def on_story_materialized(func=None, **kwargs):
    """Register domain bindings after a runtime node's story topology is wired."""
    if func is None:
        return lambda f: story_dispatch.register(func=f, task="story_materialized", **kwargs)
    return story_dispatch.register(func=func, task="story_materialized", **kwargs)


def do_story_materialized(caller: TraversableNode, *, ctx: VmPhaseCtx) -> None:
    """Make a runtime node ready, then finish its materialized-only bindings.

    Materialized is a superset of ready: a lazily realized node gets the same
    ``story_ready`` work EAGER setup gives the graph, so worlds register it once.
    """
    from .fabula.types import InitMode  # fabula imports this module

    do_story_ready(caller, ctx=ctx, namespace={}, init_mode=InitMode.LAZY)
    receipts = story_dispatch.execute_all(
        task="story_materialized",
        call_kwargs={"caller": caller},
        ctx=ctx,
        selector=Selector(caller_kind=type(caller)),
    )
    for result in CallReceipt.iter_results(*receipts):
        if result is not None:
            raise TypeError("story_materialized handlers must return None")


def do_story_ready(
    caller: StoryGraph | TraversableNode,
    *,
    ctx: VmPhaseCtx,
    namespace: Mapping[str, Any],
    init_mode: InitMode,
) -> None:
    """Finish per-graph construction without running traversal or arrival effects."""
    receipts = story_dispatch.execute_all(
        task="story_ready",
        call_kwargs={"caller": caller, "namespace": namespace, "init_mode": init_mode},
        ctx=ctx,
        selector=Selector(caller_kind=type(caller)),
    )
    for result in CallReceipt.iter_results(*receipts):
        if result is not None:
            raise TypeError("story_ready handlers must return None")


def on_journal(func=None, **kwargs):
    """Register a story-level JOURNAL handler."""
    if func is None:
        return lambda f: story_dispatch.register(func=f, task="render_journal", **kwargs)
    return story_dispatch.register(func=func, task="render_journal", **kwargs)


def on_compose_journal(func=None, **kwargs):
    """Register a story-level post-merge JOURNAL composition handler."""
    if func is None:
        return lambda f: story_dispatch.register(func=f, task="compose_journal", **kwargs)
    return story_dispatch.register(func=func, task="compose_journal", **kwargs)


def on_gather_ns(func=None, **kwargs):
    """Register a story-level namespace contributor."""
    if "has_kind" in kwargs:
        raise TypeError(
            "on_gather_ns no longer accepts 'has_kind'; use 'wants_caller_kind'",
        )
    if func is None:
        return lambda f: story_dispatch.register(func=f, task="gather_ns", **kwargs)
    return story_dispatch.register(func=func, task="gather_ns", **kwargs)


def on_find_edges(func=None, **kwargs):
    """Register a story-level edge-query handler."""
    if func is None:
        return lambda f: story_dispatch.register(func=f, task="find_edges", **kwargs)
    return story_dispatch.register(func=func, task="find_edges", **kwargs)


def on_render_text(func=None, **kwargs):
    """Register a story-level text-presentation handler."""
    if func is None:
        return lambda f: story_dispatch.register(func=f, task="render_text", **kwargs)
    return story_dispatch.register(func=func, task="render_text", **kwargs)


def do_render_text(
    caller: object,
    *,
    aspect: str,
    ctx: VmPhaseCtx,
    **kwargs: object,
) -> str | None:
    """Select the last applicable textual source for a presentation aspect."""
    receipts = list(
        story_dispatch.execute_all(
            task="render_text",
            call_kwargs={"caller": caller, "aspect": aspect, **kwargs},
            ctx=ctx,
            selector=Selector(caller_kind=type(caller)),
        )
    )
    for result in CallReceipt.iter_results(*receipts):
        if not isinstance(result, str):
            raise TypeError(
                "render_text handlers must return str or None, "
                f"got {type(result).__name__}",
            )
    result = CallReceipt.last_result(*receipts)
    return result


def do_find_edges(
    caller: object,
    *,
    ctx: object,
    query: Mapping[str, Any],
) -> list[Action]:
    """Return distinct story actions matching a typed client query."""
    receipts = list(
        story_dispatch.execute_all(
            task="find_edges",
            call_kwargs={"caller": caller, "query": query},
            ctx=ctx,
            selector=Selector(caller_kind=type(caller)),
        )
    )
    results = CallReceipt.gather_results(*receipts)
    matches: list[Action] = []
    seen: set[object] = set()
    for result in results:
        candidates = result if isinstance(result, list) else [result]
        for candidate in candidates:
            if not isinstance(candidate, Action):
                raise TypeError(
                    f"find_edges handlers must return Action values, got {type(candidate).__name__}"
                )
            if candidate.uid in seen:
                continue
            seen.add(candidate.uid)
            matches.append(candidate)
    return matches


__all__ = [
    "do_story_materialized",
    "on_story_materialized",
    "do_story_ready",
    "on_story_ready",
    "do_find_edges",
    "do_render_text",
    "on_find_edges",
    "on_compose_journal",
    "story_dispatch",
    "on_gather_ns",
    "on_journal",
    "on_render_text",
]
