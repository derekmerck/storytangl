from __future__ import annotations

"""VM phase handlers for game mechanics integration."""

import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid5

from pydantic import TypeAdapter

from tangl.core import Priority, Selector

from tangl.mechanics.games import GamePhase, GameResult, RoundResult
from tangl.story import Action, StoryGraph
from tangl.vm import (
    on_gather_ns,
    on_journal,
    on_provision,
    on_update,
    on_validate,
)

from .has_game import HasGame

if TYPE_CHECKING:
    from tangl.vm import VmPhaseCtx as Context

logger = logging.getLogger(__name__)

_GAME_MOVE_TAGS = ("dynamic", "fanout", "game")


def _game_move_uid(host: HasGame, move: Any) -> UUID:
    """A move offer is one application of the host's move family to one move.

    Maker and receiver are the host; the move itself, in the handler's declared
    schema, is the only move-defining input. Labels and input contracts are
    current terms, not identity.
    """
    key = TypeAdapter(host.game_handler.move_cls).dump_json(move).decode()
    return uuid5(host.uid, f"game_move:{key}")


def project_game_moves(host: HasGame, *, ctx: Context) -> list[Action]:
    """Reconcile the host's move offers with its game's current moves.

    Continuing moves keep their Action (and id) with refreshed terms, new moves
    get an Action, and moves no longer offered are retired. A game that is not
    READY and in play offers nothing.
    """
    handler, game = host.game_handler, host.game
    in_play = game.phase is GamePhase.READY and not game.result.is_terminal
    moves = handler.get_provisioned_moves(game) if in_play else []

    current = {
        edge.uid: edge
        for edge in host.edges_out(Selector(has_kind=Action, has_tags=_GAME_MOVE_TAGS))
    }
    wanted = {_game_move_uid(host, move): move for move in moves}
    if isinstance(host.graph, StoryGraph) and host.graph.frozen_shape and wanted.keys() != current.keys():
        raise ValueError(
            f"Frozen story cannot add or retire game move Actions at {host.get_label()!r}"
        )
    actions: list[Action] = []
    for uid, move in wanted.items():
        label = handler.get_move_label(game, move)
        accepts = handler.get_move_accepts(game, move)
        action = current.pop(uid, None)
        if action is None:
            action = Action(
                uid=uid,
                graph=host.graph,
                predecessor_id=host.uid,
                successor_id=host.uid,
                payload={"move": move},
                tags=set(_GAME_MOVE_TAGS),
                # Lifecycle attribution token; tags remain the cleanup authority.
                ui_hints={"source": "game_self_loop"},
            )
        action.label = action.text = label
        action.accepts = accepts
        actions.append(action)
    for stale in current:
        host.graph.remove(stale, _ctx=ctx)
    return actions


@on_validate(wants_caller_kind=Action, wants_exact_kind=False, priority=Priority.EARLY)
def validate_selected_game_move(*, caller: Action, ctx: Context, **_kw) -> bool:
    """Validate the original offer at the edge, before traversal advances."""
    offered = caller.payload
    host = caller.successor
    if not isinstance(host, HasGame) or not isinstance(offered, dict) or "move" not in offered:
        return True
    if host.game_state is None:
        raise ValueError("Selected game move has no initialized game state")
    host.game_handler.resolve_selected_move(
        host.game, offered_payload=offered, payload=ctx.selected_payload,
    )
    return True


@on_provision(wants_caller_kind=HasGame, wants_exact_kind=False)
def provision_game_moves(*, caller: HasGame, ctx: Context, **_kw) -> None:
    """PLANNING: materialize the challenge frontier and establish move offers.

    A PENDING game may prove and materialize its presentation (for example a
    credentials packet) without initializing its embedded game state.
    """
    if caller.game.phase in (GamePhase.PENDING, GamePhase.READY):
        caller.game_handler.provision_presentation(caller.game, ctx=ctx)
    if caller.game_handler.dynamic_move_projection:
        project_game_moves(caller, ctx=ctx)


@on_update(wants_caller_kind=HasGame, wants_exact_kind=False)
def process_game_move(*, caller: HasGame, ctx: Context, **_kw) -> None:
    """UPDATE: apply the selected move and record round/game outcomes.

    A PENDING game is set up on arrival. The selected Action's offered payload
    is resolved against submitted input and current legality, then applied;
    ``last_round``/``round_result``/``game_result`` land in ``caller.locals``
    for JOURNAL and CONTEXT.

    Move offers are re-projected here because a self-loop's PLANNING precedes
    its UPDATE: the settled response must offer moves from the post-move
    state. Projection is find-and-reuse, so continuing moves keep their ids.
    Whether this shape change can move into PLANNING is #741's open
    disclosure-contract question.
    """
    handler, game = caller.game_handler, caller.game
    if game.phase is GamePhase.PENDING:
        caller.prepare_game(ctx=ctx)
        handler.setup(game)
        ctx.invalidate_namespaces()

    offered = ctx.selected_edge.payload if isinstance(ctx.selected_edge, Action) else None
    if isinstance(offered, dict) and "move" in offered:
        move = handler.resolve_selected_move(
            game, offered_payload=offered, payload=ctx.selected_payload,
        )
        round_result = handler.receive_move(game, move)
        if game.history:
            caller.locals["last_round"] = game.history[-1]
        caller.locals["game_result"] = game.result
        caller.locals["round_result"] = round_result
        logger.debug("Processed move %s at %s → %s", move, caller.get_label(), game.result)
        ctx.invalidate_namespaces()

    if handler.dynamic_move_projection:
        project_game_moves(caller, ctx=ctx)
    if game.phase is GamePhase.TERMINAL:
        caller.project_game_outcomes(ctx=ctx)


@on_journal(wants_caller_kind=HasGame, wants_exact_kind=False)
def generate_game_journal(*, caller: HasGame, ctx: Context, **_kw) -> list[Any]:
    """
    Build journal fragments summarizing the last round.

    Reads ``caller.locals['last_round']`` (stored during UPDATE) and emits
    :class:`~tangl.journal.content.ContentFragment` instances describing the
    player's move, opponent move (when available), round outcome, and current
    score if tracked.

    Returns
    -------
    list[ContentFragment]
        Narrative fragments for the most recent round, or an empty list when no
        round has been recorded in this step.
    """

    from tangl.journal.fragments import ContentFragment

    custom_fragments = caller.game_handler.get_journal_fragments(caller.game, ctx=ctx)
    if custom_fragments is not None:
        logger.debug(
            "Generated %s tailored journal fragments for %s",
            len(custom_fragments),
            caller.get_label(),
        )
        return custom_fragments

    last_round = caller.locals.get("last_round")
    if not last_round:
        logger.debug("No last_round available for journal at %s", caller.get_label())
        return []

    fragments: list[ContentFragment] = []

    fragments.append(
        ContentFragment(content=f"You played {last_round.player_move}.")
    )

    if last_round.opponent_move is not None:
        fragments.append(
            ContentFragment(content=f"Opponent played {last_round.opponent_move}.")
        )

    if last_round.result == RoundResult.WIN:
        fragments.append(ContentFragment(content="You won this round."))
    elif last_round.result == RoundResult.LOSE:
        fragments.append(ContentFragment(content="You lost this round."))
    elif last_round.result == RoundResult.DRAW:
        fragments.append(ContentFragment(content="It's a draw."))

    if hasattr(caller.game, "score") and caller.game.score:
        player_score = caller.game.score.get("player", 0)
        opponent_score = caller.game.score.get("opponent", 0)
        fragments.append(ContentFragment(content=f"Score: {player_score}-{opponent_score}"))

    logger.debug("Generated %s journal fragments for %s", len(fragments), caller.get_label())
    return fragments


@on_gather_ns(wants_caller_kind=HasGame, wants_exact_kind=False)
def inject_game_context(*, caller: HasGame, ctx: Context, **_kw) -> dict[str, Any]:
    """
    Expose game state to the VM predicate namespace.

    Injects phase/result metadata used by POSTREQS exit predicates and for
    debugging during traversal. Registered against the ``get_ns`` dispatch
    task so the values participate in namespace composition alongside locals
    and dependency affordances.

    Returns
    -------
    dict[str, Any]
        Namespace entries prefixed with ``game_`` for predicate access.
    """

    namespace = caller.game.to_namespace()
    namespace.update(
        {
            "game_phase": caller.game.phase.value,
            "game_round": caller.game.round,
            "game_won": caller.game.result == GameResult.WIN,
            "game_lost": caller.game.result == GameResult.LOSE,
            "game_draw": caller.game.result == GameResult.DRAW,
            "game_in_progress": caller.game.result == GameResult.IN_PROCESS,
        }
    )
    return namespace
