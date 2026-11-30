"""Replay records emitted into the vm output stream."""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from tangl.core import Graph, Record
from tangl.type_hints import UnstructuredData


class StepRecord(Record):
    """One replay step on the active traversal timeline."""

    step: int
    edge_id: UUID | None = None
    cursor_id: UUID
    entry_phase: str | None = None
    was_choice: bool = False
    delta_id: UUID | None = Field(default=None, json_schema_extra={"include": True})
    state_hash: bytes = Field(default=b"", json_schema_extra={"include": True})
    settled: bool = Field(default=False, json_schema_extra={"include": True})
    call_stack_ids: list[UUID] = Field(default_factory=list)
    algorithm_id: str = ""


class CheckpointRecord(Record):
    """Checkpoint record for fast rollback reconstruction."""

    step: int
    algorithm_id: str
    graph_payload: UnstructuredData
    state_hash: bytes
    cursor_id: UUID
    call_stack_ids: list[UUID] = Field(default_factory=list)

    def restore_graph(self) -> Graph:
        return Graph.structure(self.graph_payload)


class RollbackRecord(Record):
    """Monument record emitted after destructive rollback."""

    resumed_step: int
    prior_step: int
    truncated_record_count: int
    truncated_step_count: int
    reason: str | None = None


class CausalityTransitionRecord(Record):
    """Monotonic causality mode transitions for debug/preview auditing."""

    step: int
    from_mode: str
    to_mode: str
    reason: str
    step_id: str | None = None
    cursor_id: UUID | None = None


class ForcedJumpRecord(Record):
    """One jump: the cursor was moved to ``cursor_id`` outside the offered choices.

    The steps after it cannot be reproduced from choices alone. The target node also
    carries the ``forced`` tag.
    """

    step: int
    cursor_id: UUID
    reason: str = "jump"
