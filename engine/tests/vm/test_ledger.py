"""Contract tests for ``tangl.vm.runtime.ledger``.

Organized by concept:
- Cursor management: cursor property, cursor_id tracking
- Call stack: push_call / pop_call
- Frame creation: get_frame produces a Frame with shared state
- Choice resolution: resolve_choice delegates to frame and syncs state
- Do versus jump: a choice must leave the cursor; a jump is forced and recorded

.. storytangl-topic::
   :topics: ledger, frame, resolution_phase
   :facets: tests
   :relation: tests
"""

from __future__ import annotations

from uuid import uuid4

import pytest

import tangl.vm.system_handlers as system_handlers
from tangl.core import EntityTemplate, Graph, Selector, Snapshot, TemplateRegistry
from tangl.journal.fragments import ChoiceFragment, ContentFragment, JournalMarkerFragment
from tangl.journal.media import MediaFragment as JournalMediaFragment
from tangl.media.media_data_type import MediaDataType
from tangl.vm import TraversableGraphFactory
from tangl.vm.dispatch import on_prereqs
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.vm.replay import (
    CausalityTransitionRecord,
    ForcedJumpRecord,
    RollbackRecord,
    StepRecord,
)
from tangl.vm.resolution_phase import ResolutionPhase
from tangl.vm.runtime.frame import Frame, PhaseCtx
from tangl.vm.runtime.causality import CausalityMode
from tangl.vm.runtime.ledger import Ledger
from tangl.vm.traversal import get_visit_count
from tangl.vm.traversable import (
    AnonymousEdge,
    TraversableEdge,
    TraversableNode,
)


def _node(graph: Graph, **kwargs) -> TraversableNode:
    node = TraversableNode(**kwargs)
    graph.add(node)
    return node


def _edge(graph: Graph, **kwargs) -> TraversableEdge:
    edge = TraversableEdge(**kwargs)
    graph.add(edge)
    return edge


class RefTraversableEdge(TraversableEdge):
    """Test edge exposing factory predecessor/successor refs."""

    predecessor_ref: bytes | None = None
    successor_ref: str | None = None


class LedgerFactoryTestDouble(TraversableGraphFactory):
    """Test-local singleton subclass used for VM ledger factory coverage."""


def _factory_graph(*labels: str) -> tuple[Graph, list[TraversableNode]]:
    """Build a linear traversable graph through the VM factory."""
    LedgerFactoryTestDouble.clear_instances()
    template_registry = TemplateRegistry(label="ledger_factory_templates")
    templates = [
        EntityTemplate(label=label, payload=TraversableNode(label=label), registry=template_registry)
        for label in labels
    ]
    for index in range(len(templates) - 1):
        EntityTemplate(
            label=f"{labels[index]}.go",
            payload=RefTraversableEdge(
                label=f"{labels[index]}_go",
                predecessor_ref=templates[index].content_hash(),
                successor_ref=labels[index + 1],
            ),
            registry=template_registry,
        )

    factory = LedgerFactoryTestDouble(label="ledger_factory", templates=template_registry)
    graph = factory.materialize_graph()
    nodes = [graph.find_node(Selector(label=label)) for label in labels]
    assert all(isinstance(node, TraversableNode) for node in nodes)
    return graph, nodes


# ============================================================================
# Helpers
# ============================================================================


def _make_ledger(*labels: str) -> tuple[Ledger, list[TraversableNode]]:
    """Build a ledger with a linear graph and cursor at the first node."""
    g = Graph()
    nodes = [_node(g, label=lbl) for lbl in labels]
    for i in range(len(nodes) - 1):
        _edge(g, predecessor_id=nodes[i].uid,
            successor_id=nodes[i + 1].uid,
        )
    ledger = Ledger(graph=g, cursor_id=nodes[0].uid)
    return ledger, nodes


# ============================================================================
# Cursor management
# ============================================================================


class TestLedgerCursor:
    def test_cursor_property_resolves_from_graph(self) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        assert ledger.cursor is a
        assert ledger.cursor_id == a.uid

    def test_cursor_setter_updates_id(self) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        ledger.cursor = b
        assert ledger.cursor_id == b.uid

    def test_from_graph_initializes_with_entry_cursor_id(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        _node(g, label="b")

        ledger = Ledger.from_graph(graph=g, entry_id=a.uid)
        assert ledger.cursor_id == a.uid
        assert ledger.cursor is a
        assert ledger.cursor_history == [a.uid]
        assert ledger.choice_steps == 0
        assert ledger.cursor_steps == 0

    def test_from_graph_defaults_to_graph_initial_cursor_id(self) -> None:
        graph, nodes = _factory_graph("start", "next")
        start = nodes[0]

        try:
            ledger = Ledger.from_graph(graph=graph)
        finally:
            LedgerFactoryTestDouble.clear_instances()

        assert graph.initial_cursor_id == start.uid
        assert ledger.cursor_id == start.uid
        assert ledger.cursor is start

    def test_initialize_ledger_updates_call_stack_ids(self, monkeypatch) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        call_edge = _edge(
            g,
            predecessor_id=a.uid,
            successor_id=b.uid,
            return_phase=ResolutionPhase.UPDATE,
        )
        ledger = Ledger(graph=g, cursor_id=a.uid)

        class _FrameWithReturn:
            return_stack = [call_edge]

        monkeypatch.setattr(Ledger, "get_frame", lambda self: _FrameWithReturn())
        ledger.initialize_ledger(entry_id=a.uid)
        assert ledger.call_stack_ids == [call_edge.uid]

    def test_initialize_ledger_requires_explicit_entry_or_graph_default(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        ledger = Ledger(graph=g, cursor_id=a.uid)

        with pytest.raises(ValueError, match="graph does not define initial_cursor_id"):
            ledger.initialize_ledger()

    def test_fresh_construction_initializes_counters(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        ledger = Ledger(graph=g, cursor_id=a.uid)
        assert ledger.cursor_steps == 0
        assert ledger.choice_steps == 0
        assert ledger.reentrant_steps == 0
        assert ledger.cursor_history == [a.uid]


class TestLedgerCausality:
    def test_mark_soft_dirty_records_single_transition(self) -> None:
        ledger, _ = _make_ledger("a", "b")

        assert ledger.mark_soft_dirty("debug_check_expr", step_id="node-1") is True
        assert ledger.mark_soft_dirty("debug_check_expr", step_id="node-1") is False
        assert ledger.causality_mode == CausalityMode.SOFT_DIRTY

        transitions = list(Selector(has_kind=CausalityTransitionRecord).filter(ledger.output_stream))
        assert len(transitions) == 1
        transition = transitions[0]
        assert transition.from_mode == CausalityMode.CLEAN.value
        assert transition.to_mode == CausalityMode.SOFT_DIRTY.value
        assert transition.reason == "debug_check_expr"
        assert transition.step_id == "node-1"

    def test_escalate_to_hard_dirty_is_monotonic_and_recorded_once(self) -> None:
        ledger, _ = _make_ledger("a", "b")

        assert ledger.mark_soft_dirty("debug_get_node_info") is True
        assert ledger.escalate_to_hard_dirty("stub_link_accepted", step_id="dep-1") is True
        assert ledger.escalate_to_hard_dirty("stub_link_accepted", step_id="dep-2") is False
        assert ledger.causality_mode == CausalityMode.HARD_DIRTY
        assert ledger.causality_break_reason == "stub_link_accepted"
        assert ledger.causality_break_step_id == "dep-1"

        transitions = list(Selector(has_kind=CausalityTransitionRecord).filter(ledger.output_stream))
        assert len(transitions) == 2
        assert transitions[-1].from_mode == CausalityMode.SOFT_DIRTY.value
        assert transitions[-1].to_mode == CausalityMode.HARD_DIRTY.value
        assert transitions[-1].reason == "stub_link_accepted"
        assert transitions[-1].step_id == "dep-1"

    def test_causality_fields_roundtrip_through_structure(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        ledger.mark_soft_dirty("debug_check_expr", step_id="n1")
        ledger.escalate_to_hard_dirty("stub_link_accepted", step_id="dep-5")

        payload = ledger.unstructure()
        restored = Ledger.structure(payload)

        assert restored.causality_mode == CausalityMode.HARD_DIRTY
        assert restored.causality_break_reason == "stub_link_accepted"
        assert restored.causality_break_step_id == "dep-5"


# ============================================================================
# Call stack
# ============================================================================


class TestLedgerCallStack:
    def test_push_call_requires_return_phase(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        edge = _edge(g, predecessor_id=a.uid, successor_id=b.uid,
        )
        ledger = Ledger(graph=g, cursor_id=a.uid)
        with pytest.raises(ValueError):
            ledger.push_call(edge)

    def test_push_and_pop(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        call_edge = _edge(g, predecessor_id=a.uid, successor_id=b.uid,
            return_phase=ResolutionPhase.UPDATE,
        )
        ledger = Ledger(graph=g, cursor_id=a.uid)
        ledger.push_call(call_edge)
        popped = ledger.pop_call()
        assert popped is call_edge

    def test_empty_pop_raises(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        ledger = Ledger(graph=g, cursor_id=a.uid)
        with pytest.raises(IndexError):
            ledger.pop_call()


# ============================================================================
# Frame creation
# ============================================================================


class TestLedgerGetFrame:
    def test_returns_frame(self) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        frame = ledger.get_frame()
        assert isinstance(frame, Frame)
        assert frame.graph is ledger.graph
        assert frame.cursor is a

    def test_raises_when_call_stack_contains_unresolved_edge_id(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        ledger.call_stack_ids = [uuid4()]
        with pytest.raises(ValueError, match="unresolved edge id"):
            ledger.get_frame()

    def test_make_phase_ctx_includes_populated_local_authorities(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        ledger.local_behaviors.register(
            task="noop",
            func=lambda *, caller=None, ctx=None, **_: None,
        )

        ctx = ledger._make_phase_ctx()

        assert ledger.local_behaviors in ctx.get_authorities()


# ============================================================================
# Choice resolution
# ============================================================================


class TestLedgerResolveChoice:
    def test_resolve_updates_cursor(self) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        g = ledger.graph
        edge = list(a.edges_out())[0]
        ledger.resolve_choice(edge.uid)
        assert ledger.cursor is b

    def test_resolve_increments_counters(self) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        initial_choice = ledger.choice_steps
        edge = list(a.edges_out())[0]
        ledger.resolve_choice(edge.uid)
        assert ledger.choice_steps == initial_choice + 1

    def test_resolve_records_current_update_start_step(self) -> None:
        ledger, [a, _b] = _make_ledger("a", "b")
        edge = list(a.edges_out())[0]

        ledger.resolve_choice(edge.uid)

        assert ledger.current_update_start_step == 1

    def test_resolve_choice_forwards_choice_payload_to_frame(self, monkeypatch) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        edge = list(a.edges_out())[0]
        captured: dict[str, object] = {}

        class _FrameWithCapture:
            cursor_steps = 0
            cursor = b
            return_stack = []
            cursor_trace = [b.uid]
            last_redirect = None
            redirect_trace = []

            def resolve_choice(self, arg_edge, *, choice_payload=None, **_kwargs) -> None:
                captured["edge"] = arg_edge
                captured["choice_payload"] = choice_payload

        monkeypatch.setattr(Ledger, "get_frame", lambda self: _FrameWithCapture())
        payload = {"move": "knight", "to": "b6"}
        ledger.resolve_choice(edge.uid, choice_payload=payload)

        assert captured["edge"] is edge
        assert captured["choice_payload"] == payload

    def test_resolve_choice_extends_full_cursor_trace(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        c = _node(g, label="c")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid)

        @on_prereqs
        def redirect(*, caller, ctx, **kw):
            if caller is b:
                return AnonymousEdge(predecessor=b, successor=c)
            return None

        ledger = Ledger(graph=g, cursor_id=a.uid)
        edge = list(a.edges_out())[0]
        ledger.resolve_choice(edge.uid)

        assert ledger.cursor_history == [a.uid, b.uid, c.uid]
        assert ledger.cursor_id == c.uid
        assert get_visit_count(b.uid, ledger.cursor_history) == 1

    def test_ledger_local_behaviors_participate_in_frame_phase_dispatch(self) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        b.locals = {}
        edge = list(a.edges_out())[0]

        ledger.local_behaviors.register(
            task="apply_update",
            func=lambda *, caller, ctx, **_: caller.locals.__setitem__("ledger_local", True),
        )

        ledger.resolve_choice(edge.uid)
        assert b.locals["ledger_local"] is True

    def test_resolve_choice_copies_redirect_observability(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        c = _node(g, label="c")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid)

        @on_prereqs
        def redirect(*, caller, ctx, **kw):
            if caller is b:
                return AnonymousEdge(predecessor=b, successor=c)
            return None

        ledger = Ledger(graph=g, cursor_id=a.uid)
        edge = list(a.edges_out())[0]
        ledger.resolve_choice(edge.uid)

        assert ledger.last_redirect is not None
        assert ledger.last_redirect["phase"] == "prereqs"
        assert ledger.last_redirect["successor_id"] == str(c.uid)
        assert len(ledger.redirect_trace) == 1

    def test_container_descent_positions_appear_in_history(self) -> None:
        g = Graph()
        root = _node(g, label="root")
        container = _node(g, label="scene")
        entry = _node(g, label="entry")
        container.add_child(entry)
        container.source_id = entry.uid
        _edge(g, predecessor_id=root.uid, successor_id=container.uid)

        # Register just the container descent prereq handler for this test.
        import tangl.vm.system_handlers as sh
        on_prereqs(sh.descend_into_container)

        ledger = Ledger(graph=g, cursor_id=root.uid)
        edge = list(root.edges_out())[0]
        ledger.resolve_choice(edge.uid)

        assert ledger.cursor_history == [root.uid, container.uid, entry.uid]

    def test_section_marked_container_entry_appends_marker_fragment(self) -> None:
        g = Graph()
        root = _node(g, label="root")
        scene = _node(
            g,
            label="scene",
            locals={
                "section_type": "scene",
                "section_name": "opening",
                "section_path": "book_1.scene_1",
            },
        )
        entry = _node(g, label="entry")
        scene.add_child(entry)
        scene.source_id = entry.uid
        _edge(g, predecessor_id=root.uid, successor_id=scene.uid)

        import tangl.vm.system_handlers as sh
        on_prereqs(sh.descend_into_container)

        ledger = Ledger(graph=g, cursor_id=root.uid)
        edge = list(root.edges_out())[0]
        ledger.resolve_choice(edge.uid)

        marker = ledger.find_marker("opening", marker_type="scene")
        assert marker is not None
        assert marker.content == "opening"
        assert marker.path == "book_1.scene_1"
        assert marker.source_id == scene.uid
        assert ledger.get_marked_slice("opening", marker_type="scene") == [
            marker,
        ]

    def test_reentrant_steps_increments_on_self_loop_hops(self) -> None:
        ledger, [a, _b] = _make_ledger("a", "b")

        # Drive through ledger path so counters are synchronized from frame trace.
        g = ledger.graph
        edge = _edge(g, predecessor_id=a.uid, successor_id=a.uid)
        before = ledger.reentrant_steps
        ledger.resolve_choice(edge.uid)
        assert ledger.reentrant_steps == before + 1

    def test_resolve_raises_on_missing_edge_and_preserves_state(self) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        initial_choice = ledger.choice_steps
        initial_cursor_steps = ledger.cursor_steps
        initial_cursor_id = ledger.cursor_id
        initial_history = list(ledger.cursor_history)

        with pytest.raises(ValueError, match="Choice edge not found"):
            ledger.resolve_choice(uuid4())

        assert ledger.choice_steps == initial_choice
        assert ledger.cursor_steps == initial_cursor_steps
        assert ledger.cursor_id == initial_cursor_id
        assert ledger.cursor_history == initial_history

    def test_resolve_raises_on_null_return_stack_and_preserves_state(
        self,
        monkeypatch,
    ) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        edge = list(a.edges_out())[0]
        initial_choice = ledger.choice_steps
        initial_cursor_steps = ledger.cursor_steps
        initial_cursor_id = ledger.cursor_id
        initial_history = list(ledger.cursor_history)

        class _BadFrame:
            cursor_steps = 0
            cursor = a
            return_stack = [None]

            def resolve_choice(self, *_args, **_kwargs) -> None:
                return None

        monkeypatch.setattr(Ledger, "get_frame", lambda self: _BadFrame())

        with pytest.raises(ValueError, match="null edge"):
            ledger.resolve_choice(edge.uid)

        assert ledger.choice_steps == initial_choice
        assert ledger.cursor_steps == initial_cursor_steps
        assert ledger.cursor_id == initial_cursor_id
        assert ledger.cursor_history == initial_history


def _records(ledger: Ledger, kind: type) -> list:
    return [record for record in ledger.output_stream if isinstance(record, kind)]


class TestLedgerDoAndJump:
    """#757: a "do" resolves a choice offered at the cursor; anything else is a jump."""

    def test_off_cursor_edge_is_refused_before_any_effect(self) -> None:
        ledger, [a, b, _c] = _make_ledger("a", "b", "c")
        off_cursor = list(b.edges_out())[0]
        ledger.get_frame()  # settle the initial checkpoint before measuring
        before = (ledger.graph.value_hash(), len(ledger.output_stream), ledger.cursor_steps)

        with pytest.raises(ValueError, match="Use jump"):
            ledger.resolve_choice(off_cursor.uid)

        assert ledger.cursor is a
        assert (ledger.graph.value_hash(), len(ledger.output_stream), ledger.cursor_steps) == before

    def test_automatic_continuation_is_refused(self) -> None:
        ledger, [a, b] = _make_ledger("a", "b")
        auto = _edge(
            ledger.graph,
            predecessor_id=a.uid,
            successor_id=b.uid,
            trigger_phase=ResolutionPhase.PREREQS,
        )

        with pytest.raises(ValueError, match="automatic continuation"):
            ledger.resolve_choice(auto.uid)

        assert ledger.cursor is a
        assert ledger.choice_steps == 0

    def test_jump_marks_the_target_forced_and_records_it(self) -> None:
        """Provisioning needs the system handlers; see the service jump test."""
        ledger, [a, _b, c] = _make_ledger("a", "b", "c")

        ledger.jump_to_node(c.uid)

        assert ledger.cursor is c
        assert "forced" in c.tags
        assert [record.cursor_id for record in _records(ledger, ForcedJumpRecord)] == [c.uid]
        assert ledger.causality_mode is CausalityMode.SOFT_DIRTY
        assert ledger.choice_steps == 0
        steps = _records(ledger, StepRecord)
        assert steps and not any(record.was_choice for record in steps)
        assert ledger.current_update_start_step == 1

        # A second jump is recorded, but no mode changed, so no second transition.
        ledger.jump_to_node(a.uid)
        assert [record.cursor_id for record in _records(ledger, ForcedJumpRecord)] == [c.uid, a.uid]
        transitions = _records(ledger, CausalityTransitionRecord)
        assert [(t.from_mode, t.to_mode) for t in transitions] == [("clean", "soft_dirty")]

    def test_jump_refuses_a_missing_target(self) -> None:
        ledger, [a] = _make_ledger("a")
        with pytest.raises(ValueError, match="Jump target"):
            ledger.jump_to_node(uuid4())
        assert ledger.cursor is a
        assert ledger.causality_mode is CausalityMode.CLEAN

    def test_jumped_ledger_survives_json_round_trip_and_rollback(self) -> None:
        ledger, [a, b, c] = _make_ledger("a", "b", "c")
        ledger.jump_to_node(b.uid)
        jump_step = ledger.cursor_steps

        restored = Ledger.structure(Json.deserialize(Json.serialize(ledger.unstructure())))

        assert restored.cursor_id == b.uid
        assert "forced" in restored.graph.get(b.uid).tags
        assert restored.causality_mode is CausalityMode.SOFT_DIRTY
        assert [r.cursor_id for r in _records(restored, ForcedJumpRecord)] == [b.uid]

        restored.resolve_choice(list(restored.cursor.edges_out())[0].uid)
        assert restored.cursor_id == c.uid

        restored.rollback_to_step(jump_step)
        assert restored.cursor_id == b.uid
        assert "forced" in restored.graph.get(b.uid).tags

        restored.rollback_to_step(0)
        assert restored.cursor_id == a.uid
        assert "forced" not in restored.graph.get(b.uid).tags


class TestLedgerJournal:
    def test_get_journal_filters_non_fragments(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        content = ContentFragment(content="hello", step=0)
        choice = ChoiceFragment(edge_id=uuid4(), text="go", step=1)
        snapshot = Snapshot.from_entity(ledger)
        ledger.output_stream.append(content)
        ledger.output_stream.append(snapshot)
        ledger.output_stream.append(choice)

        journal = ledger.get_journal()
        assert journal == [content, choice]

    def test_get_journal_applies_since_step_and_limit(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        f1 = ContentFragment(content="one", step=0)
        f2 = ContentFragment(content="two", step=2)
        f3 = ChoiceFragment(edge_id=uuid4(), text="three", step=3)
        ledger.output_stream.extend([f1, f2, f3])

        assert ledger.get_journal(since_step=2) == [f2, f3]
        assert ledger.get_journal(limit=2) == [f2, f3]

    def test_get_slice_applies_half_open_step_bounds_and_selector(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        f1 = ContentFragment(content="one", step=1)
        f2 = ContentFragment(content="two", step=2)
        f3 = ChoiceFragment(edge_id=uuid4(), text="three", step=3)
        ledger.output_stream.extend([f1, f2, f3])

        content_only = Selector(predicate=lambda fragment: fragment.fragment_type == "content")

        assert ledger.get_slice(since_step=1, until_step=3, selector=content_only) == [f1, f2]
        assert ledger.get_journal(since_step=1, until_step=3, selector=content_only) == [
            f1,
            f2,
        ]

    def test_get_slice_excludes_unstamped_fragments_from_bounded_ranges(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        unstamped = ContentFragment(content="legacy")
        current = ContentFragment(content="current", step=2)
        ledger.output_stream.extend([unstamped, current])

        assert ledger.get_slice() == [unstamped, current]
        assert ledger.get_slice(since_step=0, until_step=0) == [unstamped]
        assert ledger.get_slice(since_step=2, until_step=3) == [current]

    def test_get_current_update_uses_resolution_watermark(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        f1 = ContentFragment(content="previous", step=1)
        f2 = ContentFragment(content="current one", step=2)
        f3 = ChoiceFragment(edge_id=uuid4(), text="current two", step=3)
        live_choice = ChoiceFragment(edge_id=uuid4(), text="live affordance")
        f4 = ContentFragment(content="future", step=4)
        ledger.output_stream.extend([f1, f2, f3, live_choice, f4])
        ledger.current_update_start_step = 2
        ledger.cursor_steps = 3

        assert ledger.get_current_update() == [f2, f3, live_choice]

    def test_marker_slice_runs_from_marker_to_next_logical_marker(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        scene_start = JournalMarkerFragment(
            marker_type="scene",
            marker_name="scene_1",
            step=1,
        )
        f1 = ContentFragment(content="scene prose", step=1)
        f2 = ContentFragment(content="scene choice", step=2)
        next_book = JournalMarkerFragment(
            marker_type="book",
            marker_name="book_2",
            step=3,
        )
        f3 = ContentFragment(content="next book", step=3)
        ledger.output_stream.extend([scene_start, f1, f2, next_book, f3])
        ledger.cursor_steps = 3

        presentation = Selector(predicate=lambda fragment: fragment.fragment_type != "marker")

        assert ledger.find_marker("scene_1", marker_type="scene") is scene_start
        assert ledger.get_marked_slice(
            "scene_1",
            marker_type="scene",
            stop_marker_types=["scene", "book"],
            selector=presentation,
        ) == [f1, f2]

    def test_marker_slice_starts_at_marker_position_within_same_step(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        before = ContentFragment(content="before bookmark", step=2)
        after = ContentFragment(content="after bookmark", step=2)
        next_section = JournalMarkerFragment(
            marker_type="bookmark",
            marker_name="next",
            step=2,
        )
        excluded = ContentFragment(content="after next bookmark", step=2)
        ledger.cursor_steps = 2
        ledger.output_stream.append(before)
        marker = ledger.set_bookmark("here")
        ledger.output_stream.extend([after, next_section, excluded])

        presentation = Selector(predicate=lambda fragment: fragment.fragment_type != "marker")

        assert marker.step == before.step == after.step
        assert ledger.get_marked_slice("here", selector=presentation) == [after]

    def test_set_bookmark_appends_named_marker(self) -> None:
        ledger, _ = _make_ledger("a", "b")

        bookmark = ledger.set_bookmark("intro", step=2)

        assert bookmark.fragment_type == "marker"
        assert bookmark.marker_type == "bookmark"
        assert bookmark.marker_name == "intro"
        assert ledger.find_marker("intro") is bookmark
        with pytest.raises(KeyError, match="Bookmark already exists"):
            ledger.set_bookmark("intro")

    def test_get_journal_preserves_base_media_fragments(self) -> None:
        ledger, _ = _make_ledger("a", "b")
        media = JournalMediaFragment(
            content="https://example.com/cover.svg",
            content_type=MediaDataType.IMAGE,
            content_format="url",
            step=1,
        )
        ledger.output_stream.append(media)

        assert ledger.get_journal() == [media]


class TestLedgerReplayRollback:
    @staticmethod
    def _visit_queries(ledger: Ledger) -> dict[str, object]:
        ctx = PhaseCtx(
            graph=ledger.graph,
            cursor_id=ledger.cursor_id,
            meta={"cursor_history": list(ledger.cursor_history)},
        )
        return system_handlers.contribute_visit_stats(caller=ledger.cursor, ctx=ctx)

    def test_visit_queries_follow_restore_rollback_and_replay(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        edge_ab = _edge(g, predecessor_id=a.uid, successor_id=b.uid)
        edge_ba = _edge(g, predecessor_id=b.uid, successor_id=a.uid)
        ledger = Ledger.from_graph(graph=g, entry_id=a.uid)
        ledger.resolve_choice(edge_ab.uid)
        ledger.resolve_choice(edge_ba.uid)
        ledger.resolve_choice(edge_ab.uid)

        restored = Ledger.structure(ledger.unstructure())
        restored_ns = self._visit_queries(restored)
        assert restored_ns["visit_count"]("a") == 2
        assert restored_ns["visit_count"]("b") == 2
        assert restored_ns["steps_since_visit"]("a") == 1
        assert restored_ns["steps_since_visit"]("b") == 0

        restored.rollback_to_step(2)
        rolled_back_ns = self._visit_queries(restored)
        assert rolled_back_ns["visit_count"]("a") == 2
        assert rolled_back_ns["visit_count"]("b") == 1
        assert rolled_back_ns["steps_since_visit"]("a") == 0
        assert rolled_back_ns["steps_since_visit"]("b") == 1

        restored.resolve_choice(edge_ab.uid)
        replayed_ns = self._visit_queries(restored)
        assert replayed_ns["visit_count"]("a") == 2
        assert replayed_ns["visit_count"]("b") == 2
        assert replayed_ns["steps_since_visit"]("a") == 1
        assert replayed_ns["steps_since_visit"]("b") == 0

    def test_rollback_truncates_and_appends_monument(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        c = _node(g, label="c")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid)
        _edge(g, predecessor_id=b.uid, successor_id=c.uid)

        ledger = Ledger.from_graph(graph=g, entry_id=a.uid)
        edge_ab = next(a.edges_out())
        edge_bc = next(b.edges_out())
        ledger.resolve_choice(edge_ab.uid)
        ledger.resolve_choice(edge_bc.uid)

        before_count = len(list(ledger.output_stream.values()))
        assert ledger.step == 2
        assert ledger.cursor_id == c.uid

        ledger.rollback_to_step(1, reason="test rollback")

        assert ledger.step == 1
        assert ledger.cursor_id == b.uid
        assert len(list(ledger.output_stream.values())) <= before_count

        monuments = list(Selector(has_kind=RollbackRecord).filter(ledger.output_stream))
        assert len(monuments) == 1
        assert monuments[0].resumed_step == 1
        assert monuments[0].prior_step == 2
        assert monuments[0].truncated_step_count >= 1

        step_records = list(Selector(has_kind=StepRecord).filter(ledger.output_stream))
        assert step_records
        assert all(record.step <= 1 for record in step_records)

    def test_rollback_allows_rebranch_after_truncation(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        c = _node(g, label="c")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid)
        _edge(g, predecessor_id=b.uid, successor_id=c.uid)

        ledger = Ledger.from_graph(graph=g, entry_id=a.uid)
        edge_ab = next(a.edges_out())
        edge_bc = next(b.edges_out())
        ledger.resolve_choice(edge_ab.uid)
        ledger.resolve_choice(edge_bc.uid)
        ledger.rollback_to_step(1)

        # Re-apply from resumed position.
        ledger.resolve_choice(edge_bc.uid)
        assert ledger.step == 2
        assert ledger.cursor_id == c.uid
