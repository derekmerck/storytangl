# tangl/vm/runtime/frame.py
"""Ephemeral traversal driver for the VM phase pipeline.

A Frame drives one ``resolve_choice`` call: a sequence of ``follow_edge`` steps
that move the cursor through the graph, running the phase pipeline at each node,
until the reader can select a continuation or traversal terminates after
unwinding any open calls.

Frames are ephemeral — they are created by the Ledger for each player action,
consume edges, produce output (fragments, patches) into the output stream, and
are then discarded.  Their output is deterministically reproducible from the
graph state and the chosen edge.

Design Principle — Atomic Pipeline, No Split
---------------------------------------------
The phase pipeline runs fully at each node the cursor visits.  There is no
split around "block for input" — FINALIZE and POSTREQS run immediately after
JOURNAL, not after the player's next choice.  The player's choice is recorded
at the start of the *next* ``resolve_choice`` call, not at the end of the
current pipeline.

The pipeline phases in causal order:

- **VALIDATE** — is the movement legal? (all_true)
- **PLANNING** — provision this node, its triggered edges' destinations, and the frontier
  in place (handlers return `None`)
- **PREREQS** — auto-redirect? container descent? (first_result → edge)
- **UPDATE** — mutate state for arrival in place (handlers return `None`)
- **JOURNAL** — emit content fragments (merge all handler contributions)
- **FINALIZE** — commit step record, emit patch (last_result → patch)
- **POSTREQS** — continuation redirect? (first_result → edge)

If PREREQS or POSTREQS returns an edge, ``follow_edge`` returns it and
``resolve_choice`` loops.  Otherwise the pipeline completes and
``resolve_choice`` yields to the caller when the current node has a selectable
continuation; otherwise it checks the return stack.

JOURNAL output is collected until POSTREQS has run once. When POSTREQS redirects,
choice fragments from that intermediate cursor are discarded before publication;
content and FINALIZE records retain their normal order. This is output commitment,
not a new phase boundary: every phase still runs exactly once in causal order.

JOURNAL Mutation Policy
-----------------------
JOURNAL handlers primarily emit records; UPDATE/FINALIZE are the usual home for
story effects. A voice may intentionally mutate state during committed realization,
such as an opt-in introduction. At debug level, the VM reports graph changes for
inspection; this diagnostic does not prohibit or undo them.

See Also
--------
:mod:`tangl.vm.traversable`
    Node and edge types consumed by the frame.
:mod:`tangl.vm.dispatch`
    ``do_*`` functions called at each pipeline phase.
:mod:`tangl.vm.runtime.ledger`
    Creates and manages frames across player actions.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from collections import ChainMap
from dataclasses import dataclass, field
from random import Random
from typing import Any, Callable, Iterable, Mapping, Optional, TypeAlias
from uuid import UUID


from tangl.core import (
    BaseFragment,
    Behavior,
    BehaviorRegistry,
    Graph,
    GraphFactory,
    Node,
    OrderedRegistry,
    Record,
    Selector,
    TemplateRegistry,
)
from tangl.utils.hashing import hashing_func
from ..ctx import VmPhaseCtx
from ..factory import TraversableGraphFactory
from ..dispatch import (
    do_complete_call,
    do_compose_journal,
    do_finalize,
    do_gather_ns,
    do_journal,
    do_postreqs,
    do_prereqs,
    do_provision,
    do_update,
    do_validate,
)
from ..resolution_phase import ResolutionPhase
from ..traversable import (
    AnonymousEdge,
    AnyTraversableEdge,
    TraversableEdge,
    TraversableNode,
)
from .causality import CausalityMode

logger = logging.getLogger(__name__)

NS: TypeAlias = Mapping[str, Any]
_UNSET = object()

__all__ = ["PhaseCtx", "Frame"]


# ---------------------------------------------------------------------------
# PhaseCtx — dispatch context for the phase pipeline
# ---------------------------------------------------------------------------

@dataclass
class PhaseCtx:
    """Dispatch context for one ``follow_edge`` call.

    Why
    ---
    Every ``do_*`` call in the pipeline requires a context that satisfies the
    ``BehaviorRegistry.chain_execute_all`` protocol: ``get_authorities()`` and
    ``get_inline_behaviors()``.  ``PhaseCtx`` provides these, plus VM-specific
    accessors for the cursor, graph, namespace, and random state.

    Lifecycle
    ---------
    One ``PhaseCtx`` per ``follow_edge`` invocation.  The cursor is fixed for
    the duration (it was just updated at the top of ``follow_edge``).  The
    ``current_phase`` field is updated as the pipeline progresses — this lets
    handlers know which phase they're executing in.

    Namespace
    ---------
    ``get_ns(node)`` delegates to ``do_gather_ns`` which assembles a scoped
    namespace in two phases: caller/ancestor entity-local ``get_ns()`` maps,
    then immediate-caller dispatch contributors. Results are cached per node
    UID, and the cache is discarded after each mutating phase: what UPDATE
    changes, JOURNAL renders and the node's own continues read, and what
    FINALIZE changes, the continues read too.

    The cache is keyed by node UID, so different nodes (cursor vs. frontier
    nodes during PLANNING, different ancestors during condition evaluation)
    each get their own cached namespace.  The cache dies with the context
    (one ``follow_edge`` call).

    API
    ---
    - ``get_authorities()`` — authority registries for dispatch expansion.
    - ``get_inline_behaviors()`` — inline behaviors (empty for now).
    - ``get_ns(node)`` — cached assembled scoped namespace for a node.
    - ``get_random()`` — deterministic RNG for this frame.
    - ``cursor`` — the current node (resolved from ``cursor_id``).

    Implements
    ----------
    :class:`tangl.vm.ctx.VmPhaseCtx`
        Protocol consumed by vm phase handlers and resolver helpers.
    """

    graph: Graph
    cursor_id: UUID | None
    step: int = 0
    current_phase: ResolutionPhase = ResolutionPhase.INIT
    correlation_id: UUID | str | None = None
    logger: Any | None = None
    meta: Mapping[str, Any] | None = field(default_factory=dict)
    causality_mode: CausalityMode = CausalityMode.CLEAN
    mark_soft_dirty_callback: Callable[[str, str | None], bool] | None = None
    escalate_to_hard_dirty_callback: Callable[[str, str | None], bool] | None = None

    random: Random = field(default_factory=Random)
    allocate_uid: Callable[[], UUID] | None = None
    inline_behaviors: list[Callable | Behavior] = field(default_factory=list)
    local_authorities: list[BehaviorRegistry] = field(default_factory=list)
    incoming_edge: Any | None = None
    incoming_payload: Any = None
    injected_journal_fragments: list[Record] = field(default_factory=list)

    _ns_cache: dict[UUID, ChainMap[str, Any]] = field(default_factory=dict)
    _ns_inflight: set[UUID] = field(default_factory=set)
    _result_pipe_stack: list[list[Any]] = field(default_factory=lambda: [[]], repr=False)

    # -- Dispatch protocol --------------------------------------------------

    def get_authorities(self) -> list[BehaviorRegistry]:
        """Live graph/runtime authorities, distinct by object identity in source order."""
        registries: list[BehaviorRegistry] = []
        get_authorities = getattr(self.graph, "get_authorities", None)
        if callable(get_authorities):
            for registry in get_authorities() or ():
                if isinstance(registry, BehaviorRegistry) and all(
                    registry is not existing for existing in registries
                ):
                    registries.append(registry)
        for registry in self.local_authorities:
            if isinstance(registry, BehaviorRegistry) and all(
                registry is not existing for existing in registries
            ):
                registries.append(registry)
        return registries

    def get_inline_behaviors(self) -> list[Callable | Behavior]:
        return self.inline_behaviors

    def get_random(self) -> Random:
        return self.random

    def get_meta(self) -> Mapping[str, Any]:
        return dict(self.meta or {})

    def derive(
        self,
        *,
        cursor_id: UUID | None | object = _UNSET,
        graph: Graph | None | object = _UNSET,
        meta_overrides: Mapping[str, Any] | None = None,
        **field_overrides: Any,
    ) -> "PhaseCtx":
        """Create a child context with shared runtime identity and fresh caches."""
        meta = dict(self.meta or {})
        if meta_overrides:
            meta.update(meta_overrides)

        kwargs: dict[str, Any] = {
            "graph": self.graph if graph is _UNSET else graph,
            "cursor_id": self.cursor_id if cursor_id is _UNSET else cursor_id,
            "step": self.step,
            "correlation_id": self.correlation_id,
            "logger": self.logger,
            "meta": meta,
            "causality_mode": self.causality_mode,
            "mark_soft_dirty_callback": self.mark_soft_dirty_callback,
            "escalate_to_hard_dirty_callback": self.escalate_to_hard_dirty_callback,
            "random": self.random,
            "allocate_uid": self.allocate_uid,
            "inline_behaviors": list(self.inline_behaviors),
            "local_authorities": list(self.local_authorities),
            "incoming_edge": self.incoming_edge,
            "incoming_payload": self.incoming_payload,
            "injected_journal_fragments": self.injected_journal_fragments,
        }
        kwargs.update(field_overrides)
        return PhaseCtx(**kwargs)

    @property
    def results(self) -> list[Any]:
        """Ordered results emitted during the current dispatch pipe."""
        return self._result_pipe_stack[-1]

    def push_result(self, value: Any) -> Any:
        """Append a handler result to the current dispatch pipe."""
        self.results.append(value)
        return value

    def mark_soft_dirty(self, reason: str, *, step_id: str | None = None) -> bool:
        callback = self.mark_soft_dirty_callback
        if not callable(callback):
            return False
        changed = callback(reason, step_id)
        if changed:
            self.causality_mode = CausalityMode.SOFT_DIRTY
        return changed

    def escalate_to_hard_dirty(self, reason: str, *, step_id: str | None = None) -> bool:
        callback = self.escalate_to_hard_dirty_callback
        if not callable(callback):
            return False
        changed = callback(reason, step_id)
        if changed:
            self.causality_mode = CausalityMode.HARD_DIRTY
        return changed

    @contextmanager
    def with_subdispatch(self):
        """Isolate nested dispatch calls from the parent phase invocation."""
        self._result_pipe_stack.append([])
        try:
            yield self
        finally:
            self._result_pipe_stack.pop()

    @property
    def selected_edge(self) -> Any | None:
        """Alias for incoming edge during this pipeline pass."""
        return self.incoming_edge

    @property
    def selected_payload(self) -> Any:
        """Alias for incoming payload during this pipeline pass."""
        return self.incoming_payload

    # -- VM-specific accessors ----------------------------------------------

    @property
    def cursor(self) -> TraversableNode | None:
        """The current node, dereferenced through the graph.

        Uses ``graph.get(cursor_id)`` rather than caching, so that watched
        registries (future event-sourcing) can intercept the lookup.
        """
        if self.cursor_id is None:
            return None
        return self.graph.get(self.cursor_id)

    def get_ns(self, node: Node = None) -> ChainMap[str, Any]:
        """Build or retrieve the cached assembled scoped namespace for a node.

        Delegates to ``do_gather_ns`` on cache miss. The assembled result is
        cached per node UID for the lifetime of this context.

        Parameters
        ----------
        node
            Node to build namespace for.  Defaults to cursor.

        Returns
        -------
        ChainMap[str, Any]
            Assembled scoped namespace with closest scope first.

        Notes
        -----
        Namespace handlers must not call ``ctx.get_ns()`` for the same node
        they're currently building — that would cause infinite recursion.
        Use handler priority ordering instead.
        """
        node = node or self.cursor
        if node is None:
            return ChainMap()

        uid = node.uid
        if uid not in self._ns_cache:
            if uid in self._ns_inflight:
                raise RuntimeError(
                    f"Recursive namespace build detected for node uid={uid}",
                )
            self._ns_inflight.add(uid)
            try:
                self._ns_cache[uid] = do_gather_ns(node, ctx=self)
            finally:
                self._ns_inflight.discard(uid)

        return self._ns_cache[uid]

    def invalidate_namespaces(self) -> None:
        """Discard namespace views after an in-place UPDATE or FINALIZE mutation."""

        self._ns_cache.clear()

    def get_location_entity_groups(self) -> list[Iterable]:
        """Entity pools ordered by runtime location distance from cursor."""
        cursor = self.cursor
        if cursor is None:
            return [self.graph.values()]

        groups: list[list[Any]] = []
        seen_ids: set[UUID] = set()

        def add_group(values: Iterable[Any]) -> None:
            bucket: list[Any] = []
            for value in values:
                uid = getattr(value, "uid", None)
                if uid is None:
                    continue
                if uid in seen_ids:
                    continue
                seen_ids.add(uid)
                bucket.append(value)
            if bucket:
                groups.append(bucket)

        # Closest scope first: cursor + immediate linked neighbors.
        near_values: list[Any] = [cursor]
        if hasattr(cursor, "successors"):
            near_values.extend(cursor.successors())
        if hasattr(cursor, "predecessors"):
            near_values.extend(cursor.predecessors())
        add_group(near_values)

        # Then each ancestor's child set (template/location neighborhood).
        if hasattr(cursor, "ancestors"):
            ancestor_iter = getattr(cursor, "ancestors")
            if callable(ancestor_iter):
                ancestor_iter = ancestor_iter()
            for ancestor in ancestor_iter or ():
                children = getattr(ancestor, "children", None)
                if callable(children):
                    add_group(children())
                elif isinstance(children, Iterable):
                    add_group(children)

        # Final fallback group: any remaining graph members.
        add_group(self.graph.values())
        return groups or [list(self.graph.values())]

    def get_template_scope_groups(self) -> list[TemplateRegistry]:
        """Template registries available for scoped provisioning."""
        factory = self.graph.factory
        if isinstance(factory, GraphFactory):
            return factory.get_template_scope_groups(caller=self.cursor, graph=self.graph)
        if isinstance(factory, TemplateRegistry):
            return [factory]
        return []

    def get_token_catalogs(self, *, requirement: Any = None) -> list[Any]:
        """Token catalogs authoritative for the current graph/factory."""
        factory = self.graph.factory
        get_catalogs = getattr(factory, "get_token_catalogs", None)
        if callable(get_catalogs):
            return list(
                get_catalogs(
                    caller=self.cursor,
                    requirement=requirement,
                    graph=self.graph,
                )
                or []
            )
        return []

    def get_media_inventories(self, *, requirement: Any = None) -> list[Any]:
        """Media inventories authoritative for the current graph/factory."""
        factory = self.graph.factory
        get_inventories = getattr(factory, "get_media_inventories", None)
        if callable(get_inventories):
            return list(
                get_inventories(
                    caller=self.cursor,
                    requirement=requirement,
                    graph=self.graph,
                )
                or []
            )
        return []


# ---------------------------------------------------------------------------
# Frame — the pipeline driver
# ---------------------------------------------------------------------------

MAX_RESOLVE_DEPTH = 50
"""Safety limit for ``resolve_choice`` to prevent runaway redirect chains."""


@dataclass
class StepTrace:
    """Replay trace emitted for one completed ``follow_edge`` hop."""

    step: int
    edge_id: UUID | None
    cursor_id: UUID
    entry_phase: ResolutionPhase
    was_choice: bool
    call_stack_ids: list[UUID] = field(default_factory=list)


@dataclass
class Frame:
    """Drives cursor traversal through the phase pipeline.

    Why
    ---
    Frame is the ephemeral execution context for one player action (one
    ``resolve_choice`` call).  It moves the cursor through the graph by
    repeatedly calling ``follow_edge``, which runs the phase pipeline at
    each destination node.  Redirects from PREREQS or POSTREQS cause the
    loop to continue; without a redirect, the frame yields at a selectable
    continuation or pops the return stack at a terminal.

    Frame does NOT know about containers, scenes, or story semantics.  It
    knows about nodes, edges, the phase pipeline, and the return stack.
    Container descent is handled by a prereq dispatch handler that detects
    ``TraversableNode.is_container`` and returns an ``enter()`` edge.

    Key Features
    ------------
    * **Pipeline execution** — ``follow_edge`` runs phases in order, respecting
      ``entry_phase`` for return edges that skip early phases.
    * **Redirect chaining** — PREREQS and POSTREQS may return edges; the frame
      follows them in a loop until the pipeline completes cleanly.
    * **Return stack** — call edges (``return_phase`` set) are pushed onto the
      stack.  When the pipeline reaches a terminal, the stack is popped and
      the return edge is followed.
    * **Recursion safety** — ``resolve_choice`` enforces ``MAX_RESOLVE_DEPTH``.

    API
    ---
    - ``follow_edge(edge)`` — move cursor, run pipeline, return redirect or None.
    - ``resolve_choice(edge)`` — loop ``follow_edge`` until terminal.
    - ``goto_node(node)`` — optional stub-provision and jump (skip validation).

    Notes
    -----
    The output stream and return stack are shared references from the Ledger.
    After ``resolve_choice`` returns, the Ledger reads back the updated cursor,
    step counters, and any output that was appended to the stream.

    Examples
    --------
    Basic pipeline — follow an edge to a leaf node:

    >>> from tangl.core import Graph
    >>> from tangl.vm.traversable import TraversableNode, AnonymousEdge
    >>> from tangl.vm.runtime.frame import Frame
    >>> g = Graph()
    >>> a = TraversableNode(label="a", registry=g)
    >>> b = TraversableNode(label="b", registry=g)
    >>> frame = Frame(graph=g, cursor=a)
    >>> edge = AnonymousEdge(predecessor=a, successor=b)
    >>> result = frame.follow_edge(edge)
    >>> frame.cursor is b
    True
    >>> frame.cursor_steps
    1
    >>> result is None
    True
    """

    graph: Graph
    """The graph being traversed (shared with Ledger)."""

    cursor: TraversableNode
    """Current cursor node.  Updated by ``follow_edge``."""

    output_stream: OrderedRegistry = field(default_factory=OrderedRegistry)
    """Receives fragments and patches from JOURNAL and FINALIZE phases."""

    return_stack: list[TraversableEdge] = field(default_factory=list)
    """Call edges awaiting return.  Shared reference from Ledger."""

    local_behaviors: BehaviorRegistry = field(
        default_factory=lambda: BehaviorRegistry(label="frame.local.dispatch")
    )
    ledger_local_behaviors: BehaviorRegistry | None = None

    cursor_steps: int = 0
    """Number of cursor movements in this frame's lifetime."""

    cursor_trace: list[UUID] = field(default_factory=list)
    """Visited cursor positions for this resolve cycle, in order."""

    last_redirect: dict[str, Any] | None = None
    """Last redirect record captured during this resolve cycle."""

    redirect_trace: list[dict[str, Any]] = field(default_factory=list)
    """Ordered redirect records captured during this resolve cycle."""

    step_base: int = 0
    """Absolute step offset at frame start (usually ledger.cursor_steps)."""

    step_observer: Callable[[StepTrace], None] | None = None
    """Optional observer called once for each completed cursor hop."""

    _last_step_trace: StepTrace | None = field(default=None, init=False, repr=False)

    correlation_id: UUID | str | None = None
    logger: Any | None = None
    meta: Mapping[str, Any] | None = field(default_factory=dict)
    causality_mode: CausalityMode = CausalityMode.CLEAN
    mark_soft_dirty_callback: Callable[[str, str | None], bool] | None = None
    escalate_to_hard_dirty_callback: Callable[[str, str | None], bool] | None = None

    _random: Random = field(default_factory=Random)
    seed_state_hash: bytes | None = None
    allocate_uid: Callable[[], UUID] | None = None
    selected_edge: AnyTraversableEdge | None = None
    selected_payload: Any = None

    def __post_init__(self) -> None:
        """Seed RNG deterministically from graph state + cursor + starting step."""
        seed_hash = hashing_func(
            self.seed_state_hash if self.seed_state_hash is not None else self.graph.value_hash(),
            self.cursor.uid,
            self.step_base,
            digest_size=8,
        )
        seed = int.from_bytes(seed_hash[:8], byteorder="big", signed=False)
        self._random.seed(seed)

    def _local_authorities(self) -> list[BehaviorRegistry]:
        registries: list[BehaviorRegistry] = []
        for registry in (self.local_behaviors, self.ledger_local_behaviors):
            if not isinstance(registry, BehaviorRegistry):
                continue
            if not registry.members:
                continue
            registries.append(registry)
        return registries

    # -- Context factory ----------------------------------------------------

    def _make_ctx(
        self,
        *,
        incoming_edge: AnyTraversableEdge | None = None,
        incoming_payload: Any = None,
    ) -> VmPhaseCtx:
        """Build a fresh PhaseCtx for the current cursor position.

        A new context is created for each ``follow_edge`` call because the
        cursor changes between calls and the context (including ns cache)
        must reflect the new position.
        """
        meta = dict(self.meta or {})
        history = meta.get("cursor_history")
        combined_history = list(history) if isinstance(history, list) else []
        if self.cursor_trace:
            combined_history.extend(self.cursor_trace)
        if combined_history:
            meta["cursor_history"] = combined_history
        # Open calls remain on the stack when a callee yields for reader input.
        meta["call_stack_ids"] = [call.uid for call in self.return_stack]
        return PhaseCtx(
            graph=self.graph,
            cursor_id=self.cursor.uid,
            step=self.step_base + self.cursor_steps,
            correlation_id=self.correlation_id,
            logger=self.logger,
            meta=meta,
            causality_mode=self.causality_mode,
            mark_soft_dirty_callback=self.mark_soft_dirty_callback,
            escalate_to_hard_dirty_callback=self.escalate_to_hard_dirty_callback,
            random=self._random,
            allocate_uid=self.allocate_uid,
            local_authorities=self._local_authorities(),
            incoming_edge=incoming_edge,
            incoming_payload=incoming_payload,
        )

    @property
    def cursor_id(self) -> UUID:
        """Legacy alias for ``cursor.uid``."""
        return self.cursor.uid

    @property
    def step(self) -> int:
        """Legacy alias for absolute step in this frame."""
        return self.step_base + self.cursor_steps

    @staticmethod
    def _resolve_incoming_payload(
        edge: AnyTraversableEdge,
        override: Any = None,
    ) -> Any:
        """Build effective incoming payload for the current traversal hop."""
        edge_payload = getattr(edge, "payload", None)
        if override is None:
            return edge_payload
        if isinstance(edge_payload, Mapping) and isinstance(override, Mapping):
            merged = dict(edge_payload)
            merged.update(override)
            return merged
        return override

    @staticmethod
    def _with_step(record: Record, *, step: int) -> Record:
        """Return a step-annotated record, preserving immutability.

        A record that cannot be stamped must fail loudly. An unstamped record is
        the ledger's "open, not yet stepped" sentinel, so quietly returning one
        does not degrade -- it republishes a consumed choice to every client as
        still available, against an edge the graph has already torn down (#436).
        """
        current = getattr(record, "step", None)
        if isinstance(current, int) and current >= 0:
            return record
        return record.evolve(step=step)

    def _record_redirect(self, *, phase: ResolutionPhase, edge: AnyTraversableEdge) -> None:
        """Capture minimal redirect observability for service/debug surfaces."""
        predecessor = getattr(edge, "predecessor", None)
        successor = getattr(edge, "successor", None)
        record = {
            "phase": phase.name.lower(),
            "edge_id": str(getattr(edge, "uid", "")) or None,
            "predecessor_id": str(getattr(predecessor, "uid", "")) or None,
            "successor_id": str(getattr(successor, "uid", "")) or None,
        }
        self.last_redirect = record
        self.redirect_trace.append(record)

    def _capture_step_trace(
        self,
        *,
        edge: AnyTraversableEdge,
        entry_phase: ResolutionPhase,
        was_choice: bool,
    ) -> None:
        if self.step_observer is None:
            self._last_step_trace = None
            return
        edge_id = getattr(edge, "uid", None)
        self._last_step_trace = StepTrace(
            step=self.step_base + self.cursor_steps,
            edge_id=edge_id,
            cursor_id=self.cursor.uid,
            entry_phase=entry_phase,
            was_choice=was_choice,
        )

    def _emit_step_trace(self) -> None:
        if self.step_observer is None or self._last_step_trace is None:
            return
        trace = self._last_step_trace
        trace.call_stack_ids = [edge.uid for edge in self.return_stack]
        self.step_observer(trace)
        self._last_step_trace = None

    @staticmethod
    def _entry_phase(edge: AnyTraversableEdge) -> ResolutionPhase:
        return getattr(edge, "entry_phase", None) or ResolutionPhase.VALIDATE

    def _validate_before_move(
        self,
        *,
        edge: AnyTraversableEdge,
        entry_phase: ResolutionPhase,
        incoming_payload: Any,
        source_checked: bool = False,
    ) -> None:
        if entry_phase > ResolutionPhase.VALIDATE:
            return
        pre_ctx = self._make_ctx(
            incoming_edge=edge,
            incoming_payload=incoming_payload,
        )
        pre_ctx.current_phase = ResolutionPhase.VALIDATE
        if not do_validate(edge, ctx=pre_ctx, source_checked=source_checked):
            raise ValueError(f"Edge validation failed: {edge!r}")

    def _advance_cursor(self, edge: AnyTraversableEdge) -> None:
        self.cursor = edge.successor
        self.cursor_steps += 1
        self.cursor_trace.append(self.cursor.uid)

    def _check_edge(
        self,
        *,
        edge: AnyTraversableEdge,
        was_choice: bool,
        selected_payload_override: Any = None,
    ) -> tuple[ResolutionPhase, Any]:
        """Refuse ``edge`` or its payload while the cursor has not moved."""
        entry_phase = self._entry_phase(edge)
        incoming_payload = self._resolve_incoming_payload(edge, selected_payload_override)
        self.selected_edge = edge
        self.selected_payload = incoming_payload

        if entry_phase <= ResolutionPhase.VALIDATE:
            if not edge.validate_payload(incoming_payload):
                raise ValueError(f"Edge payload validation failed: {edge!r}")
        source_checked = False
        if (was_choice and isinstance(edge, TraversableEdge)
                and edge.successor_id != edge.predecessor_id):
            from ..provision import Resolver

            provision_ctx = self._make_ctx(
                incoming_edge=edge, incoming_payload=incoming_payload,
            )
            target = edge.successor
            needs_readiness = target is None or (
                isinstance(target, TraversableNode)
                and Resolver.from_ctx(provision_ctx).readiness_needed(target, _ctx=provision_ctx)
            )
            if needs_readiness:
                factory = self.graph.factory
                if target is None and isinstance(factory, TraversableGraphFactory):
                    admitted = factory.is_selectable_edge(edge, ctx=provision_ctx)
                else:
                    admitted = edge.source_available(ctx=provision_ctx)
                if not admitted:
                    raise ValueError(f"Edge validation failed: {edge!r}")
                source_checked = True
                self._ready_destinations([edge], ctx=provision_ctx)
                if self.graph.get(edge.uid) is not edge:
                    raise ValueError("Edge validation failed: selected edge was detached")
        self._validate_before_move(
            edge=edge,
            entry_phase=entry_phase,
            incoming_payload=incoming_payload,
            source_checked=source_checked,
        )
        return entry_phase, incoming_payload

    def _prepare_follow_edge(
        self,
        *,
        edge: AnyTraversableEdge,
        was_choice: bool,
        selected_payload_override: Any = None,
    ) -> tuple[ResolutionPhase, VmPhaseCtx]:
        entry_phase, incoming_payload = self._check_edge(
            edge=edge,
            was_choice=was_choice,
            selected_payload_override=selected_payload_override,
        )
        self._push_call_edge_if_needed(edge)
        self._advance_cursor(edge)
        ctx = self._make_ctx(
            incoming_edge=edge,
            incoming_payload=incoming_payload,
        )
        return entry_phase, ctx

    def _run_planning_phase(self, *, ctx: VmPhaseCtx, entry_phase: ResolutionPhase) -> None:
        if entry_phase > ResolutionPhase.PLANNING:
            return
        ctx.current_phase = ResolutionPhase.PLANNING
        do_provision(self.cursor, ctx=ctx)
        self._provision_destinations(ctx=ctx)
        for successor in list(self.cursor.successors()):
            if isinstance(successor, TraversableNode):
                successor_ctx = ctx.derive(
                    cursor_id=successor.uid,
                    current_phase=ResolutionPhase.PLANNING,
                )
                do_provision(successor, ctx=successor_ctx)

    def _provision_destinations(self, *, ctx: VmPhaseCtx) -> None:
        """Establish unresolved destinations in the current planning neighborhood."""
        edges = [
            edge
            for edge in self.cursor.edges_out(Selector(has_kind=TraversableEdge))
            if edge.successor is None
        ]
        if not edges:
            return
        self._ready_destinations(edges, ctx=ctx)

    def _ready_destinations(self, edges: list[TraversableEdge], *, ctx: VmPhaseCtx) -> None:
        """Establish the requested destinations through ordinary provisioning."""
        from ..provision import Resolver  # provisioning imports the runtime

        resolver = Resolver.from_ctx(ctx)
        for edge in edges:
            resolver.provision_destination(
                edge,
                allow_stubs=ctx.causality_mode is CausalityMode.HARD_DIRTY,
                _ctx=ctx,
            )
            if isinstance(edge.successor, TraversableNode):
                resolver.provision_readiness(edge.successor, _ctx=ctx)

    def _handle_redirect(
        self,
        *,
        ctx: VmPhaseCtx,
        phase: ResolutionPhase,
        redirect: AnyTraversableEdge | None,
        edge: AnyTraversableEdge,
        entry_phase: ResolutionPhase,
        was_choice: bool,
    ) -> AnyTraversableEdge | None:
        if redirect is None:
            return None
        self.causality_mode = ctx.causality_mode
        self._record_redirect(phase=phase, edge=redirect)
        self._capture_step_trace(
            edge=edge,
            entry_phase=entry_phase,
            was_choice=was_choice,
        )
        return redirect

    def _run_redirect_phase(
        self,
        *,
        ctx: VmPhaseCtx,
        edge: AnyTraversableEdge,
        entry_phase: ResolutionPhase,
        phase: ResolutionPhase,
        dispatch_func: Callable[..., AnyTraversableEdge | None],
        was_choice: bool,
    ) -> AnyTraversableEdge | None:
        if entry_phase > phase:
            return None
        ctx.current_phase = phase
        redirect = dispatch_func(self.cursor, ctx=ctx)
        return self._handle_redirect(
            ctx=ctx,
            phase=phase,
            redirect=redirect,
            edge=edge,
            entry_phase=entry_phase,
            was_choice=was_choice,
        )

    def _run_update_phase(self, *, ctx: VmPhaseCtx, entry_phase: ResolutionPhase) -> None:
        if entry_phase > ResolutionPhase.UPDATE:
            return
        ctx.current_phase = ResolutionPhase.UPDATE
        do_update(self.cursor, ctx=ctx)
        ctx.invalidate_namespaces()

    def _collect_phase_records(self, values: Any, *, step: int) -> list[Any]:
        if not values:
            return []
        if isinstance(values, Iterable) and not isinstance(values, (Record, str, bytes)):
            records: list[Any] = []
            for value in values:
                records.extend(self._collect_phase_records(value, step=step))
            return records
        return [self._with_step(values, step=step) if isinstance(values, Record) else values]

    def _append_phase_records(self, values: Any, *, step: int) -> None:
        self.output_stream.extend(self._collect_phase_records(values, step=step))

    @staticmethod
    def _without_choice_fragments(records: list[Any]) -> list[Any]:
        """Remove controls that cannot be selected from an output batch."""
        return [
            record
            for record in records
            if not (
                isinstance(record, BaseFragment)
                and record.fragment_type == "choice"
            )
        ]

    @staticmethod
    def _require_completion_without_choices(records: list[Any]) -> list[Any]:
        """Reject controls from completion, which has no selectable frontier."""
        if any(
            isinstance(record, BaseFragment) and record.fragment_type == "choice"
            for record in records
        ):
            raise TypeError("complete_call must not return ChoiceFragment values")
        return records

    def _run_journal_phase(self, *, ctx: VmPhaseCtx, entry_phase: ResolutionPhase) -> list[Any]:
        if entry_phase > ResolutionPhase.JOURNAL:
            return []
        ctx.current_phase = ResolutionPhase.JOURNAL
        diagnose_mutation = logger.isEnabledFor(logging.DEBUG)
        if diagnose_mutation:
            journal_hash_before = self.graph.value_hash()
        records = self._collect_phase_records(do_journal(self.cursor, ctx=ctx), step=ctx.step)
        if diagnose_mutation:
            journal_hash_after = self.graph.value_hash()
            if journal_hash_after != journal_hash_before:
                logger.debug(
                    "JOURNAL mutation detected at step=%s cursor_id=%s; "
                    "inspect against the voice's realization policy",
                    ctx.step,
                    self.cursor.uid,
                )
        return records

    def _run_finalize_phase(self, *, ctx: VmPhaseCtx, entry_phase: ResolutionPhase) -> list[Any]:
        if entry_phase > ResolutionPhase.FINALIZE:
            return []
        ctx.current_phase = ResolutionPhase.FINALIZE
        records = self._collect_phase_records(do_finalize(self.cursor, ctx=ctx), step=ctx.step)
        ctx.invalidate_namespaces()
        return records

    def _run_terminal_phases(
        self,
        *,
        ctx: VmPhaseCtx,
        entry_phase: ResolutionPhase,
    ) -> tuple[list[Any], list[Any]]:
        self._run_update_phase(ctx=ctx, entry_phase=entry_phase)
        return (
            self._run_journal_phase(ctx=ctx, entry_phase=entry_phase),
            self._run_finalize_phase(ctx=ctx, entry_phase=entry_phase),
        )

    def _finish_follow_edge(
        self,
        *,
        ctx: VmPhaseCtx,
        edge: AnyTraversableEdge,
        entry_phase: ResolutionPhase,
        was_choice: bool,
    ) -> None:
        self.causality_mode = ctx.causality_mode
        self._capture_step_trace(
            edge=edge,
            entry_phase=entry_phase,
            was_choice=was_choice,
        )

    @staticmethod
    def _check_resolve_depth(
        *,
        depth: int,
        max_depth: int,
        cursor: TraversableNode,
    ) -> None:
        if depth >= max_depth:
            raise RecursionError(
                f"resolve_choice exceeded {max_depth} steps — "
                f"likely a redirect loop at {cursor!r}"
            )

    def _push_call_edge_if_needed(self, edge: AnyTraversableEdge) -> None:
        if getattr(edge, "return_phase", None) is not None:
            self.return_stack.append(edge)

    def _complete_exhausted_call(
        self,
        *,
        ctx: VmPhaseCtx,
    ) -> tuple[AnyTraversableEdge | None, list[Any]]:
        """Complete the top call before recording its terminal traversal hop."""
        if not self.return_stack or self._has_selectable_continuation(ctx=ctx):
            return None, []

        call = self.return_stack.pop()
        records = self._collect_phase_records(
            do_complete_call(call, ctx=ctx),
            step=ctx.step,
        )
        self._require_completion_without_choices(records)
        if records:
            composed = do_compose_journal(self.cursor, fragments=records, ctx=ctx)
            if composed is not None:
                records = self._collect_phase_records(composed, step=ctx.step)
                self._require_completion_without_choices(records)
        return call.get_return_edge(), records

    def _has_selectable_continuation(self, *, ctx: VmPhaseCtx) -> bool:
        """Whether the current node offers an available player choice."""
        factory = self.graph.factory
        return any(
            isinstance(edge, TraversableEdge)
            and edge.trigger_phase is None
            and (
                factory.is_selectable_edge(edge, ctx=ctx)
                if isinstance(factory, TraversableGraphFactory)
                else edge.available(ctx=ctx)
            )
            for edge in self.cursor.edges_out()
        )

    def _run_resolve_iteration(
        self,
        *,
        edge: AnyTraversableEdge,
        is_choice_edge: bool,
        choice_payload: Any = None,
    ) -> AnyTraversableEdge | None:
        redirect = self.follow_edge(
            edge,
            was_choice=is_choice_edge,
            selected_payload_override=choice_payload if is_choice_edge else None,
        )
        self._emit_step_trace()
        return redirect

    # -- Pipeline execution -------------------------------------------------

    def follow_edge(
        self,
        edge: AnyTraversableEdge,
        *,
        was_choice: bool = False,
        selected_payload_override: Any = None,
    ) -> Optional[AnyTraversableEdge]:
        """Move cursor along ``edge`` and run the phase pipeline.

        Returns an edge if PREREQS or POSTREQS produced a redirect, or
        ``None`` if the pipeline completed without redirect (the frame
        should block for input or check the return stack).

        The pipeline runs from ``edge.entry_phase`` (default VALIDATE)
        through POSTREQS.  Phases before ``entry_phase`` are skipped —
        this is how return edges resume at a later phase.

        Raises
        ------
        ValueError
            If VALIDATE fails (the edge is not traversable).
        """
        entry_phase, ctx = self._prepare_follow_edge(
            edge=edge,
            was_choice=was_choice,
            selected_payload_override=selected_payload_override,
        )
        self._run_planning_phase(ctx=ctx, entry_phase=entry_phase)

        redirect = self._run_redirect_phase(
            ctx=ctx,
            edge=edge,
            entry_phase=entry_phase,
            phase=ResolutionPhase.PREREQS,
            dispatch_func=do_prereqs,
            was_choice=was_choice,
        )
        if redirect is not None:
            return redirect

        journal_records, finalize_records = self._run_terminal_phases(
            ctx=ctx,
            entry_phase=entry_phase,
        )

        redirect = self._run_redirect_phase(
            ctx=ctx,
            edge=edge,
            entry_phase=entry_phase,
            phase=ResolutionPhase.POSTREQS,
            dispatch_func=do_postreqs,
            was_choice=was_choice,
        )
        completion_return = None
        completion_records: list[Any] = []
        if redirect is not None:
            journal_records = self._without_choice_fragments(journal_records)
        else:
            completion_return, completion_records = self._complete_exhausted_call(ctx=ctx)
        self._append_phase_records(journal_records, step=ctx.step)
        self._append_phase_records(finalize_records, step=ctx.step)
        self._append_phase_records(completion_records, step=ctx.step)
        if redirect is not None:
            return redirect

        self._finish_follow_edge(
            ctx=ctx,
            edge=edge,
            entry_phase=entry_phase,
            was_choice=was_choice,
        )
        return completion_return

    # -- Choice resolution --------------------------------------------------

    def resolve_choice(
        self,
        edge: AnyTraversableEdge,
        *,
        max_depth: int = MAX_RESOLVE_DEPTH,
        choice_payload: Any = None,
        commit: bool = True,
    ):
        """Follow edges until the pipeline blocks or the return stack empties.

        This is the main entry point called by the Ledger.  It loops:

        1. ``follow_edge(edge)`` — run pipeline, get redirect or None.
        2. If redirect has ``return_phase``, push onto return stack, continue
           following (the redirect is the forward/call edge).
        3. If redirect has no ``return_phase``, it's a continuation — follow it.
        4. If no redirect and the cursor has a selectable continuation, yield.
        5. Otherwise, if the return stack is non-empty, pop and follow return.
        6. If no redirect and stack is empty, yield to caller (block for input).

        Parameters
        ----------
        edge
            The initial edge to follow (from the player's chosen edge, or
            from an initial entry point).
        max_depth
            Safety limit to prevent runaway redirect chains.
        commit
            ``False`` stops after the checks that precede movement.

        Raises
        ------
        RecursionError
            If the redirect chain exceeds ``max_depth``.
        """
        if not commit:
            self._check_edge(
                edge=edge, was_choice=True, selected_payload_override=choice_payload)
            return

        depth = 0
        is_choice_edge = True

        while edge is not None:
            self._check_resolve_depth(depth=depth, max_depth=max_depth, cursor=self.cursor)
            edge = self._run_resolve_iteration(
                edge=edge,
                is_choice_edge=is_choice_edge,
                choice_payload=choice_payload,
            )
            depth += 1
            is_choice_edge = False

    # -- Direct jump --------------------------------------------------------

    def goto_node(self, node: TraversableNode, *, allow_stubs: bool = False):
        """Jump directly to a node, skipping validation.

        Used for initialization (placing cursor at the entry point) and for
        forced teleportation.  Provisions the target (optionally allowing stubs)
        and then follows an anonymous edge starting at PLANNING.

        Parameters
        ----------
        node
            The target node.
        allow_stubs
            If True, allow resolver STUB offers for unmet requirements.
        """
        if allow_stubs:
            ctx = self._make_ctx()
            do_provision(node, ctx=ctx, allow_stubs=True)
            self.causality_mode = ctx.causality_mode

        edge = AnonymousEdge(
            predecessor=self.cursor,
            successor=node,
            entry_phase=ResolutionPhase.PLANNING,
        )
        self.resolve_choice(edge)
