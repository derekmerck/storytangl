# tangl/vm/runtime/ledger.py
"""Persistent session state for a single traversal.

The Ledger owns long-lived state that persists across player actions:
the graph, cursor position and history, return stack, and accumulated output.

One ledger holds exactly one cursor and one output stream. Multi-lane stories
(several navigators over one shared fabula) need per-navigator cursors and
journal channels, which this shape does not currently express; the widget
vocabulary "Cursors and journal channels" contract leaves the coordination
design open.

.. storytangl-topic::
   :topics: ledger
   :facets: code
   :relation: defines
   :related: journal, frame, widget

.. storytangl-topic::
   :topics: multi_lane
   :facets: code
   :relation: mentions
"""

from __future__ import annotations

import logging
from copy import deepcopy
from typing import TYPE_CHECKING, Any, Optional, Self
from uuid import UUID

from pydantic import Field, PrivateAttr, model_validator

from tangl.core import BaseFragment, BehaviorRegistry, Entity, Graph, OrderedRegistry, Selector
from tangl.type_hints import UnstructuredData
from tangl.utils.hashing import hashing_func
from tangl.vm.traversable import TraversableEdge, TraversableNode

from .causality import CausalityMode
from .frame import Frame, PhaseCtx, StepTrace
from ..replay import (
    CausalityTransitionRecord,
    CheckpointRecord,
    ForcedJumpRecord,
    RollbackRecord,
    StepRecord,
    get_replay_engine,
)
from ..replay.contracts import ReplayDelta

if TYPE_CHECKING:
    from tangl.vm import Dependency


__all__ = ["Ledger"]

logger = logging.getLogger(__name__)


class Ledger(Entity):
    """Persistent traversal state across player actions."""

    graph: Graph
    output_stream: OrderedRegistry = Field(default_factory=OrderedRegistry)
    local_behaviors: BehaviorRegistry = Field(
        default_factory=lambda: BehaviorRegistry(label="ledger.local.dispatch"),
        exclude=True,
    )

    cursor_id: UUID
    cursor_history: list[UUID] = Field(default_factory=list)

    replay_algorithm_id: str = "diff_v1"
    committed_state_hash: bytes | None = None
    allocation_counter: int = 0
    allocation_step: int = 0
    _committed_graph: Graph | None = PrivateAttr(default=None)
    checkpoint_cadence: int = 10  # Completed player choices between periodic checkpoints.
    causality_mode: CausalityMode = CausalityMode.CLEAN
    causality_break_reason: str | None = None
    causality_break_step_id: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_legacy_stream_aliases(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if "output_stream" not in data and "records" in data:
            payload = dict(data)
            payload["output_stream"] = payload["records"]
            return payload
        return data

    @property
    def records(self) -> OrderedRegistry:
        """Legacy alias for :attr:`output_stream`."""
        return self.output_stream

    @records.setter
    def records(self, value: OrderedRegistry) -> None:
        self.output_stream = value

    @property
    def cursor(self) -> TraversableNode:
        """The current node, resolved from the graph."""
        return self.graph.get(self.cursor_id)

    @cursor.setter
    def cursor(self, value: TraversableNode) -> None:
        if value is not None:
            self.cursor_id = value.uid

    @property
    def turn(self) -> int:
        """Distinct position changes, ignoring self-loops."""
        from tangl.vm.traversal import count_turns

        return count_turns(self.cursor_history)

    @property
    def step(self) -> int:
        """Alias for ``cursor_steps``."""
        return self.cursor_steps

    @step.setter
    def step(self, value: int) -> None:
        self.cursor_steps = value

    call_stack_ids: list[UUID] = Field(default_factory=list)
    last_redirect: dict | None = None
    redirect_trace: list[dict] = Field(default_factory=list)
    current_update_start_step: int = 0

    def _call_stack(self) -> list[TraversableEdge]:
        """Resolve call stack UIDs to edge objects (introspection only)."""
        call_stack: list[TraversableEdge] = []
        for edge_id in self.call_stack_ids:
            edge = self.graph.get(edge_id)
            if edge is None:
                raise ValueError(
                    f"Call stack contains unresolved edge id: {edge_id}"
                )
            call_stack.append(edge)
        return call_stack

    def push_call(self, edge: TraversableEdge) -> None:
        """Push a call edge onto the return stack."""
        if edge.return_phase is None:
            raise ValueError("Putting a call onto the stack requires a return phase/type")
        self.call_stack_ids.append(edge.uid)

    def pop_call(self) -> TraversableEdge:
        """Pop and return the most recent call edge."""
        call_edge_id = self.call_stack_ids.pop()
        return self.graph.get(call_edge_id)

    reentrant_steps: int = -1
    cursor_steps: int = -1
    choice_steps: int = -1

    user: Optional[Entity] = Field(None, exclude=True)
    user_id: Optional[UUID] = None
    worker_dispatcher: Any = Field(default=None, exclude=True)

    @classmethod
    def from_graph(
        cls,
        graph: Graph,
        entry_id: UUID | None = None,
        *,
        uid: UUID | None = None,
    ) -> Self:
        """Construct and initialize a ledger at a graph entry node."""
        resolved_entry_id = cls._resolve_entry_id(graph, entry_id)
        payload: dict[str, Any] = {"graph": graph, "cursor_id": resolved_entry_id}
        if uid is not None:
            payload["uid"] = uid
        ledger = cls(**payload)
        ledger._seed_counters(entry_id=resolved_entry_id)
        ledger.initialize_entry()
        return ledger

    @staticmethod
    def _resolve_entry_id(graph: Graph, entry_id: UUID | None = None) -> UUID:
        """Return explicit entry id or the graph's default traversal entry."""
        if entry_id is not None:
            return entry_id

        graph_entry_id = getattr(graph, "initial_cursor_id", None)
        if isinstance(graph_entry_id, UUID):
            return graph_entry_id
        if graph_entry_id is None:
            raise ValueError(
                "Entry id not provided and graph does not define initial_cursor_id",
            )
        raise ValueError("Graph initial_cursor_id must be a UUID when present")

    def _seed_counters(self, entry_id: UUID | None = None) -> None:
        """Initialize cursor and counters without dispatch/pipeline execution."""
        entry_id = entry_id or self.cursor_id
        entry_node = self.graph.get(entry_id)
        if entry_node is None:
            raise ValueError(f"Entry node not found: {entry_id}")

        self.cursor_id = entry_node.uid
        self.cursor_history = [entry_node.uid]
        self.reentrant_steps = 0
        self.cursor_steps = 0
        self.choice_steps = 0
        self.allocation_counter = 0
        self.allocation_step = 0
        self.committed_state_hash = None
        self._committed_graph = None
        self.call_stack_ids = []
        self.last_redirect = None
        self.redirect_trace = []
        self.current_update_start_step = 0
        self.causality_mode = CausalityMode.CLEAN
        self.causality_break_reason = None
        self.causality_break_step_id = None

    def initialize_entry(self) -> None:
        """Finalize entry initialization and persist initial checkpoint."""
        frame = self.get_frame()
        self.call_stack_ids = [e.uid for e in frame.return_stack]

    def initialize_ledger(self, entry_id: UUID | None = None) -> None:
        """Backward-compatible initializer for entry setup."""
        resolved_entry_id = self._resolve_entry_id(self.graph, entry_id)
        self._seed_counters(entry_id=resolved_entry_id)
        self.initialize_entry()

    def model_post_init(self, __context) -> None:
        """Initialize fresh ledgers; preserve structured ledgers as provided."""
        if self.cursor_steps < 0:
            self._seed_counters()
        elif not self.cursor_history and self.cursor_id is not None:
            self.cursor_history.append(self.cursor_id)

    def get_frame(self) -> Frame:
        """Create an ephemeral frame for the next pipeline execution."""
        if self.committed_state_hash is None:
            self.save_snapshot(force=True)
        return Frame(
            self.graph,
            self.cursor,
            self.output_stream,
            self._call_stack(),
            ledger_local_behaviors=self.local_behaviors,
            step_base=self.cursor_steps,
            meta=self.frame_meta(),
            causality_mode=self.causality_mode,
            mark_soft_dirty_callback=self.mark_soft_dirty,
            escalate_to_hard_dirty_callback=self.escalate_to_hard_dirty,
            seed_state_hash=self.committed_state_hash,
            allocate_uid=self._next_allocation_uid,
        )

    def _next_allocation_uid(self) -> UUID:
        """Allocate deterministically within the last settled boundary."""
        if self.committed_state_hash is None:
            self.save_snapshot(force=True)
        value = hashing_func(
            self.committed_state_hash, self.allocation_step, self.allocation_counter,
            digest_size=16,
        )
        self.allocation_counter += 1
        return UUID(bytes=value, version=4)

    def frame_meta(self) -> dict[str, Any]:
        """What every phase context built from this ledger carries on ``meta``.

        The cursor history in particular: it is how anything asks whether the
        reader has been somewhere, so a context built without it silently
        answers "never".
        """
        meta: dict[str, Any] = {"causality_mode": self.causality_mode.value}
        meta["cursor_history"] = list(self.cursor_history)
        # Open calls: a context read between steps still knows who invoked the cursor.
        meta["call_stack_ids"] = list(self.call_stack_ids)
        if self.user is not None:
            meta["user"] = self.user
        if self.user_id is not None:
            meta["user_id"] = self.user_id
        if self.worker_dispatcher is not None:
            meta["worker_dispatcher"] = self.worker_dispatcher
        return meta

    def _local_authorities(self) -> list[BehaviorRegistry]:
        if not isinstance(self.local_behaviors, BehaviorRegistry):
            return []
        if not self.local_behaviors.members:
            return []
        return [self.local_behaviors]

    def _record_causality_transition(
        self,
        *,
        from_mode: CausalityMode,
        to_mode: CausalityMode,
        reason: str,
        step_id: str | None = None,
    ) -> None:
        step = max(self.cursor_steps, 0)
        self.output_stream.append(
            CausalityTransitionRecord(
                step=step,
                from_mode=from_mode.value,
                to_mode=to_mode.value,
                reason=reason,
                step_id=step_id,
                cursor_id=self.cursor_id,
            )
        )
        logger.warning(
            "Causality transition %s -> %s at step=%s cursor_id=%s reason=%s step_id=%s",
            from_mode.value,
            to_mode.value,
            step,
            self.cursor_id,
            reason,
            step_id,
        )

    def mark_soft_dirty(self, reason: str, step_id: str | None = None) -> bool:
        """Transition from CLEAN to SOFT_DIRTY and audit the change once."""
        if self.causality_mode is not CausalityMode.CLEAN:
            return False
        previous = self.causality_mode
        self.causality_mode = CausalityMode.SOFT_DIRTY
        self._record_causality_transition(
            from_mode=previous,
            to_mode=self.causality_mode,
            reason=reason,
            step_id=step_id,
        )
        return True

    def escalate_to_hard_dirty(self, reason: str, step_id: str | None = None) -> bool:
        """Escalate to HARD_DIRTY once; never downgrade within this session."""
        if self.causality_mode is CausalityMode.HARD_DIRTY:
            return False
        previous = self.causality_mode
        self.causality_mode = CausalityMode.HARD_DIRTY
        self.causality_break_reason = reason
        self.causality_break_step_id = step_id
        self._record_causality_transition(
            from_mode=previous,
            to_mode=self.causality_mode,
            reason=reason,
            step_id=step_id,
        )
        return True

    def _record_step(self, trace: StepTrace) -> None:
        """Build and append replay records for one traced frame hop."""
        marker = self._section_marker_for_trace(trace)
        if marker is not None:
            self.output_stream.append(marker)

        self.output_stream.append(
            StepRecord(
                step=trace.step,
                edge_id=trace.edge_id,
                cursor_id=trace.cursor_id,
                entry_phase=trace.entry_phase.name if trace.entry_phase is not None else None,
                was_choice=trace.was_choice,
                call_stack_ids=list(trace.call_stack_ids),
                algorithm_id=self.replay_algorithm_id,
            )
        )

    def _section_marker_for_trace(self, trace: StepTrace) -> BaseFragment | None:
        """Return an auto section marker for committed container-entry hops."""
        cursor = self.graph.get(trace.cursor_id)
        if not isinstance(cursor, TraversableNode) or not cursor.is_container:
            return None
        section_type = cursor.locals.get("section_type")
        if not section_type:
            return None
        marker_name = cursor.locals.get("section_name") or cursor.label or str(cursor.uid)
        path = cursor.locals.get("section_path") or marker_name
        return BaseFragment(
            fragment_type="marker",
            content=marker_name,
            marker_type=str(section_type),
            marker_name=str(marker_name),
            path=str(path),
            source_id=cursor.uid,
            step=trace.step,
        )

    def _make_phase_ctx(self) -> PhaseCtx:
        return PhaseCtx(
            graph=self.graph,
            cursor_id=self.cursor_id,
            step=max(self.cursor_steps, 0),
            meta=self.frame_meta(),
            causality_mode=self.causality_mode,
            mark_soft_dirty_callback=self.mark_soft_dirty,
            escalate_to_hard_dirty_callback=self.escalate_to_hard_dirty,
            local_authorities=self._local_authorities(),
            allocate_uid=self._next_allocation_uid,
        )

    def _require_choice_edge(self, edge_id: UUID) -> TraversableEdge:
        edge = self.graph.get(edge_id)
        if edge is None:
            raise ValueError(f"Choice edge not found: {edge_id}")
        if edge.predecessor_id != self.cursor_id:
            raise ValueError(
                f"Edge {edge_id} does not leave the current cursor {self.cursor_id}; "
                "a choice must be offered here. Use jump to move the cursor elsewhere."
            )
        if edge.trigger_phase is not None:
            raise ValueError(
                f"Edge {edge_id} is an automatic continuation "
                f"(trigger_phase={edge.trigger_phase.name}), not a choice. "
                "Use jump to move the cursor elsewhere."
            )
        return edge

    def _run_frame_choice(
        self,
        *,
        frame: Frame,
        edge: TraversableEdge,
        choice_payload: Any = None,
    ) -> None:
        if hasattr(frame, "step_observer"):
            frame.step_observer = self._record_step
        frame.resolve_choice(edge, choice_payload=choice_payload)

    @staticmethod
    def _validate_frame_return_stack(frame: Frame) -> None:
        for call_edge in frame.return_stack:
            if call_edge is None:
                raise ValueError("Frame return stack contains a null edge")

    def _sync_reentrant_steps(self, *, frame: Frame) -> None:
        prev_id = self.cursor_history[-1] if self.cursor_history else None
        for node_id in frame.cursor_trace:
            if prev_id is not None and node_id == prev_id:
                self.reentrant_steps += 1
            prev_id = node_id

    def _sync_from_frame(self, *, frame: Frame, was_choice: bool) -> None:
        if was_choice:
            self.choice_steps += 1
        self.cursor_steps += frame.cursor_steps
        self.allocation_step = self.cursor_steps
        self._sync_reentrant_steps(frame=frame)
        self.cursor_id = frame.cursor.uid
        self.cursor_history.extend(frame.cursor_trace)
        self.call_stack_ids = [edge.uid for edge in frame.return_stack]
        self.last_redirect = frame.last_redirect
        self.redirect_trace = list(frame.redirect_trace)

    def _commit_frame_graph(self) -> None:
        engine = get_replay_engine(self.replay_algorithm_id)
        before = self._get_committed_graph()
        before_hash = self.committed_state_hash or before.value_hash()
        after_hash = self.graph.value_hash()
        delta = None
        if before_hash != after_hash:
            delta = engine.build_delta(before_graph=before, after_graph=self.graph,
                                       before_hash=before_hash, after_hash=after_hash)
        steps = self._step_records()
        if steps:
            last = steps[-1]
            if delta is not None:
                self.output_stream.append(delta)
            self.output_stream.add(last.model_copy(update={
                "settled": True, "state_hash": after_hash,
                "delta_id": delta.uid if delta is not None else None,
            }))
        self.committed_state_hash = after_hash
        self.allocation_counter = 0
        if delta is not None:
            self._committed_graph = Graph.structure(self.graph.unstructure())

    def _commit_frame(self, *, frame: Frame, was_choice: bool) -> None:
        self._validate_frame_return_stack(frame)
        self._commit_frame_graph()
        self._sync_from_frame(frame=frame, was_choice=was_choice)
        self.save_snapshot(cadence=self.checkpoint_cadence)

    def resolve_choice(
        self, edge_id: UUID, *, choice_payload: Any = None, commit: bool = True,
    ) -> None:
        """Do: resolve a choice offered at the cursor and sync frame results.

        Only an edge that leaves the current cursor and is not an automatic
        continuation is accepted; anything else is refused before the frame runs.
        Moving the cursor elsewhere is a jump (:meth:`jump_to_node`).

        ``commit=False`` runs the same checks and raises the same refusals, then
        stops before the cursor moves. Those checks may have to provision an
        unready destination, so they run on a copy and leave this ledger alone.
        """
        if not commit:
            draft = type(self).structure(deepcopy(self.unstructure()))
            draft.user, draft.worker_dispatcher = self.user, self.worker_dispatcher
            draft.local_behaviors = self.local_behaviors
            draft.get_frame().resolve_choice(
                draft._require_choice_edge(edge_id), choice_payload=choice_payload, commit=False)
            return
        update_start_step = max(self.cursor_steps + 1, 0)
        edge = self._require_choice_edge(edge_id)

        frame = self.get_frame()
        self._run_frame_choice(frame=frame, edge=edge, choice_payload=choice_payload)
        self._commit_frame(frame=frame, was_choice=True)
        self.current_update_start_step = update_start_step

    def enter_node(self, node: TraversableNode) -> None:
        """Enter ``node`` through ``Frame.goto_node`` and commit it as a non-choice step.

        The target is provisioned just in time. This is how a fresh story enters its
        initial cursor; :meth:`jump_to_node` adds the forced mark for any other move.
        """
        frame = self.get_frame()

        def record_entry_step(trace: StepTrace) -> None:
            trace.was_choice = False
            self._record_step(trace)

        frame.step_observer = record_entry_step
        frame.goto_node(node)
        self._commit_frame(frame=frame, was_choice=False)

    def jump_to_node(self, node_id: UUID) -> None:
        """Jump: move the cursor to any node, outside the choices the story offered.

        Causality may be violated, so the target is tagged ``forced``, a
        :class:`ForcedJumpRecord` names it, and the session becomes at least
        ``SOFT_DIRTY``: the record is no longer reproducible from choices alone.
        Availability and provisioning rules are unchanged (no automatic STUBs).
        """
        node = self.graph.get(node_id)
        if not isinstance(node, TraversableNode):
            raise ValueError(f"Jump target is not a traversable node: {node_id}")
        update_start_step = max(self.cursor_steps + 1, 0)
        if self.committed_state_hash is None:
            self.save_snapshot(force=True)
        previous_tags = node.tags
        # Assigned (so unstructure() keeps it) before the frame, so it lands in the delta.
        node.tags = previous_tags | {"forced"}
        try:
            self.enter_node(node)
        except Exception:
            node.tags = previous_tags
            raise
        # Stamped at the jump's first step: the update boundary, and what rollback truncates.
        self.output_stream.append(ForcedJumpRecord(step=update_start_step, cursor_id=node.uid))
        self.mark_soft_dirty("jump")
        self.current_update_start_step = update_start_step

    @staticmethod
    def _coerce_fragment_record(record: Any) -> BaseFragment | None:
        """Normalize mixed fragment record shapes into the canonical fragment base."""
        if isinstance(record, BaseFragment):
            return record
        fragment_type = getattr(record, "fragment_type", None)
        if fragment_type is None:
            return None
        raw_step = getattr(record, "step", -1)
        step = -1 if raw_step is None else int(raw_step)
        payload: dict[str, Any] = {
            "fragment_type": str(fragment_type),
            "step": step,
        }
        for key in (
            "content",
            "text",
            "source_id",
            "edge_id",
            "available",
            "unavailable_reason",
            "marker_type",
            "marker_name",
            "path",
        ):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return BaseFragment(**payload)

    @staticmethod
    def _fragment_step(fragment: BaseFragment) -> int:
        raw_step = getattr(fragment, "step", -1)
        return -1 if raw_step is None else int(raw_step)

    @staticmethod
    def _is_marker(fragment: BaseFragment, marker_type: str | None = None) -> bool:
        if str(fragment.fragment_type) != "marker":
            return False
        if marker_type is None:
            return True
        return getattr(fragment, "marker_type", None) == marker_type

    def get_slice(
        self,
        *,
        since_step: int = 0,
        until_step: int | None = None,
        selector: Selector | None = None,
        limit: int = 0,
    ) -> list[BaseFragment]:
        """Return output fragments in the half-open step span ``[since, until)``."""
        fragments: list[BaseFragment] = []

        for record in self.output_stream.values():
            fragment = self._coerce_fragment_record(record)
            if fragment is None:
                continue
            step = self._fragment_step(fragment)
            if step < 0:
                if until_step is not None and until_step > 0:
                    continue
            else:
                if step < since_step:
                    continue
                if until_step is not None and step >= until_step:
                    continue
            if selector is not None and not selector.matches(fragment):
                continue
            fragments.append(fragment)

        if limit > 0 and len(fragments) > limit:
            fragments = fragments[-limit:]

        return fragments

    def get_journal(
        self,
        *,
        since_step: int = 0,
        until_step: int | None = None,
        selector: Selector | None = None,
        limit: int = 0,
    ) -> list[BaseFragment]:
        """Return journal fragments; compatibility wrapper for :meth:`get_slice`."""
        return self.get_slice(
            since_step=since_step,
            until_step=until_step,
            selector=selector,
            limit=limit,
        )

    def get_current_update(
        self,
        *,
        selector: Selector | None = None,
        limit: int = 0,
    ) -> list[BaseFragment]:
        """Return fragments produced by the most recent successful choice resolution."""
        fragments = self.get_slice(
            since_step=self.current_update_start_step,
            until_step=max(self.cursor_steps + 1, 0),
            selector=selector,
        )
        fragment_ids = {fragment.uid for fragment in fragments}
        live_fragments = [
            fragment
            for fragment in self.get_slice(
                since_step=self.current_update_start_step,
                selector=selector,
            )
            if self._fragment_step(fragment) < 0 and fragment.uid not in fragment_ids
        ]
        fragments.extend(live_fragments)

        if limit > 0 and len(fragments) > limit:
            fragments = fragments[-limit:]

        return fragments

    def markers(
        self,
        *,
        marker_type: str | None = None,
        marker_name: str | None = None,
    ) -> list[BaseFragment]:
        """Return stream marker fragments in chronological order."""
        result = [
            fragment
            for fragment in self.get_slice()
            if self._is_marker(fragment, marker_type=marker_type)
        ]
        if marker_name is not None:
            result = [
                fragment
                for fragment in result
                if getattr(fragment, "marker_name", None) == marker_name
            ]
        return result

    def set_bookmark(
        self,
        name: str,
        *,
        step: int | None = None,
        overwrite: bool = False,
    ) -> BaseFragment:
        """Append a named bookmark marker at ``step`` or the current ledger step."""
        if not overwrite and self.find_marker(name, marker_type="bookmark") is not None:
            raise KeyError(f"Bookmark already exists: {name}")
        marker = BaseFragment(
            fragment_type="marker",
            content=name,
            marker_type="bookmark",
            marker_name=name,
            step=max(self.cursor_steps, 0) if step is None else step,
        )
        self.output_stream.append(marker)
        return marker

    def find_marker(
        self,
        name_or_index: str | int = "latest",
        *,
        marker_type: str = "bookmark",
    ) -> BaseFragment | None:
        """Find a marker by name, index, or ``latest`` within one marker type."""
        markers = self.markers(marker_type=marker_type)
        if not markers:
            return None
        if isinstance(name_or_index, int):
            try:
                return markers[name_or_index]
            except IndexError:
                return None
        if name_or_index == "latest":
            return markers[-1]
        return next(
            (
                marker
                for marker in reversed(markers)
                if getattr(marker, "marker_name", None) == name_or_index
            ),
            None,
        )

    def get_marked_slice(
        self,
        name_or_index: str | int = "latest",
        *,
        marker_type: str = "bookmark",
        stop_marker_types: list[str] | None = None,
        selector: Selector | None = None,
        limit: int = 0,
    ) -> list[BaseFragment]:
        """Return a slice from one marker to the next logical marker/current step."""
        marker = self.find_marker(name_or_index, marker_type=marker_type)
        if marker is None:
            raise KeyError(f"Marker {name_or_index!r}@{marker_type} not found")
        marker_type_set = set(stop_marker_types or [marker_type])
        stream = [
            (index, fragment)
            for index, record in enumerate(self.output_stream.values())
            if (fragment := self._coerce_fragment_record(record)) is not None
        ]
        start_index = next(index for index, fragment in stream if fragment.uid == marker.uid)
        stop_index = next(
            (
                index
                for index, fragment in stream
                if index > start_index
                and self._is_marker(fragment)
                and getattr(fragment, "marker_type", None) in marker_type_set
            ),
            len(self.output_stream),
        )
        until_step = max(self.cursor_steps + 1, 0)
        fragments: list[BaseFragment] = []
        for index, fragment in stream:
            if index < start_index or index >= stop_index:
                continue
            step = self._fragment_step(fragment)
            if step < 0 or step >= until_step:
                continue
            if selector is not None and not selector.matches(fragment):
                continue
            fragments.append(fragment)

        if limit > 0 and len(fragments) > limit:
            fragments = fragments[-limit:]

        return fragments

    def unstructure(self) -> UnstructuredData:
        """Serialize ledger state to plain data for persistence."""
        return {
            "uid": self.uid,
            "label": self.label,
            "cursor_id": self.cursor_id,
            "cursor_history": list(self.cursor_history),
            "cursor_steps": self.cursor_steps,
            "choice_steps": self.choice_steps,
            "reentrant_steps": self.reentrant_steps,
            "current_update_start_step": self.current_update_start_step,
            "call_stack_ids": list(self.call_stack_ids),
            "last_redirect": self.last_redirect,
            "redirect_trace": self.redirect_trace,
            "causality_mode": self.causality_mode.value,
            "causality_break_reason": self.causality_break_reason,
            "causality_break_step_id": self.causality_break_step_id,
            "user_id": str(self.user_id) if self.user_id is not None else None,
            "replay_algorithm_id": self.replay_algorithm_id,
            "checkpoint_cadence": self.checkpoint_cadence,
            "committed_state_hash": self.committed_state_hash,
            "allocation_counter": self.allocation_counter,
            "allocation_step": self.allocation_step,
            "graph": self.graph.unstructure(),
            "output_stream": self.output_stream.unstructure(),
        }

    @classmethod
    def structure(cls, data: UnstructuredData) -> Self:
        """Reconstruct a ledger from serialized data."""
        def _coerce_uuid(value: UUID | str) -> UUID:
            if isinstance(value, UUID):
                return value
            return UUID(str(value))

        def _bind_media_fragment_refs(output_data: UnstructuredData, graph: Graph) -> None:
            """Bind persisted RIT media records to their restored graph resource."""

            for record in output_data.get("members", []):
                if (
                    not isinstance(record, dict)
                    or record.get("fragment_type") != "media"
                    or record.get("content_format") != "rit"
                    or "rit_id" not in record
                    or "content" in record
                ):
                    continue
                rit_id = _coerce_uuid(record["rit_id"])
                rit = graph.get(rit_id)
                if rit is None:
                    raise LookupError(f"Media fragment RIT {rit_id} is not present in the graph")
                record["content"] = rit

        graph = Graph.structure(data["graph"])
        output_data = deepcopy(data.get("output_stream", {}))
        _bind_media_fragment_refs(output_data, graph)
        output_stream = OrderedRegistry.structure(output_data, _ctx=graph)

        return cls(
            uid=_coerce_uuid(data["uid"]),
            label=data.get("label", ""),
            graph=graph,
            output_stream=output_stream,
            cursor_id=_coerce_uuid(data["cursor_id"]),
            cursor_history=[_coerce_uuid(uid) for uid in data.get("cursor_history", [])],
            cursor_steps=data.get("cursor_steps", -1),
            choice_steps=data.get("choice_steps", -1),
            reentrant_steps=data.get("reentrant_steps", -1),
            current_update_start_step=data.get("current_update_start_step", 0),
            call_stack_ids=[_coerce_uuid(uid) for uid in data.get("call_stack_ids", [])],
            last_redirect=data.get("last_redirect"),
            redirect_trace=list(data.get("redirect_trace", [])),
            causality_mode=CausalityMode(data.get("causality_mode", CausalityMode.CLEAN.value)),
            causality_break_reason=data.get("causality_break_reason"),
            causality_break_step_id=data.get("causality_break_step_id"),
            user_id=_coerce_uuid(data["user_id"]) if data.get("user_id") else None,
            replay_algorithm_id=data.get("replay_algorithm_id", "diff_v1"),
            checkpoint_cadence=data.get(
                "checkpoint_cadence", cls.model_fields["checkpoint_cadence"].default,
            ),
            committed_state_hash=data.get("committed_state_hash"),
            allocation_counter=data.get("allocation_counter", 0),
            allocation_step=data.get("allocation_step", data.get("cursor_steps", 0)),
        )

    def save_snapshot(self, *, force: bool = False, cadence: int = 0) -> Optional[CheckpointRecord]:
        """Save a checkpoint if forced or cadence says one is due."""
        cadence = cadence if cadence > 0 else self.checkpoint_cadence
        should_save = force or (
            cadence > 0
            and self.choice_steps >= 0
            and (self.choice_steps % cadence) == 0
        )
        if not should_save:
            return None

        engine = get_replay_engine(self.replay_algorithm_id)
        checkpoint_graph = self.graph if self.committed_state_hash is None else self._get_committed_graph()
        checkpoint = engine.make_checkpoint(
            graph=checkpoint_graph,
            step=self.cursor_steps,
            cursor_id=self.cursor_id,
            call_stack_ids=self.call_stack_ids,
            state_hash=self.committed_state_hash,
        )
        self.output_stream.append(checkpoint)
        if self.committed_state_hash is None:
            self.committed_state_hash = checkpoint.state_hash
            self._committed_graph = Graph.structure(checkpoint_graph.unstructure())
        return checkpoint

    def push_snapshot(self) -> Optional[CheckpointRecord]:
        """Legacy alias for forcing a checkpoint save."""
        return self.save_snapshot(force=True)

    def _ordered_records(self) -> list[Entity]:
        # Preserve actual stream append order. HasOrder.seq is class-local and
        # cannot be used to globally sort mixed record kinds.
        return list(self.output_stream.values())

    def _step_records(self, *, upto_step: int | None = None) -> list[StepRecord]:
        selector = Selector(has_kind=StepRecord)
        records = [
            record for record in selector.filter(self.output_stream)
            if record.algorithm_id == self.replay_algorithm_id
        ]
        if upto_step is not None:
            records = [record for record in records if record.step <= upto_step]
        return sorted(records, key=lambda record: (record.step, record.seq))

    def _checkpoint_records(self) -> list[CheckpointRecord]:
        selector = Selector(has_kind=CheckpointRecord)
        records = [
            record for record in selector.filter(self.output_stream)
            if record.algorithm_id == self.replay_algorithm_id
        ]
        return sorted(records, key=lambda record: (record.step, record.seq))

    def _get_committed_graph(self) -> Graph:
        if self._committed_graph is not None:
            return self._committed_graph
        engine = get_replay_engine(self.replay_algorithm_id)
        checkpoints = [
            record for record in self._checkpoint_records()
            if record.step <= self.cursor_steps and (
                record.step < self.cursor_steps or self.committed_state_hash is None
                or record.state_hash == self.committed_state_hash
            )
        ]
        if not checkpoints:
            if self.committed_state_hash is None:
                self._committed_graph = Graph.structure(self.graph.unstructure())
                self.committed_state_hash = self._committed_graph.value_hash()
                return self._committed_graph
            raise RuntimeError("No checkpoint available for committed graph")
        checkpoint = checkpoints[-1]
        graph = engine.restore_checkpoint(checkpoint)
        restored_hash = checkpoint.state_hash
        for record in self._step_records(upto_step=self.cursor_steps):
            if record.step <= checkpoint.step:
                continue
            if record.delta_id is not None:
                delta = self.output_stream.get(record.delta_id)
                if not isinstance(delta, ReplayDelta):
                    raise RuntimeError(f"Invalid or missing delta for StepRecord {record.uid}")
                graph = engine.apply_delta(graph=graph, delta=delta)
            if record.settled:
                restored_hash = record.state_hash
        if self.committed_state_hash is not None and restored_hash != self.committed_state_hash:
            raise ValueError("Committed replay graph hash mismatch")
        self._committed_graph = graph
        return graph

    def rollback_to_step(self, target_step: int, *, reason: str | None = None) -> None:
        """Restore ledger state to ``target_step`` with destructive truncation."""
        if target_step < 0:
            raise ValueError("target_step must be >= 0")
        if target_step > self.cursor_steps:
            raise ValueError(
                f"target_step {target_step} must be <= current step {self.cursor_steps}"
            )
        if target_step and not any(record.step == target_step and record.settled
                                   for record in self._step_records(upto_step=target_step)):
            raise ValueError("Rollback target must be a settled choice")
        if target_step == self.cursor_steps:
            return

        prior_step = self.cursor_steps
        engine = get_replay_engine(self.replay_algorithm_id)
        checkpoints = self._checkpoint_records()
        checkpoint = next(
            (record for record in reversed(checkpoints) if record.step <= target_step),
            None,
        )
        if checkpoint is None:
            raise RuntimeError("No checkpoint available for rollback")

        graph = engine.restore_checkpoint(checkpoint)
        all_active_steps = self._step_records(upto_step=target_step)
        replay_steps = [
            record for record in all_active_steps
            if checkpoint.step < record.step <= target_step
        ]

        for record in replay_steps:
            if record.delta_id is None:
                continue
            delta = self.output_stream.get(record.delta_id)
            if delta is None:
                raise RuntimeError(f"Missing delta for StepRecord {record.uid}")
            if not isinstance(delta, ReplayDelta):
                raise RuntimeError(f"Invalid delta type for StepRecord {record.uid}")
            graph = engine.apply_delta(graph=graph, delta=delta)

        final_cursor_id = checkpoint.cursor_id
        final_call_stack_ids = list(checkpoint.call_stack_ids)
        if all_active_steps:
            final_cursor_id = all_active_steps[-1].cursor_id
            final_call_stack_ids = list(all_active_steps[-1].call_stack_ids)

        history_start = self.cursor_history[0] if self.cursor_history else checkpoint.cursor_id
        if checkpoints and checkpoints[0].step == 0:
            history_start = checkpoints[0].cursor_id
        history: list[UUID] = [history_start]
        history.extend(record.cursor_id for record in all_active_steps)

        reentrant_steps = 0
        for index in range(1, len(history)):
            if history[index] == history[index - 1]:
                reentrant_steps += 1

        choice_steps = sum(1 for record in all_active_steps if record.was_choice)

        ordered_records = self._ordered_records()
        cutoff_index = -1
        for index, record in enumerate(ordered_records):
            record_step = getattr(record, "step", None)
            if isinstance(record_step, int) and record_step <= target_step:
                cutoff_index = index
        target_record = next((record for record in reversed(all_active_steps)
                              if record.step == target_step), None)
        if target_record is not None and target_record.delta_id is not None:
            cutoff_index = max(cutoff_index, next(
                index for index, record in enumerate(ordered_records)
                if record.uid == target_record.delta_id
            ))
        kept_records = ordered_records[: cutoff_index + 1] if cutoff_index >= 0 else []

        truncated_record_count = len(ordered_records) - len(kept_records)
        truncated_step_count = sum(1 for record in self._step_records() if record.step > target_step)

        new_stream = OrderedRegistry()
        new_stream.extend(kept_records)
        new_stream.append(
            RollbackRecord(
                resumed_step=target_step,
                prior_step=prior_step,
                truncated_record_count=truncated_record_count,
                truncated_step_count=truncated_step_count,
                reason=reason,
            )
        )

        self.output_stream = new_stream
        self.graph = graph
        self.committed_state_hash = (
            target_record.state_hash if target_record is not None else checkpoint.state_hash
        )
        self._committed_graph = Graph.structure(graph.unstructure())
        self.cursor_id = final_cursor_id
        self.call_stack_ids = final_call_stack_ids
        self.cursor_steps = target_step
        self.allocation_step = target_step
        self.allocation_counter = 0
        self.choice_steps = choice_steps
        self.current_update_start_step = max(
            [record.step for record in all_active_steps if record.was_choice]
            + [record.step for record in kept_records if isinstance(record, ForcedJumpRecord)],
            default=0,
        )
        self.cursor_history = history
        self.reentrant_steps = reentrant_steps
        self.last_redirect = None
        self.redirect_trace = []
