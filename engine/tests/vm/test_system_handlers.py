"""Contract tests for ``tangl.vm.system_handlers``.

Tests each system handler function directly, then verifies they fire
correctly through the dispatch do_* functions.

Organized by pipeline phase:
- gather_ns: contribute_locals, contribute_satisfied_deps
- validate: validate_successor_exists
- prereqs: descend_into_container, follow_triggered_prereqs
- update: mark_visited
- postreqs: follow_triggered_postreqs
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from tangl.core import EntityTemplate, Graph, GraphFactory, Selector, TemplateRegistry
from tangl.core.runtime_op import Effect, Predicate
from tangl.vm.dispatch import (
    dispatch as vm_dispatch,
    do_gather_ns,
    do_prereqs,
    do_update,
    do_validate,
    do_postreqs,
)
from tangl.vm.resolution_phase import ResolutionPhase
from tangl.vm.traversable import (
    AnonymousEdge,
    TraversableEdge,
    TraversableNode,
)
from tangl.vm import Dependency, Requirement
from tangl.vm.runtime.frame import PhaseCtx


def _node(graph: Graph, **kwargs) -> TraversableNode:
    node = TraversableNode(**kwargs)
    graph.add(node)
    return node


def _edge(graph: Graph, **kwargs) -> TraversableEdge:
    edge = TraversableEdge(**kwargs)
    graph.add(edge)
    return edge

def _first_target_unviable(trigger: ResolutionPhase) -> tuple[Graph, TraversableNode, TraversableNode]:
    """``a`` triggers to ``b``, then to ``c``. ``b`` exists but has a hard
    dependency nothing can provide, so it cannot be entered."""
    g = Graph()
    a = _node(g, label="a")
    b = _node(g, label="b")
    c = _node(g, label="c")
    g.add(Dependency(predecessor_id=b.uid, label="companion",
                     requirement=Requirement(has_identifier="nobody")))
    for target in (b, c):
        _edge(g, predecessor_id=a.uid, successor_id=target.uid, trigger_phase=trigger)
    return g, a, c

# Import registers the handlers — must happen after clean_vm_dispatch yields
import tangl.vm.system_handlers as sh


@pytest.fixture(autouse=True)
def register_system_handlers(clean_vm_dispatch):
    """Re-register system handlers after dispatch is cleared.

    The autouse ``clean_vm_dispatch`` fixture clears the registry.
    We need to re-import/re-register handlers for these tests.
    """
    # Re-register each handler explicitly
    from tangl.vm.dispatch import on_gather_ns, on_validate, on_prereqs, on_update, on_postreqs
    on_gather_ns(sh.contribute_runtime_baseline)
    on_gather_ns(sh.contribute_selected_edge_context)
    on_gather_ns(sh.contribute_locals)
    on_gather_ns(sh.contribute_satisfied_deps)
    on_gather_ns(sh.contribute_runtime_user_context)
    on_gather_ns(sh.contribute_visit_stats)
    on_validate(sh.validate_successor_exists)
    on_prereqs(sh.descend_into_container)
    on_prereqs(sh.follow_triggered_prereqs)
    on_update(sh.apply_selected_edge_effects)
    on_update(sh.apply_runtime_effects)
    on_update(sh.mark_visited)
    on_postreqs(sh.follow_triggered_postreqs)


@pytest.fixture
def ctx() -> SimpleNamespace:
    return SimpleNamespace(
        selected_edge=None,
        get_meta=lambda: {},
        get_authorities=lambda: [vm_dispatch],
        get_inline_behaviors=lambda: [],
    )


# ============================================================================
# Namespace: contribute_locals
# ============================================================================


class TestContributeLocals:
    def test_returns_locals_dict(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        node.locals = {"key": "val"}
        result = sh.contribute_locals(caller=node, ctx=None)
        assert result == {"key": "val"}

    def test_returns_none_if_no_locals(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        node.locals = {}
        result = sh.contribute_locals(caller=node, ctx=None)
        # falsy dict returns None
        assert result is None

    def test_fires_through_gather_ns(self, ctx) -> None:
        g = Graph()
        node = _node(g, label="n")
        node.locals = {"mood": "happy"}
        ns = do_gather_ns(node, ctx=ctx)
        assert ns["mood"] == "happy"


class TestContributeRuntimeBaseline:
    def test_cursor_and_graph_present_without_ctx_symbol(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        baseline_ctx = SimpleNamespace(
            graph=g,
            cursor=node,
            selected_edge=None,
            get_meta=lambda: {},
        get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
        )
        ns = do_gather_ns(node, ctx=baseline_ctx)
        assert ns["cursor"] is node
        assert ns["graph"] is g
        assert "ctx" not in ns

    def test_satisfied_deps_include_ancestor_scopes(self, ctx) -> None:
        g = Graph()
        scene = _node(g, label="scene")
        block = _node(g, label="block")
        provider = _node(g, label="guide")
        scene.add_child(block)

        dep = Dependency(
            predecessor_id=scene.uid,
            label="companion",
            requirement=Requirement(has_kind=TraversableNode),
        )
        g.add(dep)
        dep.set_provider(provider)

        ns = do_gather_ns(block, ctx=ctx)
        assert ns["companion"] is provider

    def test_nearer_satisfied_deps_override_ancestor_scopes(self, ctx) -> None:
        g = Graph()
        scene = _node(g, label="scene")
        block = _node(g, label="block")
        parent_provider = _node(g, label="parent_guide")
        child_provider = _node(g, label="child_guide")
        scene.add_child(block)

        parent_dep = Dependency(
            predecessor_id=scene.uid,
            label="companion",
            requirement=Requirement(has_kind=TraversableNode),
        )
        child_dep = Dependency(
            predecessor_id=block.uid,
            label="companion",
            requirement=Requirement(has_kind=TraversableNode),
        )
        g.add(parent_dep)
        g.add(child_dep)
        parent_dep.set_provider(parent_provider)
        child_dep.set_provider(child_provider)

        ns = do_gather_ns(block, ctx=ctx)
        assert ns["companion"] is child_provider

    def test_selected_edge_context_includes_endpoint_shortcuts(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        edge = _edge(g, predecessor_id=a.uid, successor_id=b.uid)
        edge_ctx = SimpleNamespace(
            graph=g,
            cursor=b,
            selected_edge=edge,
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
            get_meta=lambda: {"cursor_history": [a.uid, b.uid]},
        )

        ns = do_gather_ns(b, ctx=edge_ctx)

        assert ns["_edge"] is edge
        assert ns["_p"] is a
        assert ns["_predecessor"] is a
        assert ns["_s"] is b
        assert ns["_successor"] is b

    def test_selected_edge_context_can_fallback_to_cursor_history(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        edge = AnonymousEdge(successor=b)
        edge_ctx = SimpleNamespace(
            graph=g,
            cursor=b,
            selected_edge=edge,
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
            get_meta=lambda: {"cursor_history": [a.uid, b.uid]},
        )

        ns = do_gather_ns(b, ctx=edge_ctx)

        assert ns["_p"] is a
        assert ns["_s"] is b


class TestContributeRuntimeUserContext:
    def test_reads_user_and_user_id_from_ctx_meta(self) -> None:
        user = SimpleNamespace(uid="user-1", get_ns=lambda: {"rank": "captain"})
        runtime_ctx = SimpleNamespace(get_meta=lambda: {"user": user, "user_id": user.uid})

        result = sh.contribute_runtime_user_context(caller=None, ctx=runtime_ctx)

        assert result is not None
        assert result["user"] is user
        assert result["user_id"] == "user-1"
        assert result["rank"] == "captain"

    def test_gather_ns_includes_user_symbols(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        user = SimpleNamespace(uid="user-2", get_ns=lambda: {"achievements": 3})
        runtime_ctx = SimpleNamespace(
            graph=g,
            cursor=node,
            selected_edge=None,
            get_meta=lambda: {"user": user, "user_id": user.uid},
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
        )

        ns = do_gather_ns(node, ctx=runtime_ctx)

        assert ns["user"] is user
        assert ns["user_id"] == "user-2"
        assert ns["achievements"] == 3

    def test_gather_ns_handles_user_without_get_ns(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        user = SimpleNamespace(uid="user-3")
        runtime_ctx = SimpleNamespace(
            graph=g,
            cursor=node,
            selected_edge=None,
            get_meta=lambda: {"user": user, "user_id": user.uid},
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
        )

        ns = do_gather_ns(node, ctx=runtime_ctx)

        assert ns["user"] is user
        assert ns["user_id"] == "user-3"

    def test_gather_ns_does_not_allow_user_ns_to_override_reserved_symbols(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        user = SimpleNamespace(
            uid="user-4",
            get_ns=lambda: {"user": "spoofed", "user_id": "spoofed", "rank": "gm"},
        )
        runtime_ctx = SimpleNamespace(
            graph=g,
            cursor=node,
            selected_edge=None,
            get_meta=lambda: {"user": user, "user_id": user.uid},
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
        )

        ns = do_gather_ns(node, ctx=runtime_ctx)

        assert ns["user"] is user
        assert ns["user_id"] == "user-4"
        assert ns["rank"] == "gm"


class TestContributeVisitStats:
    def test_gather_ns_includes_generic_visit_stats(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        runtime_ctx = SimpleNamespace(
            graph=g,
            cursor=b,
            selected_edge=None,
            get_meta=lambda: {"cursor_history": [a.uid, b.uid, b.uid]},
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
        )

        ns = do_gather_ns(b, ctx=runtime_ctx)

        assert ns["node_visited"] is True
        assert ns["node_num_visits"] == 2
        assert ns["node_steps_since"] == 0
        assert ns["node_completed"] is True
        assert ns["is_first_visit"] is False

    def test_arbitrary_visit_queries_share_stable_reference_resolution(self) -> None:
        g = Graph()
        scene = _node(g, label="scene")
        a = _node(g, label="a")
        b = _node(g, label="b")
        scene.add_child(b)
        runtime_ctx = SimpleNamespace(
            graph=g,
            cursor=b,
            selected_edge=None,
            get_meta=lambda: {
                "cursor_history": [a.uid, b.uid, a.uid, b.uid, b.uid]
            },
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
        )

        ns = do_gather_ns(b, ctx=runtime_ctx)

        for ref in (b, b.uid, "scene.b", "b"):
            assert ns["visited"](ref) is True
            assert ns["visit_count"](ref) == 3
            assert ns["steps_since_visit"](ref) == 0
        assert ns["visit_count"]("a") == 2
        assert ns["steps_since_visit"]("a") == 2
        assert Predicate(
            expr='visit_count("a") == 2 and steps_since_visit("a") == 2'
        )(ns)

        for ref in ("unknown", uuid4()):
            assert ns["visited"](ref) is False
            assert ns["visit_count"](ref) == 0
            assert ns["steps_since_visit"](ref) == -1

    def test_history_answers_what_a_key_would_restate(self) -> None:
        # Where the reader has been is the record; a condition reads it with a
        # Selector instead of an effect writing a key as each visit happens.
        g = Graph()
        menu = _node(g, label="menu")
        salon = _node(g, label="salon", tags={"royalist"})
        club = _node(g, label="club", tags={"jacobin"})
        runtime_ctx = SimpleNamespace(
            graph=g,
            cursor=menu,
            selected_edge=None,
            get_meta=lambda: {"cursor_history": [
                menu.uid, salon.uid, menu.uid, club.uid, menu.uid, salon.uid, menu.uid,
            ]},
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
        )

        ns = do_gather_ns(menu, ctx=runtime_ctx)

        # One entry per visit, oldest first, ending where the reader stands.
        assert ns["history"]() == [menu, salon, menu, club, menu, salon, menu]
        assert ns["history"](has_tags={"royalist"}) == [salon, salon]
        # Which came last, and how often: the same record read two ways.
        assert Predicate(expr='history(label="menu")[-1] is cursor')(ns)
        assert Predicate(expr='history()[-2].has_tags("royalist")')(ns)
        assert Predicate(
            expr='len(history(has_tags={"royalist"})) > len(history(has_tags={"jacobin"}))'
        )(ns)
        assert ns["history"](has_tags={"girondin"}) == []

    def test_gather_ns_defaults_visit_stats_without_history(self, ctx) -> None:
        g = Graph()
        node = _node(g, label="n")

        ns = do_gather_ns(node, ctx=ctx)

        assert ns["node_visited"] is False
        assert ns["node_num_visits"] == 0
        assert ns["node_steps_since"] == -1
        assert ns["node_completed"] is False
        assert ns["is_first_visit"] is False
        assert ns["history"]() == []


# ============================================================================
# Validate: validate_successor_exists
# ============================================================================


class TestValidateSuccessorExists:
    def test_edge_with_successor_passes(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        edge = _edge(g, predecessor_id=a.uid, successor_id=b.uid)
        result = sh.validate_successor_exists(caller=edge, ctx=None)
        assert result is True

    def test_anonymous_edge_passes(self) -> None:
        g = Graph()
        b = _node(g, label="b")
        edge = AnonymousEdge(successor=b)
        result = sh.validate_successor_exists(caller=edge, ctx=None)
        assert result is True

    def test_edge_with_unavailable_successor_fails(self, ctx) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b", availability=[Predicate(expr="False")])
        edge = _edge(g, predecessor_id=a.uid, successor_id=b.uid)
        result = sh.validate_successor_exists(caller=edge, ctx=ctx)
        assert result is False

    def test_fires_through_do_validate(self, ctx) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        edge = _edge(g, predecessor_id=a.uid, successor_id=b.uid)
        assert do_validate(edge, ctx=ctx) is True


# ============================================================================
# Prereqs: descend_into_container
# ============================================================================


class TestDescendIntoContainer:
    def test_container_returns_enter_edge(self) -> None:
        g = Graph()
        container = _node(g, label="scene")
        entry = _node(g, label="entry")
        container.add_child(entry)
        container.source_id = entry.uid

        result = sh.descend_into_container(caller=container, ctx=None)
        assert isinstance(result, AnonymousEdge)
        assert result.successor is entry

    def test_leaf_returns_none(self) -> None:
        g = Graph()
        leaf = _node(g, label="leaf")
        result = sh.descend_into_container(caller=leaf, ctx=None)
        assert result is None

    def test_fires_through_do_prereqs(self, ctx) -> None:
        g = Graph()
        container = _node(g, label="scene")
        entry = _node(g, label="entry")
        container.add_child(entry)
        container.source_id = entry.uid

        result = do_prereqs(container, ctx=ctx)
        assert isinstance(result, AnonymousEdge)
        assert result.successor is entry


# ============================================================================
# Prereqs: follow_triggered_prereqs
# ============================================================================


class TestFollowTriggeredPrereqs:
    def test_prereq_triggered_edge_returned(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid,
            trigger_phase=ResolutionPhase.PREREQS,
        )
        result = sh.follow_triggered_prereqs(caller=a, ctx=None)
        assert result is not None
        assert result.successor is b

    def test_no_triggered_edges_returns_none(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid)
        result = sh.follow_triggered_prereqs(caller=a, ctx=None)
        assert result is None

    def test_postreq_triggered_not_returned(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid,
            trigger_phase=ResolutionPhase.POSTREQS,
        )
        result = sh.follow_triggered_prereqs(caller=a, ctx=None)
        assert result is None

    def test_unavailable_prereq_triggered_edge_not_returned(self, ctx) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b", availability=[Predicate(expr="False")])
        _edge(
            g,
            predecessor_id=a.uid,
            successor_id=b.uid,
            trigger_phase=ResolutionPhase.PREREQS,
        )
        result = sh.follow_triggered_prereqs(caller=a, ctx=ctx)
        assert result is None

    def test_prereq_edge_to_a_target_that_cannot_be_entered_not_returned(self) -> None:
        g, a, c = _first_target_unviable(ResolutionPhase.PREREQS)
        result = sh.follow_triggered_prereqs(caller=a, ctx=PhaseCtx(graph=g, cursor_id=a.uid))
        assert result is not None
        assert result.successor is c


# ============================================================================
# Update: mark_visited
# ============================================================================


class TestMarkVisited:
    def test_apply_selected_edge_effects_to_arrival_namespace(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        edge = _edge(
            g,
            predecessor_id=a.uid,
            successor_id=b.uid,
            effects=[Effect(expr="door_locked = False")],
        )
        node_ns = {"door_locked": True}
        effect_ctx = SimpleNamespace(
            selected_edge=edge,
            get_ns=lambda _caller: node_ns,
        )

        sh.apply_selected_edge_effects(caller=b, ctx=effect_ctx)

        assert node_ns["door_locked"] is False

    def test_selected_edge_effect_can_mutate_predecessor_via_shortcut(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        a.locals = {"door_locked": True}
        b = _node(g, label="b")
        b.locals = {"entered_from": ""}
        edge = _edge(
            g,
            predecessor_id=a.uid,
            successor_id=b.uid,
            effects=[
                Effect(expr="_p.locals['door_locked'] = False"),
                Effect(expr="entered_from = _p.label"),
            ],
        )
        effect_ctx = SimpleNamespace(
            graph=g,
            cursor=b,
            selected_edge=edge,
            get_authorities=lambda: [vm_dispatch],
            get_inline_behaviors=lambda: [],
            get_meta=lambda: {"cursor_history": [a.uid, b.uid]},
            get_ns=lambda node: do_gather_ns(node, ctx=effect_ctx),
        )

        sh.apply_selected_edge_effects(caller=b, ctx=effect_ctx)

        assert a.locals["door_locked"] is False
        assert b.locals["entered_from"] == "a"

    def test_apply_runtime_effects(self, ctx) -> None:
        g = Graph()
        node = _node(g, label="n", effects=[Effect(expr="score = score + 1")])
        node.locals = {"score": 1}
        effect_ctx = SimpleNamespace(get_ns=lambda _caller: node.locals)
        sh.apply_runtime_effects(caller=node, ctx=effect_ctx)
        assert node.locals["score"] == 2

    def test_sets_visited_flag(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        node.locals = {}
        sh.mark_visited(caller=node, ctx=None)
        assert node.locals["_visited"] is True
        assert node.locals["_visit_count"] == 1

    def test_increments_on_repeat(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        node.locals = {}
        sh.mark_visited(caller=node, ctx=None)
        sh.mark_visited(caller=node, ctx=None)
        assert node.locals["_visit_count"] == 2

    def test_initializes_none_locals(self) -> None:
        g = Graph()
        node = _node(g, label="n")
        node.locals = None
        sh.mark_visited(caller=node, ctx=None)
        assert node.locals["_visited"] is True

    def test_fires_through_do_update(self, ctx) -> None:
        g = Graph()
        node = _node(g, label="n")
        node.locals = {}
        do_update(node, ctx=ctx)
        assert node.locals["_visited"] is True


# ============================================================================
# Postreqs: follow_triggered_postreqs
# ============================================================================


class TestFollowTriggeredPostreqs:
    def test_postreq_triggered_edge_returned(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid,
            trigger_phase=ResolutionPhase.POSTREQS,
        )
        result = sh.follow_triggered_postreqs(caller=a, ctx=None)
        assert result is not None
        assert result.successor is b

    def test_prereq_triggered_not_returned(self) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b")
        _edge(g, predecessor_id=a.uid, successor_id=b.uid,
            trigger_phase=ResolutionPhase.PREREQS,
        )
        result = sh.follow_triggered_postreqs(caller=a, ctx=None)
        assert result is None

    def test_unavailable_postreq_triggered_edge_not_returned(self, ctx) -> None:
        g = Graph()
        a = _node(g, label="a")
        b = _node(g, label="b", availability=[Predicate(expr="False")])
        _edge(
            g,
            predecessor_id=a.uid,
            successor_id=b.uid,
            trigger_phase=ResolutionPhase.POSTREQS,
        )
        result = sh.follow_triggered_postreqs(caller=a, ctx=ctx)
        assert result is None

    def test_postreq_edge_to_a_target_that_cannot_be_entered_not_returned(self) -> None:
        g, a, c = _first_target_unviable(ResolutionPhase.POSTREQS)
        result = sh.follow_triggered_postreqs(caller=a, ctx=PhaseCtx(graph=g, cursor_id=a.uid))
        assert result is not None
        assert result.successor is c

    def test_postreq_target_is_judged_from_its_own_scope(self) -> None:
        # The gate's companion comes from a template admitted only inside
        # `castle`. Judged from the source cursor in `village`, the gate would
        # look unviable; PLANNING provisions it from the gate's own context,
        # where it is viable, and the guard must agree.
        class ScopedFactory(GraphFactory):
            pass

        ScopedFactory.clear_instances()
        try:
            templates = TemplateRegistry(label="castle_templates")
            templates.add(EntityTemplate(
                label="castle.gatehouse",
                payload=TraversableNode(label="gatehouse"),
                admission_scope="castle.*",
            ))
            g = Graph()
            g.bind_factory(ScopedFactory(label="scoped_factory", templates=templates))
            village = _node(g, label="village")
            castle = _node(g, label="castle")
            gate = _node(g, label="gate")
            fallback = _node(g, label="fallback")
            castle.add_child(gate)
            g.add(Dependency(predecessor_id=gate.uid, label="companion", requirement=Requirement(
                has_kind=TraversableNode, has_identifier="gatehouse",
                authored_path="gatehouse", is_qualified=False,
            )))
            for target in (gate, fallback):
                _edge(g, predecessor_id=village.uid, successor_id=target.uid,
                      trigger_phase=ResolutionPhase.POSTREQS)

            result = sh.follow_triggered_postreqs(
                caller=village, ctx=PhaseCtx(graph=g, cursor_id=village.uid))
            assert result is not None
            assert result.successor is gate
        finally:
            ScopedFactory.clear_instances()

