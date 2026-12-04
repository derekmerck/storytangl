# tangl/vm/system_handlers.py
"""Default system-layer handlers for the VM phase pipeline.

This module registers the baseline behaviors that make the pipeline functional
out of the box.  They fire at ``DispatchLayer.SYSTEM`` (lowest priority layer),
so story-layer and application-layer handlers can override or extend them.

These handlers implement the VM's generic traversal mechanics.  They know about
graph topology, edge types, and the provisioning system, but nothing about
narrative semantics (scenes, characters, story structure).  Story-layer handlers
registered at ``APPLICATION`` or ``AUTHOR`` layers add domain-specific behavior
on top.

Handler Inventory
-----------------
**gather_ns** (namespace):
- ``contribute_runtime_baseline`` — inject ``cursor`` / ``graph`` symbols
- ``contribute_selected_edge_context`` — inject selected-edge endpoint symbols
- ``contribute_locals`` — inject ``caller.locals`` dict
- ``contribute_satisfied_deps`` — inject label→provider for satisfied deps

**validate_edge**:
- ``validate_successor_exists`` — successor must resolve from graph and be available

**get_prereqs** (PREREQS):
- ``descend_into_container`` — if cursor is_container, return enter() edge
- ``follow_triggered_prereqs`` — first available edge with trigger_phase=PREREQS

**apply_update** (UPDATE):
- ``apply_selected_edge_effects`` — apply chosen edge effects to destination namespace
- ``apply_runtime_effects`` — apply node runtime effects to scoped namespace
- ``mark_visited`` — set ``caller.locals['_visited'] = True``, increment visit count

**render_journal** (JOURNAL):
- (no default — story layer provides content rendering)

**finalize_step** (FINALIZE):
- ``apply_final_runtime_effects`` — apply node/runtime finalize effects

**get_postreqs** (POSTREQS):
- ``follow_triggered_postreqs`` — first available edge with trigger_phase=POSTREQS

**provision_node** (PLANNING):
- Already registered by ``tangl.vm.provision.resolver.provision_node``

Usage
-----
Import this module to register the handlers::

    import tangl.vm.system_handlers  # registers all defaults

Or import selectively::

    from tangl.vm.system_handlers import descend_into_container

See Also
--------
:mod:`tangl.vm.dispatch`
    Registration and execution surface for hooks.
:mod:`tangl.vm.traversable`
    ``TraversableNode``, ``TraversableEdge``, ``AnonymousEdge`` types.
:mod:`tangl.vm.provision`
    ``Dependency``, ``Affordance``, and the ``Resolver`` that handles PLANNING.
"""

from __future__ import annotations

import logging
from uuid import UUID
from collections.abc import Mapping
from typing import TYPE_CHECKING

from tangl.core import Node, Priority, Selector

from .dispatch import (
    on_gather_ns,
    on_validate,
    on_prereqs,
    on_update,
    on_journal,
    on_finalize,
    on_postreqs,
)
from .resolution_phase import ResolutionPhase
from .traversal import get_visit_count, is_first_visit, steps_since_last_visit
from .runtime.causality import CausalityMode
from .ctx import VmPhaseCtx, cursor_history_from
from .traversable import (
    AnonymousEdge,
    HasEffects,
    TraversableEdge,
    TraversableNode,
    has_visited,
)

if TYPE_CHECKING:
    from .runtime.frame import PhaseCtx

logger = logging.getLogger(__name__)


def _resolve_traversable_ref(
    ctx: VmPhaseCtx,
    ref: TraversableNode | UUID | str,
) -> TraversableNode | None:
    """Resolve one stable traversable reference against the active graph."""
    if isinstance(ref, TraversableNode):
        return ref
    if isinstance(ref, UUID):
        node = ctx.graph.get(ref)
    else:
        node = ctx.graph.find_one(
            Selector(has_kind=TraversableNode, has_path=ref)
        ) or ctx.graph.find_one(
            Selector(has_kind=TraversableNode, has_identifier=ref)
        )
    return node if isinstance(node, TraversableNode) else None


def _visited_query(ctx: VmPhaseCtx):
    """Build the ``visited(ref)`` an author calls from a condition."""

    def visited(ref: TraversableNode | UUID | str) -> bool:
        """True when the reader has been to ``ref``: a node, a uid, or a path.

        A path resolves as materialization resolves one - a qualified path such
        as ``"scene.block"`` first, then a plain identifier or label.
        """
        node = _resolve_traversable_ref(ctx, ref)
        return isinstance(node, TraversableNode) and has_visited(node, ctx=ctx)

    return visited


def _visit_count_query(ctx: VmPhaseCtx):
    """Build the ``visit_count(ref)`` authored history query."""
    history = cursor_history_from(ctx)

    def visit_count(ref: TraversableNode | UUID | str) -> int:
        node = _resolve_traversable_ref(ctx, ref)
        return get_visit_count(node.uid, history) if node is not None else 0

    return visit_count


def _steps_since_visit_query(ctx: VmPhaseCtx):
    """Build the ``steps_since_visit(ref)`` authored history query."""
    history = cursor_history_from(ctx)

    def steps_since_visit(ref: TraversableNode | UUID | str) -> int:
        node = _resolve_traversable_ref(ctx, ref)
        return steps_since_last_visit(node.uid, history) if node is not None else -1

    return steps_since_visit


def _history_query(ctx: VmPhaseCtx):
    """Build the ``history(**criteria)`` authored history query."""

    def history(**criteria: object) -> list[TraversableNode]:
        """Each visit the reader has made to a node matching ``criteria``, oldest first.

        A :class:`Selector` over the ledger's cursor history: one entry per visit,
        so a node visited twice appears twice, and ``history()[-1]`` is where the
        reader stands now. Ask the history rather than keep a key that restates it:
        ``history(has_tags={"out"})`` is every visit to a node tagged ``out``, and
        ``history(label="end")[-1].parent`` the container the reader last finished.
        """
        visits = (ctx.graph.get(uid) for uid in cursor_history_from(ctx))
        return list(Selector(**criteria).filter(visits))

    return history


# ---------------------------------------------------------------------------
# Namespace contributors
# ---------------------------------------------------------------------------

@on_gather_ns(
    wants_caller_kind=TraversableNode,
    wants_exact_kind=False,
    priority=Priority.FIRST,
)
def contribute_runtime_baseline(*, caller, ctx, **kw):
    """Inject context baseline symbols for runtime expressions."""
    graph = getattr(ctx, "graph", None)
    cursor = getattr(ctx, "cursor", None)
    result: dict[str, object] = {}
    if cursor is not None:
        result["cursor"] = cursor
    if graph is not None:
        result["graph"] = graph
    return result or None


def _history_predecessor(*, caller, ctx) -> object | None:
    """Resolve the prior cursor from context history when edge data is absent."""
    graph = getattr(ctx, "graph", None)
    history = cursor_history_from(ctx)
    if graph is None or not history:
        return None
    caller_uid = getattr(caller, "uid", None)
    for node_id in reversed(history[:-1]):
        if caller_uid is not None and node_id == caller_uid:
            continue
        return graph.get(node_id)
    return None


def _edge_endpoint(selected_edge: object, *, attr: str, id_attr: str, ctx) -> object | None:
    """Resolve an edge endpoint even if a dynamic edge was removed this pass."""
    endpoint = getattr(selected_edge, attr, None)
    if endpoint is not None:
        return endpoint
    graph = getattr(ctx, "graph", None)
    endpoint_id = getattr(selected_edge, id_attr, None)
    if graph is not None and endpoint_id is not None:
        return graph.get(endpoint_id)
    return None


@on_gather_ns(
    wants_caller_kind=TraversableNode,
    wants_exact_kind=False,
    priority=Priority.FIRST,
)
def contribute_selected_edge_context(*, caller, ctx, **kw):
    """Inject selected-edge endpoint shortcuts for runtime expressions."""
    _ = kw
    selected_edge = ctx.selected_edge
    if selected_edge is None:
        return None

    predecessor = _edge_endpoint(
        selected_edge,
        attr="predecessor",
        id_attr="predecessor_id",
        ctx=ctx,
    ) or _history_predecessor(
        caller=caller,
        ctx=ctx,
    )
    successor = _edge_endpoint(
        selected_edge,
        attr="successor",
        id_attr="successor_id",
        ctx=ctx,
    ) or caller
    result: dict[str, object] = {"_edge": selected_edge}
    if predecessor is not None:
        result["_p"] = predecessor
        result["_predecessor"] = predecessor
    if successor is not None:
        result["_s"] = successor
        result["_successor"] = successor
    return result


@on_gather_ns(wants_caller_kind=TraversableNode, wants_exact_kind=False)
def contribute_locals(*, caller, ctx, **kw):
    """Inject ``caller.locals`` into the namespace.

    Any entity with a ``locals`` dict contributes its contents.  This is the
    primary mechanism for story-authored state: ``node.locals['mood'] = 'angry'``
    becomes available as ``ns['mood']`` in descendant scopes.

    This handler runs for the immediate caller only. Ancestor locals are
    included via phase-1 ``ancestor.get_ns()`` in ``do_gather_ns``.
    """
    if hasattr(caller, "locals") and caller.locals:
        return dict(caller.locals)
    return None


@on_gather_ns(wants_caller_kind=TraversableNode, wants_exact_kind=False)
def contribute_satisfied_deps(*, caller, ctx, **kw):
    """Inject satisfied dependency/affordance providers as named symbols.

    Walks caller scope from far to near (ancestors -> caller) and, for each
    satisfied ``Dependency`` or ``Affordance`` edge, contributes
    ``edge.label → edge.successor`` (the provider).

    Nearer scopes overwrite farther scopes for duplicate labels.

    This makes provisioned resources available by name in the namespace.
    For example, a scene with a satisfied ``"companion"`` dependency makes
    ``ns['companion']`` resolve to the companion entity.
    """
    # Lazy import to avoid circular dependency at module load
    from .provision import Dependency, Affordance

    result = {}
    scope_nodes = list(caller.ancestors) if hasattr(caller, "ancestors") else [caller]
    for scope in reversed(scope_nodes):
        for edge in scope.edges_out(Selector(has_kind=Dependency)):
            if edge.satisfied and edge.successor is not None:
                label = edge.get_label()
                if label:
                    result[label] = edge.successor

        for edge in scope.edges_out(Selector(has_kind=Affordance)):
            if edge.satisfied and edge.successor is not None:
                label = edge.get_label()
                if label:
                    result[label] = edge.successor

    return result if result else None


@on_gather_ns(wants_caller_kind=TraversableNode, wants_exact_kind=False)
def contribute_runtime_user_context(*, caller, ctx, **kw):
    """Inject runtime user symbols from frame metadata when available."""
    _ = (caller, kw)
    get_meta = getattr(ctx, "get_meta", None)
    if not callable(get_meta):
        return None

    meta = get_meta() or {}
    if not isinstance(meta, Mapping):
        return None

    user = meta.get("user")
    user_id = meta.get("user_id")
    user_ns = None
    get_user_ns = getattr(user, "get_ns", None)
    if callable(get_user_ns):
        user_ns = get_user_ns()
        if not isinstance(user_ns, Mapping):
            user_ns = None

    result: dict[str, object] = {}
    if user is not None:
        result["user"] = user
    if user_id is not None:
        result["user_id"] = user_id
    if user_ns:
        reserved = {"user", "user_id"}
        result.update({key: value for key, value in user_ns.items() if key not in reserved})
    return result or None


@on_gather_ns(wants_caller_kind=TraversableNode, wants_exact_kind=False)
def contribute_visit_stats(*, caller, ctx, **kw):
    """Inject generic visit statistics for the assembled caller namespace.

    ``node_completed`` intentionally aliases ``node_visited`` for the generic
    VM surface. Richer completion semantics remain a story/mechanics concern.
    """
    _ = kw
    history = cursor_history_from(ctx)
    caller_visit_count = get_visit_count(caller.uid, history)
    visited = caller_visit_count > 0
    return {
        "node_visited": visited,
        "node_num_visits": caller_visit_count,
        "node_steps_since": steps_since_last_visit(caller.uid, history),
        "node_completed": visited,
        "is_first_visit": is_first_visit(caller.uid, history),
        # Ask about any other node, which is what an authored condition needs:
        # ``visited(gutter)``, ``not visited("garage.front_desk")``.
        "visited": _visited_query(ctx),
        "visit_count": _visit_count_query(ctx),
        "steps_since_visit": _steps_since_visit_query(ctx),
        "history": _history_query(ctx),
    }


# ---------------------------------------------------------------------------
# VALIDATE — is the movement legal?
# ---------------------------------------------------------------------------

@on_validate
def validate_successor_exists(*, caller, ctx, source_checked: bool = False, **kw):
    """Check that successor resolves and traversal is available.

    This is the minimum traversal guard: destination exists and edge/node
    availability passes for the destination namespace.

    ``caller`` here is the edge being validated, not the destination node.
    """
    successor = getattr(caller, "successor", None)
    if successor is None:
        return False
    if hasattr(caller, "available"):
        if isinstance(successor, TraversableNode):
            from .provision import Dependency, Resolver

            unresolved = successor.edges_out(Selector(has_kind=Dependency, satisfied=False))
            if successor.is_container or next(unresolved, None) is not None:
                target_ctx = Resolver.from_ctx(ctx)._make_node_ctx(
                    graph=successor.graph, node=successor, _ctx=ctx,
                    request_ctx_path=Resolver._request_ctx_for_node(successor),
                )
                preview = Resolver.from_ctx(target_ctx).preview_frontier_node(
                    successor,
                    allow_stubs=target_ctx.causality_mode == CausalityMode.HARD_DIRTY,
                    _ctx=target_ctx,
                )
                if not preview.viable:
                    return False
        if source_checked and isinstance(caller, TraversableEdge):
            return bool(caller.available(ctx=ctx, source_checked=True))
        return bool(caller.available(ctx=ctx))
    if hasattr(successor, "available"):
        ns = ctx.get_ns(successor) if ctx is not None and hasattr(ctx, "get_ns") else None
        return bool(successor.available(ns=ns))
    return True


# ---------------------------------------------------------------------------
# PREREQS — auto-redirect before player sees content
# ---------------------------------------------------------------------------

@on_prereqs
def descend_into_container(*, caller, ctx, **kw):
    """If the cursor is a container, redirect to its active entry member.

    This is the only special traversal logic in the whole system.  Everything
    else is generic pipeline execution.  Container descent chains naturally:
    if the entry is also a container, its own PREREQS will fire
    ``descend_into_container`` again, descending further.

    Priority: EARLY-ish — should fire before triggered edge checks, because
    container descent takes precedence over edges originating from the
    container node itself (those edges would be choices WITHIN the container,
    not entries).
    """
    if isinstance(caller, TraversableNode) and caller.is_container:
        edge = caller.enter(ctx=ctx)
        logger.debug(
            "Container descent: %s → %s",
            caller.get_label(),
            edge.successor.get_label(),
        )
        return edge
    return None


@on_prereqs
def follow_triggered_prereqs(*, caller, ctx, **kw):
    """Follow the first available auto-triggering PREREQS edge.

    Scans edges out from ``caller`` for ``TraversableEdge`` instances with
    ``trigger_phase == PREREQS``. Returns the first one whose guard
    condition passes against the current namespace.

    For v38 MVP, availability delegates to ``edge.available(ctx=ctx)``
    (which currently delegates to successor availability).

    This handler should fire AFTER ``descend_into_container`` — if the
    cursor is a container, descent takes priority.  We rely on registration
    order (container handler registered first) for this.
    """
    for edge in caller.edges_out():
        if not isinstance(edge, TraversableEdge):
            continue
        # trigger_phase controls auto-activation timing.
        # entry_phase controls where the pipeline starts after taking the edge.
        trigger = getattr(edge, "trigger_phase", None)
        if trigger == ResolutionPhase.PREREQS:
            if edge.successor is not None and edge.available(ctx=ctx) and _target_viable(edge, ctx):
                logger.debug("Prereq redirect: %s → %s", caller.get_label(), edge.successor.get_label())
                return edge

    return None


# ---------------------------------------------------------------------------
# UPDATE — mutate state for arrival
# ---------------------------------------------------------------------------

@on_update
def apply_selected_edge_effects(*, caller, ctx, **kw):
    """Apply selected-edge UPDATE effects to the arrival node namespace."""
    selected_edge = ctx.selected_edge
    if isinstance(selected_edge, HasEffects):
        selected_edge.apply_effects_to(caller, phase=ResolutionPhase.UPDATE, ctx=ctx)
    return None


@on_update
def apply_runtime_effects(*, caller, ctx, **kw):
    """Apply UPDATE-phase runtime effects attached to the current node."""
    if hasattr(caller, "apply_effects"):
        caller.apply_effects(phase=ResolutionPhase.UPDATE, ctx=ctx)
    return None


@on_update
def mark_visited(*, caller, ctx, **kw):
    """Mark the cursor node as visited and increment visit count.

    Sets ``caller.locals['_visited'] = True`` and increments
    ``caller.locals['_visit_count']``.

    These annotations are a per-node convenience for authors reading a node's
    own state.  They are not what answers "has the reader been here?" -
    ``visited(ref)`` and ``once`` read the ledger's cursor history, so they
    answer the same way for a replayed or restored ledger.

    Only fires on nodes that have a ``locals`` attribute (which includes
    any ``HierarchicalNode`` or story-layer block).
    """
    if not hasattr(caller, "locals"):
        return None

    if caller.locals is None:
        # Some models may initialize locals as None
        caller.locals = {}

    caller.locals["_visited"] = True
    caller.locals["_visit_count"] = caller.locals.get("_visit_count", 0) + 1

    return None


# ---------------------------------------------------------------------------
# JOURNAL — emit content (no default, story layer provides rendering)
# ---------------------------------------------------------------------------

# Story layer registers handlers that:
# 1. Render caller.content as a template against the namespace
# 2. Collect concept descriptions
# 3. Gather available choices for the player
#
# No system-level default — a node with no journal handler just produces
# no output, which is correct for abstract/structural nodes.


# ---------------------------------------------------------------------------
# FINALIZE — finalize-phase runtime hooks
# ---------------------------------------------------------------------------

@on_finalize
def apply_final_runtime_effects(*, caller, ctx, **kw):
    """Apply FINALIZE-phase runtime effects attached to the current node."""
    if hasattr(caller, "apply_effects"):
        caller.apply_effects(phase=ResolutionPhase.FINALIZE, ctx=ctx)
    return None


# Post-MVP: event-sourcing integration may also register a handler here that:
# 1. Collects mutations from the watched graph
# 2. Builds a Patch record
# 3. Appends it to the output stream
#
# For MVP, the frame appends fragments directly. No patch mechanism yet.


# ---------------------------------------------------------------------------
# POSTREQS — continuation redirect after content, before player chooses
# ---------------------------------------------------------------------------

def _target_viable(edge: TraversableEdge, ctx: VmPhaseCtx) -> bool:
    """Whether a triggered edge's target can be entered.

    A choice is previewed before it is offered; a triggered edge is followed
    without being offered, so it gets the same check here. A target can be
    bound and still not viable -- materialized by another route, with hard
    dependencies nothing can provision -- and following it would enter a node
    that cannot run. Only a target with something unresolved, or a container
    whose entry decides, needs the preview. It is previewed from the target's
    own context, as PLANNING provisions it: provider and template scope follow
    the cursor, so the source's context can answer differently across scopes.
    """
    from .provision import Dependency, Resolver

    successor = edge.successor
    unresolved = next(successor.edges_out(Selector(has_kind=Dependency, satisfied=False)), None)
    if unresolved is None and not successor.is_container:
        return True
    target_ctx = ctx.derive(cursor_id=successor.uid)
    return Resolver.from_ctx(target_ctx).preview_frontier_node(
        successor,
        allow_stubs=target_ctx.causality_mode == CausalityMode.HARD_DIRTY,
        _ctx=target_ctx,
    ).viable


@on_postreqs
def follow_triggered_postreqs(*, caller, ctx, **kw):
    """Follow the first available auto-triggering POSTREQS edge.

    Same logic as ``follow_triggered_prereqs`` but for POSTREQS-triggered
    edges.  These fire after JOURNAL — the player sees the content but
    doesn't get to choose yet.  The pipeline continues to the next node.

    Useful for narrative pacing: "You enter the tavern" (JOURNAL) → auto-advance
    to "You approach the bar" (POSTREQS redirect) → THEN the player gets choices.
    """
    for edge in caller.edges_out():
        if not isinstance(edge, TraversableEdge):
            continue
        trigger = getattr(edge, "trigger_phase", None)
        if trigger == ResolutionPhase.POSTREQS:
            if edge.successor is not None and edge.available(ctx=ctx) and _target_viable(edge, ctx):
                logger.debug("Postreq redirect: %s → %s", caller.get_label(), edge.successor.get_label())
                return edge

    return None


# ---------------------------------------------------------------------------
# Note: provision_node is registered in tangl.vm.provision.resolver
# ---------------------------------------------------------------------------
# The resolver's @on_provision handler fires during PLANNING and handles
# dependency resolution for the current node and frontier.  It's defined
# there rather than here because it's tightly coupled to the Resolver class.
