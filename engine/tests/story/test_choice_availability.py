"""Choice availability and blocker-diagnostics contract tests for story.

Covers the full availability decision surface visible to the renderer:

- Predicate-guarded choices (simple and compound expressions)
- Dependency-blocked choices (hard and soft; resolved and unresolved)
- Concept gating via Role/Setting satisfaction state
- ``_choice_unavailable_reason`` reason-code taxonomy
- ``_choice_blockers`` structured diagnostic output
- Available vs. unavailable coexistence in the same menu

The tests operate at the fragment level (``render_block_choices``) and
through the composed journal (``do_journal``) so both call-paths are exercised.

See Also
--------
- ``tangl.story.system_handlers`` – ``_choice_unavailable_reason``, ``_choice_blockers``
- ``tangl.vm`` – ``Requirement``, ``Dependency``
- ``tangl.core.runtime_op`` – ``Predicate``
- ``tangl.story.concepts`` – ``Role``, ``Setting``
"""

from __future__ import annotations

import pytest

from tangl.core import BehaviorRegistry, EntityTemplate, Graph, Selector, TemplateRegistry
from tangl.core.runtime_op import Predicate
from tangl.presentation.intent import Blocker
from tangl.story.concepts import Actor, Location, Role, Setting
from tangl.story.episode import Action, Block, Scene
from tangl.story.fragments import ChoiceFragment, ContentFragment
from tangl.story.story_graph import StoryGraph
from tangl.story.system_handlers import render_block_choices
from tangl.vm import Dependency, Requirement
from tangl.vm.dispatch import do_journal
from tangl.vm.runtime.frame import PhaseCtx

import tangl.story  # noqa: F401 – register story handlers


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _simple_ctx(ns: dict | None = None) -> PhaseCtx:
    """Use the real context so display children inherit namespace contributions."""
    authority = BehaviorRegistry()

    @authority.register(task="gather_ns")
    def gather(**_kw):
        return dict(ns or {})

    return PhaseCtx(graph=Graph(), cursor_id=None, local_authorities=[authority])


def _full_ctx(graph: StoryGraph, cursor: Block, ns: dict | None = None):
    from tangl.vm.runtime.frame import PhaseCtx
    ctx = PhaseCtx(graph=graph, cursor_id=cursor.uid)
    ctx._ns_cache[cursor.uid] = ns or {}
    return ctx


def _graph_with_choice(
    *,
    guard_expr: str | None = None,
    dependency: Requirement | None = None,
) -> tuple[Graph, Block, Block, Action]:
    """Return (graph, start, end, action) with optional guard/dependency on end."""
    graph = Graph()
    start = Block(label="start", content="Crossroads")
    end = Block(label="end", content="Destination")
    graph.add(start)
    graph.add(end)

    if guard_expr is not None:
        end.availability = [Predicate(expr=guard_expr)]

    action = Action(predecessor_id=start.uid, successor_id=end.uid, text="Go")
    graph.add(action)

    if dependency is not None:
        dep = Dependency(predecessor_id=end.uid, requirement=dependency)
        graph.add(dep)

    return graph, start, end, action


# ---------------------------------------------------------------------------
# Available choices
# ---------------------------------------------------------------------------

class TestAvailableChoices:
    def test_unconditional_choice_is_available(self) -> None:
        graph, start, _end, _action = _graph_with_choice()
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and len(fragments) == 1
        assert fragments[0].available is True
        assert fragments[0].unavailable_reason is None
        assert fragments[0].blockers is None

    def test_satisfied_predicate_makes_choice_available(self) -> None:
        graph, start, _end, _action = _graph_with_choice(guard_expr="gold > 3")
        ctx = _simple_ctx({"gold": 5})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is True

    def test_satisfied_action_predicate_makes_choice_available(self) -> None:
        _graph, start, _end, action = _graph_with_choice()
        action.availability = [Predicate(expr="'key' in player_inv")]
        ctx = _simple_ctx({"player_inv": {"key"}})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is True

    def test_choice_text_is_forwarded(self) -> None:
        graph, start, _end, _action = _graph_with_choice()
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].text == "Go"

    def test_action_with_accepts_and_ui_hints_forwarded(self) -> None:
        graph = Graph()
        start = Block(label="start")
        end = Block(label="end")
        graph.add(start)
        graph.add(end)
        action = Action(
            predecessor_id=start.uid,
            successor_id=end.uid,
            text="Pick",
            accepts={"kind": "text", "validators": [{"kind": "enum", "values": ["a", "b"]}]},
            ui_hints={
                "source_kind": "radio",
                "cost_previews": [
                    {"ledger_key": "time", "delta": -1, "unit": "minute"},
                ],
            },
        )
        graph.add(action)
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments
        assert fragments[0].accepts is not None
        assert fragments[0].accepts.kind == "text"
        assert fragments[0].accepts.validators[0].values == ["a", "b"]
        assert fragments[0].ui_hints is not None
        assert fragments[0].ui_hints.source_kind == "radio"
        assert fragments[0].ui_hints.cost_previews[0].ledger_key == "time"
        assert fragments[0].ui_hints.cost_previews[0].delta == -1

    def test_authored_blocker_is_forwarded_and_templated_when_locked(self) -> None:
        _graph, start, _end, action = _graph_with_choice(guard_expr="False")
        action.blockers = [
            Blocker(
                code="needs_key",
                message="{key_name} is required.",
                refs=["piece-key"],
            )
        ]
        ctx = _simple_ctx({"key_name": "The brass key"})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].blockers is not None
        blocker = fragments[0].blockers[0]
        assert blocker.code == "needs_key"
        assert blocker.message == "The brass key is required."
        assert blocker.refs == ["piece-key"]


# ---------------------------------------------------------------------------
# Predicate-guarded (guard_failed_or_unavailable)
# ---------------------------------------------------------------------------

class TestPredicateGating:
    def test_failing_predicate_marks_choice_unavailable(self) -> None:
        graph, start, _end, _action = _graph_with_choice(guard_expr="gold > 10")
        ctx = _simple_ctx({"gold": 2})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is False

    def test_failing_action_predicate_marks_choice_unavailable(self) -> None:
        _graph, start, _end, action = _graph_with_choice()
        action.availability = [Predicate(expr="'key' in player_inv")]
        ctx = _simple_ctx({"player_inv": set()})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is False
        assert fragments[0].unavailable_reason == "guard_failed_or_unavailable"

    def test_failing_predicate_reason_code(self) -> None:
        graph, start, _end, _action = _graph_with_choice(guard_expr="has_key")
        ctx = _simple_ctx({"has_key": False})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].unavailable_reason == "guard_failed_or_unavailable"

    def test_authored_blocker_names_the_reason_as_well_as_the_message(self) -> None:
        """One refusal, one vocabulary.

        A world that writes its own blocker is saying why the guard failed. If
        the reason code stayed generic beside it, the fragment would carry two
        different accounts of one refusal, and a client keying on the code
        would still show `guard_failed_or_unavailable` to a reader.
        """

        _graph, start, _end, action = _graph_with_choice(guard_expr="False")
        action.blockers = [
            Blocker(code="not_holding", message="You have nothing like it to offer.")
        ]
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is False
        assert fragments[0].unavailable_reason == "not_holding"
        assert fragments[0].blockers[0].message == "You have nothing like it to offer."

    def test_the_reported_code_belongs_to_the_message_a_reader_sees(self) -> None:
        """One refusal, one blocker speaking for it.

        A client scans for the first blocker that replaces the choice text, so
        taking `blockers[0]` for the code let a choice report `closed` while
        showing the sentence belonging to `not_holding`.
        """

        _graph, start, _end, action = _graph_with_choice(guard_expr="False")
        action.blockers = [
            Blocker(code="closed", message="The stall is shut."),
            Blocker(
                code="not_holding",
                message="You have nothing like it to offer.",
                replaces_text=True,
            ),
        ]
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        shown = next(
            blocker for blocker in fragments[0].blockers if blocker.replaces_text
        )
        assert fragments[0].unavailable_reason == shown.code == "not_holding"

    def test_a_structural_failure_outranks_an_authored_one(self) -> None:
        """A world cannot speak for a dependency it does not own.

        Authored blockers used to be returned ahead of every structural check
        while the reason code checked structure first, so a choice could
        report `missing_dependency` and explain something else.
        """

        _graph, start, _end, action = _graph_with_choice()
        action.set_successor(None)
        action.blockers = [Blocker(code="authored", message="Authored explanation.")]
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments[0].available is False
        assert fragments[0].unavailable_reason == "missing_successor"
        assert [blocker.code for blocker in fragments[0].blockers] == [
            "missing_successor"
        ]

    def test_failing_predicate_emits_portable_blocker(self) -> None:
        _graph, start, _end, _action = _graph_with_choice(guard_expr="False")
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].blockers is not None
        assert fragments[0].blockers[0].model_dump(exclude_none=True) == {
            "code": "guard_failed_or_unavailable",
            "message": "Requirements are not met.",
            "refs": [],
            "replaces_text": False,
        }

    def test_compound_and_predicate_fails_when_any_term_false(self) -> None:
        graph, start, _end, _action = _graph_with_choice(guard_expr="gold > 3 and has_key")
        ctx = _simple_ctx({"gold": 5, "has_key": False})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is False

    def test_compound_or_predicate_passes_when_any_term_true(self) -> None:
        graph, start, _end, _action = _graph_with_choice(guard_expr="gold > 3 or has_key")
        ctx = _simple_ctx({"gold": 5, "has_key": False})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is True

    def test_successor_predicate_can_use_generic_visit_stats(self) -> None:
        graph, start, _end, _action = _graph_with_choice(guard_expr="node_num_visits > 1")
        ctx = PhaseCtx(
            graph=graph,
            cursor_id=start.uid,
            meta={"cursor_history": [start.uid, _end.uid, _end.uid]},
        )

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is True


# ---------------------------------------------------------------------------
# Missing successor
# ---------------------------------------------------------------------------

class TestMissingSuccessor:
    def test_dangling_action_reason_is_missing_successor(self) -> None:
        graph = Graph()
        start = Block(label="start")
        graph.add(start)
        graph.add(Action(predecessor_id=start.uid, text="Broken"))  # no successor
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is False
        assert fragments[0].unavailable_reason == "missing_successor"
        assert fragments[0].blockers is not None
        assert fragments[0].blockers[0].code == "missing_successor"
        assert fragments[0].blockers[0].message == "No destination is currently available."

    def test_unresolved_successor_is_available_when_preview_is_viable(self) -> None:
        graph = StoryGraph(label="preview_story")
        start = Block(label="start")
        graph.add(start)
        action = Action(predecessor_id=start.uid, text="Provisioned")
        graph.add(action)
        graph.add(
            Dependency(
                predecessor_id=action.uid,
                label="destination",
                requirement=Requirement(
                    has_kind=Block,
                    has_identifier="end",
                    authored_path="end",
                    is_qualified=False,
                    hard_requirement=True,
                ),
            )
        )

        templates = TemplateRegistry(label="preview_templates")
        EntityTemplate(
            label="end",
            payload=Block(label="end"),
            registry=templates,
        )
        graph.factory = templates

        ctx = _full_ctx(graph, start)
        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is True
        assert fragments[0].unavailable_reason is None


# ---------------------------------------------------------------------------
# Dependency-blocked (missing_dependency)
# ---------------------------------------------------------------------------

class TestDependencyGating:
    def test_unresolved_hard_dependency_blocks_choice(self) -> None:
        req = Requirement(has_label="key", hard_requirement=True)
        req.resolution_reason = "no_offers"
        req.resolution_meta = {"alternatives": []}
        graph, start, _end, _action = _graph_with_choice(dependency=req)
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is False
        assert fragments[0].unavailable_reason == "missing_dependency"

    def test_dependency_blocker_projects_portable_fields(self) -> None:
        req = Requirement(has_label="key", hard_requirement=True)
        req.resolution_reason = "no_offers"
        req.resolution_meta = {"tried": ["template_provisioner"]}
        graph, start, _end, _action = _graph_with_choice(dependency=req)
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments
        assert fragments[0].blockers is not None
        assert fragments[0].blockers[0].model_dump(exclude_none=True) == {
            "code": "no_offers",
            "message": "No matching option is currently available.",
            "refs": [],
            "replaces_text": False,
        }

    def test_satisfied_dependency_does_not_block(self) -> None:
        req = Requirement(has_label="key", hard_requirement=True)
        # No resolution_reason set → dependency is not in the unsatisfied set
        graph, start, end, _action = _graph_with_choice()
        # Wire a satisfied dep directly
        dep = Dependency(predecessor_id=end.uid, requirement=req)
        graph.add(dep)
        dep.requirement.provider_id = end.uid  # mark as resolved without setter mutation
        ctx = _simple_ctx()

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is True


# ---------------------------------------------------------------------------
# Concept gating via Role/Setting namespace
# ---------------------------------------------------------------------------

class TestConceptGating:
    """Choices guarded on Role/Setting namespace values."""

    def _guarded_graph(self, guard_expr: str) -> tuple[StoryGraph, Block, Block, Actor]:
        graph = StoryGraph(label="concept_story")
        scene = Scene(label="scene")
        start = Block(label="start", content="Hello {host_name}")
        end = Block(label="end", availability=[Predicate(expr=guard_expr)])
        actor = Actor(label="guard", name="Joe")

        graph.add(scene)
        graph.add(start)
        graph.add(end)
        graph.add(actor)
        scene.add_child(start)
        scene.add_child(end)

        role = Role(
            label="host",
            predecessor_id=scene.uid,
            requirement=Requirement(has_kind=Actor, hard_requirement=False),
        )
        graph.add(role)
        role.set_provider(actor)

        graph.add(Action(predecessor_id=start.uid, successor_id=end.uid, text="Greet host"))
        return graph, start, end, actor

    def test_choice_available_when_role_satisfies_guard(self) -> None:
        graph, start, _end, actor = self._guarded_graph("'host' in roles")
        ctx = _full_ctx(graph, start)

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and fragments[0].available is True

    def test_choice_unavailable_when_guard_references_missing_role(self) -> None:
        graph, start, _end, _actor = self._guarded_graph("'wizard' in roles")
        ctx = _full_ctx(graph, start)

        fragments = render_block_choices(caller=start, ctx=ctx)

        # roles namespace won't have 'wizard', so the guard fails
        assert fragments and fragments[0].available is False


# ---------------------------------------------------------------------------
# Mixed: available and unavailable in the same menu
# ---------------------------------------------------------------------------

class TestMixedMenu:
    def test_available_and_unavailable_choices_coexist(self) -> None:
        graph = Graph()
        start = Block(label="start")
        open_dest = Block(label="open_dest")
        locked_dest = Block(label="locked_dest", availability=[Predicate(expr="has_key")])
        graph.add(start)
        graph.add(open_dest)
        graph.add(locked_dest)
        graph.add(Action(predecessor_id=start.uid, successor_id=open_dest.uid, text="Open door"))
        graph.add(Action(predecessor_id=start.uid, successor_id=locked_dest.uid, text="Secret door"))
        ctx = _simple_ctx({"has_key": False})

        fragments = render_block_choices(caller=start, ctx=ctx)

        assert fragments and len(fragments) == 2
        available = [f for f in fragments if f.available]
        unavailable = [f for f in fragments if not f.available]
        assert len(available) == 1
        assert len(unavailable) == 1
        assert available[0].text == "Open door"
        assert unavailable[0].text == "Secret door"

    def test_journal_includes_all_choice_fragments(self) -> None:
        graph = StoryGraph()
        start = Block(label="start", content="Choose")
        a = Block(label="a")
        b = Block(label="b", availability=[Predicate(expr="False")])
        graph.add(start)
        graph.add(a)
        graph.add(b)
        graph.add(Action(predecessor_id=start.uid, successor_id=a.uid, text="Go A"))
        graph.add(Action(predecessor_id=start.uid, successor_id=b.uid, text="Go B"))
        ctx = PhaseCtx(graph=graph, cursor_id=start.uid)

        all_fragments = do_journal(start, ctx=ctx)

        choices = [f for f in all_fragments if isinstance(f, ChoiceFragment)]
        assert len(choices) == 2
        assert sum(1 for c in choices if c.available) == 1
        assert sum(1 for c in choices if not c.available) == 1
