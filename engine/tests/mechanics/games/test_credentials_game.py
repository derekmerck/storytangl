"""Tests for the credential checkpoint-shift mechanic."""

from __future__ import annotations

from typing import Literal

import pytest

from tangl.core import Graph
from tangl.journal.fragments import ContentFragment, PieceFragment
from tangl.mechanics.credentials import (
    CREDENTIAL_ID_SLOT,
    CREDENTIAL_UNPRESENTED_SLOT,
    CredentialComponent,
    FailureMode,
    RestrictionLevel,
    Restrictions,
    materialize_packet,
)
from tangl.mechanics.games import (
    CredentialStatus,
    CredentialToken,
    GameResult,
    HasGame,
    Indication,
    Region,
)
from tangl.mechanics.games.credentials_factory import build_valid, degrade
from tangl.mechanics.games.credentials_game import (
    CredentialPresentationProfile,
    CredentialDisposition,
    CredentialsGame,
    CredentialsGameHandler,
    Finding,
    FindingKey,
    derive_disposition,
)
from engine.tests.mechanics.games.credentials_helpers import make_credential_case as CredentialCase
from tangl.mechanics.games.handlers import inject_game_context
from tangl.mechanics.games.handlers import project_game_moves
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.story import Action, Block
from tangl.vm import Frame, Ledger, TraversableEdge as ChoiceEdge
from tangl.vm.runtime.frame import PhaseCtx


def _two_case_roster(owner: object | None = None) -> list[CredentialCase]:
    """A deny-then-pass shift, with case 0 carrying an extra 'baggage' document."""

    return [
        CredentialCase(
            owner=owner,
            candidate_name="Edda Marrow",
            presented_documents={
                "passport": "A worn passport with a blurred seal.",
                "travel permit": "A permit stamped for this week.",
                "baggage": "A lacquered case with a stubborn clasp.",
            },
            hidden_facts={"passport": "The seal impression is wrong for this border."},
            packet_hidden_facts={
                "packet consistency": "The documents do not satisfy the rules.",
            },
            correct_disposition=CredentialDisposition.DENY,
        ),
        CredentialCase(
            owner=owner,
            candidate_name="Tomas Vey",
            presented_documents={
                "passport": "A crisp passport, seal sharp and current.",
                "travel permit": "A permit stamped for this very week.",
            },
            hidden_facts={},
            packet_hidden_facts={},
            correct_disposition=CredentialDisposition.PASS,
        ),
    ]


def _ready_game(**overrides) -> tuple[CredentialsGame, CredentialsGameHandler]:
    game = CredentialsGame(roster=_two_case_roster(), **overrides)
    handler = CredentialsGameHandler()
    handler.setup(game)
    return game, handler


class CredentialsBlock(HasGame, Block):
    """Test block embedding the credential shift."""

    _game_class = CredentialsGame
    _game_handler_class = CredentialsGameHandler


def test_document_selector_restores_and_resolves_json_piece_input_before_update() -> None:
    graph = Graph()
    host = graph.add_node(kind=CredentialsBlock)
    host.game_state = CredentialsGame(roster=_two_case_roster(host))
    host.game_handler.setup(host.game)
    moves = project_game_moves(host, ctx=PhaseCtx(graph=graph, cursor_id=host.uid))
    edge = next(edge for edge in moves if edge.accepts.kind == "pieces")
    restored = Graph.structure(Json.deserialize(Json.serialize(graph.unstructure())))
    restored_host = restored.get(host.uid)
    restored_edge = restored.get(edge.uid)
    frame = Frame(graph=restored, cursor=restored_host)
    before = Json.serialize(restored.unstructure())
    with pytest.raises(ValueError):
        frame.resolve_choice(restored_edge, choice_payload={"piece_ids": ["not-a-document"]})
    assert Json.serialize(restored.unstructure()) == before
    frame.resolve_choice(restored_edge, choice_payload={"piece_ids": ["0:passport"]})
    assert restored_host.game.history[-1].player_move.kind == "inspect"
    assert restored_host.game.history[-1].player_move.target == "passport"
    assert restored_host.game.discovered_findings


def test_presentation_requires_text_for_every_invalid_status() -> None:
    with pytest.raises(ValueError, match="status_text must define every invalid credential status"):
        CredentialPresentationProfile(
            status_text={CredentialStatus.MISSING_SEAL: "The seal is missing."}
        )


class TestCredentialsCore:
    """Core shift behavior without the VM."""

    @staticmethod
    def _missing_id_game(
        response: Literal["comply", "refuse"],
    ) -> tuple[CredentialsGame, CredentialsGameHandler, CredentialComponent]:
        restrictions = Restrictions.from_map(
            {Region.LOCAL: {Indication.TRAVEL: RestrictionLevel.WITH_ID}}
        )
        case = build_valid(
            Region.LOCAL,
            Indication.TRAVEL,
            restrictions,
            candidate_name="Mara",
        )
        native_id = case.packet_manager.get_slot(CREDENTIAL_ID_SLOT)[0]
        degrade(case, [FailureMode.MISSING_ID])
        case.id_request_response = response
        game = CredentialsGame(roster=[case], restriction_map=restrictions)
        handler = CredentialsGameHandler()
        handler.setup(game)
        return game, handler, native_id

    def test_request_id_compliance_restores_the_native_component(self) -> None:
        game, handler, native_id = self._missing_id_game("comply")

        first_moves = handler.get_available_moves(game)
        assert handler.get_available_moves(game) == first_moves
        assert [move.kind for move in first_moves].count("request_id") == 1
        assert game.active_case.packet_manager.get_slot(
            CREDENTIAL_UNPRESENTED_SLOT
        ) == [native_id]
        assert (
            derive_disposition(game.active_case.packet_manager, game.restriction_map)
            is CredentialDisposition.DENY
        )

        handler.receive_move(game, ("request_id", ""))

        assert game.active_case.packet_manager.get_slot(CREDENTIAL_ID_SLOT) == [
            native_id
        ]
        assert not game.active_case.packet_manager.get_slot(CREDENTIAL_UNPRESENTED_SLOT)
        assert game.finding_status[FindingKey.ID] == Finding.CLEARED
        assert game.last_round is not None
        assert game.last_round.notes["outcome"] == "id_request_complied"
        assert game.last_round.notes["component_id"] == str(native_id.uid)
        assert (
            derive_disposition(game.active_case.packet_manager, game.restriction_map)
            is CredentialDisposition.PASS
        )
        assert not any(
            move.kind == "request_id" for move in handler.get_available_moves(game)
        )
        assert any(move.kind == "decide" for move in handler.get_available_moves(game))

    def test_request_id_refusal_keeps_the_native_component_unpresented(self) -> None:
        game, handler, native_id = self._missing_id_game("refuse")

        first_moves = handler.get_available_moves(game)
        assert handler.get_available_moves(game) == first_moves
        assert [move.kind for move in first_moves].count("request_id") == 1

        handler.receive_move(game, ("request_id", ""))

        assert not game.active_case.packet_manager.get_slot(CREDENTIAL_ID_SLOT)
        assert game.active_case.packet_manager.get_slot(
            CREDENTIAL_UNPRESENTED_SLOT
        ) == [native_id]
        assert game.finding_status[FindingKey.ID] == Finding.REFUSED
        assert game.last_round is not None
        assert game.last_round.notes["outcome"] == "id_request_refused"
        assert (
            derive_disposition(game.active_case.packet_manager, game.restriction_map)
            is CredentialDisposition.DENY
        )
        assert not any(
            move.kind == "request_id" for move in handler.get_available_moves(game)
        )
        assert any(move.kind == "decide" for move in handler.get_available_moves(game))

    def test_id_response_repair_supplies_justification_for_remaining_denial(self) -> None:
        restrictions = Restrictions.from_map(
            {Region.LOCAL: {Indication.TRAVEL: RestrictionLevel.WITH_PERMIT}}
        )
        case = build_valid(Region.LOCAL, Indication.TRAVEL, restrictions)
        degrade(case, [FailureMode.MISSING_ID, FailureMode.MISSING_PERMIT])
        game = CredentialsGame(
            roster=[case],
            restriction_map=restrictions,
            no_evidence_penalty=1,
        )
        handler = CredentialsGameHandler()
        handler.setup(game)

        handler.receive_move(game, ("request_id", ""))
        handler.receive_move(game, ("decide", "deny"))

        assert game.case_results[0].correct is True
        assert game.case_results[0].unjustified is False

    def test_inspect_reveals_hidden_finding(self) -> None:
        game, handler = _ready_game()

        result = handler.receive_move(game, ("inspect", "passport"))

        assert result.name == "CONTINUE"
        assert "passport" in game.discovered_findings

    def test_packet_review_records_packet_finding(self) -> None:
        game, handler = _ready_game()
        handler.receive_move(game, ("inspect", "passport"))

        result = handler.receive_move(game, ("inspect", "packet consistency"))

        assert result.name == "CONTINUE"
        assert "packet consistency" in game.packet_findings

    def test_document_inspection_is_one_piece_selector_move(self) -> None:
        game, handler = _ready_game()

        inspect_moves = [
            move for move in handler.get_provisioned_moves(game) if move.kind == "inspect"
        ]

        assert len(inspect_moves) == 1
        assert handler.get_move_label(game, inspect_moves[0]) == "Inspect a document"
        accepts = handler.get_move_accepts(game, inspect_moves[0])
        assert accepts.kind == "pieces"
        assert accepts.constraints is not None
        assert accepts.constraints.target_zone_ref

    def test_piece_payload_resolves_to_document_inspection(self) -> None:
        game, handler = _ready_game()
        selector = next(
            move for move in handler.get_provisioned_moves(game) if move.kind == "inspect"
        )

        resolved = handler.resolve_selected_move(
            game,
            offered_payload={"move": selector},
            payload={"move": selector, "piece_ids": ["0:passport"]},
        )

        assert resolved.kind == "inspect"
        assert resolved.target == "passport"

    def test_stale_document_piece_payload_is_rejected(self) -> None:
        game, handler = _ready_game()
        selector = next(
            move for move in handler.get_provisioned_moves(game) if move.kind == "inspect"
        )
        handler.receive_move(game, ("inspect", "passport"))

        with pytest.raises(ValueError, match="not inspectable"):
            handler.resolve_selected_move(
                game,
                offered_payload={"move": selector},
                payload={"move": selector, "piece_ids": ["0:passport"]},
            )

    def test_arrest_move_can_be_disabled(self) -> None:
        game, handler = _ready_game(allow_arrest=False)
        handler.receive_move(game, ("inspect", "passport"))

        assert ("decide", "arrest") not in handler.get_available_moves(game)

    def test_correct_disposition_advances_without_terminal(self) -> None:
        game, handler = _ready_game()
        handler.receive_move(game, ("inspect", "passport"))

        result = handler.receive_move(game, ("decide", "deny"))

        assert result.name == "WIN"
        # Game is not over: a second candidate remains.
        assert game.result is GameResult.IN_PROCESS
        assert not game.is_terminal
        assert game.case_index == 1

    def test_advance_resets_only_per_case_state(self) -> None:
        game, handler = _ready_game()
        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("inspect", "packet consistency"))
        handler.receive_move(game, ("decide", "deny"))

        # Per-case working state is wiped for the next candidate...
        assert game.inspected_targets == []
        assert game.revealed_findings == {}
        assert game.inspected_packet_targets == []
        assert game.packet_findings == {}
        assert game.committed_decision is None
        assert game.current_stage == "documents"
        # ...but shift-level state persists.
        assert len(game.case_results) == 1
        assert game.case_results[0].candidate_name == "Edda Marrow"
        assert game.case_results[0].correct is True
        assert game.score == {"player": 1, "opponent": 0}

    def test_full_roster_traversal_wins(self) -> None:
        game, handler = _ready_game()

        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "deny"))
        assert not game.is_terminal  # terminal only after the final case

        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "pass"))

        assert game.shift_complete is True
        assert game.is_terminal
        assert game.result is GameResult.WIN
        assert game.correct_count == 2
        assert [r.correct for r in game.case_results] == [True, True]

    def test_one_wrong_call_fails_shift_under_strict_default(self) -> None:
        game, handler = _ready_game()

        # Wrong call on the first candidate (pass instead of deny).
        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "pass"))
        # Correct call on the second.
        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "pass"))

        assert game.is_terminal
        assert game.result is GameResult.LOSE
        assert game.correct_count == 1

    def test_penalty_threshold_allows_a_miss(self) -> None:
        # Edda should DENY; passing her is one step off (penalty 2). A threshold
        # of 2 tolerates exactly that.
        game, handler = _ready_game(penalty_threshold=2)

        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "pass"))  # wrong (deny expected) -> +2
        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "pass"))  # correct -> +0

        assert game.total_penalty == 2
        assert game.result is GameResult.WIN
        assert game.correct_count == 1

    def test_arrest_when_wrong_is_a_grave_penalty(self) -> None:
        # Arresting Edda (should DENY) is two steps off -> penalty 5, over the
        # strict default threshold of 0.
        game, handler = _ready_game()  # penalty_threshold defaults to 0
        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "arrest"))  # deny expected -> +5

        assert game.case_results[0].penalty == 5
        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "pass"))  # Tomas correct
        assert game.total_penalty == 5
        assert game.result is GameResult.LOSE

    def test_terminal_routing_only_after_final_case(self) -> None:
        game, handler = _ready_game()
        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "deny"))

        # Mid-shift: still in process, awaiting the next candidate.
        assert game.result is GameResult.IN_PROCESS
        assert game.is_ready

    def test_expected_disposition_context_seams(self) -> None:
        game = CredentialsGame(
            roster=[
                CredentialCase(correct_disposition=CredentialDisposition.PASS, blacklist=True),
                CredentialCase(correct_disposition=CredentialDisposition.DENY, whitelist=True),
            ]
        )

        assert game.expected_disposition(game.roster[0]) is CredentialDisposition.ARREST
        assert game.expected_disposition(game.roster[1]) is CredentialDisposition.PASS

    def test_namespace_exposes_shift_progress(self) -> None:
        game, handler = _ready_game()

        opening = game.to_namespace()
        assert opening["credential_roster_size"] == 2
        assert opening["credential_case_number"] == 1
        assert opening["credential_cases_remaining"] == 2
        assert opening["credential_correct_count"] == 0
        assert opening["credential_shift_complete"] is False
        # Correct/incorrect counts come from the base game's player/opponent score
        # (no credentials-specific duplicate of it).
        assert opening["player_score"] == 0
        assert opening["opponent_score"] == 0

        handler.receive_move(game, ("inspect", "passport"))
        handler.receive_move(game, ("decide", "deny"))  # first case is a correct deny

        mid = game.to_namespace()
        assert mid["credential_case_number"] == 2
        assert mid["credential_cases_remaining"] == 1
        assert mid["credential_correct_count"] == 1
        assert mid["player_score"] == 1
        assert mid["credential_candidate_name"] == "Tomas Vey"


class TestCredentialsIntegration:
    """VM and HasGame integration across a full roster."""

    def _actions(self, ledger: Ledger) -> list[Action]:
        return [a for a in ledger.cursor.edges_out() if isinstance(a, Action)]

    def _labels(self, ledger: Ledger) -> set[str]:
        return {a.label for a in self._actions(ledger)}

    def _choose(
        self,
        ledger: Ledger,
        label: str,
        *,
        choice_payload: dict[str, object] | None = None,
    ) -> None:
        action = next(a for a in self._actions(ledger) if a.label == label)
        ledger.resolve_choice(action.uid, choice_payload=choice_payload)

    def _inspect(self, ledger: Ledger, target: str) -> None:
        game = ledger.cursor.game
        self._choose(
            ledger,
            "Inspect a document",
            choice_payload={"piece_ids": [f"{game.case_index}:{target}"]},
        )

    def test_empty_packet_enters_the_response_window_in_live_provisioning(self) -> None:
        restrictions = Restrictions.from_map(
            {Region.LOCAL: {Indication.TRAVEL: RestrictionLevel.WITH_ID}}
        )
        graph = Graph(label="credential_id_response")
        intro = graph.add_node(kind=Block, label="intro")
        victory = graph.add_node(kind=Block, label="victory")
        defeat = graph.add_node(kind=Block, label="defeat")
        block = CredentialsBlock.create_game_block(
            graph=graph,
            game_class=CredentialsGame,
            handler_class=CredentialsGameHandler,
            victory_dest=victory,
            defeat_dest=defeat,
            label="checkpoint",
        )
        case = build_valid(Region.LOCAL, Indication.TRAVEL, restrictions, owner=block)
        degrade(case, [FailureMode.MISSING_ID])
        block.game.roster = [case]
        block.game.restriction_map = restrictions
        block.game_handler.setup(block.game)
        assert block.game.current_stage == "packet"

        ChoiceEdge(
            graph=graph,
            predecessor_id=intro.uid,
            successor_id=block.uid,
            label="Open the gate ledger",
        )
        ledger = Ledger.from_graph(graph=graph, entry_id=intro.uid)
        ledger.resolve_choice(next(edge.uid for edge in intro.edges_out()))

        assert "Request ID" in self._labels(ledger)
        self._choose(ledger, "Request ID")
        assert "Choose pass" in self._labels(ledger)

    def test_walk_full_roster_to_victory(self) -> None:
        graph = Graph(label="credential_shift")
        intro = graph.add_node(kind=Block, label="intro")
        victory = graph.add_node(kind=Block, label="victory")
        defeat = graph.add_node(kind=Block, label="defeat")

        block = CredentialsBlock.create_game_block(
            graph=graph,
            game_class=CredentialsGame,
            handler_class=CredentialsGameHandler,
            victory_dest=victory,
            defeat_dest=defeat,
            label="checkpoint",
        )
        block.game.roster = _two_case_roster(block)
        block.game_handler.setup(block.game)

        intro_to_checkpoint = ChoiceEdge(
            graph=graph,
            predecessor_id=intro.uid,
            successor_id=block.uid,
            label="Open the gate ledger",
        )
        ledger = Ledger.from_graph(graph=graph, entry_id=intro.uid)
        ledger.resolve_choice(intro_to_checkpoint.uid)

        # Candidate 1 (Edda) -> deny.
        self._inspect(ledger, "passport")
        self._choose(ledger, "Choose deny")

        # Stale move cleanup: the desk now shows candidate 2's documents only.
        labels = self._labels(ledger)
        assert "Inspect a document" in labels
        assert "Inspect baggage" not in labels  # belonged to candidate 1
        assert not any(label.startswith("Choose ") for label in labels)  # must inspect first
        assert ledger.cursor_id == block.uid  # still mid-shift

        # Candidate 2 (Tomas) -> pass, completing the shift.
        self._inspect(ledger, "passport")
        self._choose(ledger, "Choose pass")

        assert ledger.cursor_id == victory.uid
        content = " ".join(
            f.content
            for f in ledger.get_journal()
            if isinstance(f.content, str)
        )
        assert "shift complete" in content.lower()

    def test_context_exports_discovered_findings(self) -> None:
        graph = Graph(label="credential_context")
        block = graph.add_node(kind=CredentialsBlock, label="checkpoint")
        block.game.roster = _two_case_roster(block)
        block.game_handler.setup(block.game)
        block.game_handler.receive_move(block.game, ("inspect", "passport"))

        frame = Ledger.from_graph(graph=graph, entry_id=block.uid).get_frame()
        ctx = frame._make_ctx()
        object.__setattr__(ctx, "_frame", frame)

        namespace = inject_game_context(caller=block, ctx=ctx)

        assert namespace["credential_num_findings"] == 1
        assert "passport" in namespace["credential_discovered_findings"]
        assert namespace["credential_stage"] == "packet"
        assert namespace["credential_roster_size"] == 2

    def test_faceted_request_document_uses_existing_has_game_update_path(self) -> None:
        graph = Graph(label="credential_facets")
        intro = graph.add_node(kind=Block, label="intro")
        victory = graph.add_node(kind=Block, label="victory")
        defeat = graph.add_node(kind=Block, label="defeat")
        block = CredentialsBlock.create_game_block(
            graph=graph,
            game_class=CredentialsGame,
            handler_class=CredentialsGameHandler,
            victory_dest=victory,
            defeat_dest=defeat,
            label="checkpoint",
        )
        block.game.roster = [
            CredentialCase(
                packet_manager=materialize_packet(
                    owner=block,
                    region=Region.LOCAL,
                    purpose=Indication.WORK,
                    id_card=CredentialToken(indication=Indication.TRAVEL),
                    credentials=[
                        CredentialToken(
                            indication=Indication.WORK,
                            status=CredentialStatus.MISSING_SEAL,
                            requires_id=True,
                        ),
                    ],
                    possessions=[],
                    label_prefix="Mara",
                ),
            ),
        ]
        block.game_handler.setup(block.game)
        intro_to_checkpoint = ChoiceEdge(
            graph=graph,
            predecessor_id=intro.uid,
            successor_id=block.uid,
            label="Open the gate ledger",
        )
        ledger = Ledger.from_graph(graph=graph, entry_id=intro.uid)
        ledger.resolve_choice(intro_to_checkpoint.uid)

        self._inspect(ledger, "passport")
        actions = self._actions(ledger)
        assert "Request reissue of work permit" in [action.label for action in actions]
        action = next(
            action for action in actions if action.label == "Request reissue of work permit"
        )
        history_size = len(block.game.history)
        ledger.resolve_choice(action.uid)

        assert len(block.game.history) == history_size + 1
        assert block.game.finding_status == {Indication.WORK.value: "cleared"}
        assert type(next(iter(block.game.finding_status))) is str
        assert block.game.time_spent == 3


def test_graph_bound_packet_projects_neutral_bearer_and_id_photo_looks() -> None:
    graph = Graph(label="credential_presence")
    block = graph.add_node(kind=CredentialsBlock, label="checkpoint")
    manager = materialize_packet(
        owner=block,
        region=Region.LOCAL,
        purpose=Indication.TRAVEL,
        id_card=CredentialToken(indication=Indication.TRAVEL),
        credentials=[],
        possessions=[],
        label_prefix="Mara",
    )
    id_card = manager.get_slot(CREDENTIAL_ID_SLOT)[0]
    id_card.subject_id = manager.materialize_subject("Mara:recorded-subject").uid
    block.game.roster = [
        CredentialCase(
            candidate_name="Mara",
            packet_manager=manager,
            presented_documents={"passport": "A passport."},
        ),
    ]
    block.game_handler.setup(block.game)

    ctx = Frame(graph=graph, cursor=block)._make_ctx()
    pieces = [
        fragment
        for fragment in block.game_handler.get_journal_fragments(block.game, ctx=ctx)
        if isinstance(fragment, PieceFragment)
    ]
    candidate = next(piece for piece in pieces if piece.piece_kind == "candidate")
    passport = next(piece for piece in pieces if piece.piece_kind == "id_card")

    assert candidate.properties["look_description"] == ""
    assert candidate.properties["look_media_payload"].media_role == "candidate"
    assert passport.properties["look_description"] == ""
    assert passport.properties["look_media_payload"].media_role == "id_photo"
    assert "mismatch" not in str([candidate.content, passport.content]).lower()


def test_default_roster_packet_matches_its_visible_document_surface() -> None:
    graph = Graph(label="default_credential_journal")
    block = graph.add_node(kind=CredentialsBlock, label="checkpoint")
    block.game_handler.setup(block.game)
    ctx = Frame(graph=graph, cursor=block)._make_ctx()

    fragments = block.game_handler.get_journal_fragments(block.game, ctx=ctx)
    prose = [fragment.content for fragment in fragments if isinstance(fragment, ContentFragment)]
    documents = [
        fragment
        for fragment in fragments
        if isinstance(fragment, PieceFragment) and fragment.piece_kind != "candidate"
    ]

    assert "No documents" not in " ".join(prose)
    assert {fragment.content for fragment in documents} == {
        "A worn passport with a blurred seal.",
        "A permit stamped for this week.",
    }


def test_a_bare_shift_is_built_on_the_graph_when_planning_first_prepares_it() -> None:
    """First-entry PLANNING runs before setup; it builds the demonstration shift."""
    from tangl.mechanics.games.handlers import provision_game_moves

    graph = Graph(label="bare_shift")
    block = graph.add_node(kind=CredentialsBlock, label="checkpoint")
    assert block.game.roster == []

    provision_game_moves(caller=block, ctx=Frame(graph=graph, cursor=block)._make_ctx())

    packet = block.game.active_case.packet_manager
    assert len(block.game.roster) == 2
    assert packet.owner is block
    assert all(graph.get(component.uid) is component for component in packet.all_components())
    assert packet.resolve_subject(packet.bearer_id) is graph.get(packet.bearer_id)
