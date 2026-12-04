"""Tests for the incremental shell kernel."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tangl.core import Graph
from tangl.mechanics.games import BuildSpec, HasGame, IncrementalGame, IncrementalGameHandler, PromotionSpec, TaskSpec
from tangl.mechanics.games.incremental_game import IncrementalMove
from tangl.mechanics.games.handlers import inject_game_context, project_game_moves
from tangl.story import Action, Block
from tangl.vm import Frame, Ledger, TraversableEdge as ChoiceEdge


class IncrementalBlock(HasGame, Block):
    """Test block embedding an incremental shell."""

    _game_class = IncrementalGame
    _game_handler_class = IncrementalGameHandler


def _sample_game(**kwargs) -> IncrementalGame:
    config = {
        "starting_resources": {"food": 1, "scrap": 0},
        "starting_workers": 1,
        "task_specs": {
            "forage": TaskSpec(produces={"food": 1}),
            "scavenge": TaskSpec(produces={"scrap": 1}),
        },
        "build_specs": {
            "workshop": BuildSpec(cost={"food": 1}, unlock_builds=["forge"]),
            "forge": BuildSpec(cost={"scrap": 1}, resource_gain={"prestige": 1}),
            "barracks": BuildSpec(cost={"food": 1}, infrastructure_gain={"barracks": 1}),
        },
        "promotion_specs": {
            "guard": PromotionSpec(
                cost={"food": 1},
                output={"rock": 1},
                requires_infrastructure={"barracks": 1},
            )
        },
        "upkeep": {"food": 0},
        "victory_resources": {"prestige": 1},
        "unlocked_tasks": ["forage", "scavenge"],
        "unlocked_builds": ["workshop", "barracks"],
        "unlocked_promotions": ["guard"],
    }
    config.update(kwargs)
    game = IncrementalGame(
        **config,
    )
    return game


class TestIncrementalCore:
    """Core shell behavior tests."""

    def test_assignment_persists_across_end_cycle(self) -> None:
        game = _sample_game()
        handler = IncrementalGameHandler()
        handler.setup(game)

        handler.receive_move(game, IncrementalMove(kind="assign", target="forage"))
        result = handler.receive_move(game, IncrementalMove(kind="end_cycle"))

        assert result.name == "CONTINUE"
        assert game.cycle == 1
        assert game.task_assignments["forage"] == 1
        assert game.resources["food"] == 2

    def test_upkeep_failure_can_lose_the_shell(self) -> None:
        game = _sample_game(starting_resources={"food": 0}, upkeep={"food": 1})
        handler = IncrementalGameHandler()
        handler.setup(game)

        result = handler.receive_move(game, IncrementalMove(kind="end_cycle"))

        assert result.name == "LOSE"
        assert game.result.name == "LOSE"

    def test_build_unlocks_follow_on_build_option(self) -> None:
        game = _sample_game()
        handler = IncrementalGameHandler()
        handler.setup(game)

        handler.receive_move(game, IncrementalMove(kind="build", target="workshop"))

        assert "forge" in game.unlocked_builds

    def test_promotion_respects_infrastructure_gate(self) -> None:
        game = _sample_game(starting_resources={"food": 2, "scrap": 0})
        handler = IncrementalGameHandler()
        handler.setup(game)

        before = handler.get_available_moves(game)
        assert IncrementalMove(kind="promote", target="guard") not in before

        handler.receive_move(game, IncrementalMove(kind="build", target="barracks"))
        after = handler.get_available_moves(game)

        assert IncrementalMove(kind="promote", target="guard") in after

    def test_pending_rewards_are_consumed_on_cycle_resolution(self) -> None:
        game = _sample_game(starting_resources={"food": 0})
        handler = IncrementalGameHandler()
        handler.setup(game)
        game.pending_rewards = {"food": 1}

        handler.receive_move(game, IncrementalMove(kind="end_cycle"))

        assert game.resources["food"] == 1
        assert game.pending_rewards == {}


class TestIncrementalIntegration:
    """VM and HasGame integration tests for the incremental shell."""

    def test_move_labels_cover_assign_build_and_cycle(self) -> None:
        graph = Graph(label="incremental_labels")
        block = graph.add_node(kind=IncrementalBlock, label="yard")
        block.game_state = _sample_game()
        block.game_handler.setup(block.game)

        frame = Frame(graph=graph, cursor=block)
        ctx = frame._make_ctx()
        object.__setattr__(ctx, "_frame", frame)

        actions = project_game_moves(block, ctx=ctx)
        labels = [action.label for action in actions]

        assert "Assign 1 worker to forage" in labels
        assert "Build workshop" in labels
        assert "End cycle" in labels

    def test_incremental_shell_can_cycle_then_build_to_victory(self) -> None:
        graph = Graph(label="incremental_flow")
        intro = graph.add_node(kind=Block, label="intro")
        victory = graph.add_node(kind=Block, label="victory")
        defeat = graph.add_node(kind=Block, label="defeat")

        block = IncrementalBlock.create_game_block(
            graph=graph,
            game_class=IncrementalGame,
            handler_class=IncrementalGameHandler,
            victory_dest=victory,
            defeat_dest=defeat,
            label="yard",
        )
        block.game_state = _sample_game(
            starting_resources={"food": 0, "scrap": 0},
            build_specs={"signal_fire": BuildSpec(cost={"scrap": 1}, resource_gain={"prestige": 1})},
            unlocked_tasks=["scavenge"],
            unlocked_builds=["signal_fire"],
            unlocked_promotions=[],
            victory_resources={"prestige": 1},
        )
        block.game_handler.setup(block.game)

        intro_to_yard = ChoiceEdge(
            graph=graph,
            predecessor_id=intro.uid,
            successor_id=block.uid,
            label="Run the yard",
        )

        ledger = Ledger.from_graph(graph=graph, entry_id=intro.uid)
        ledger.resolve_choice(intro_to_yard.uid)

        assign = next(
            action
            for action in ledger.cursor.edges_out()
            if isinstance(action, Action) and action.label == "Assign 1 worker to scavenge"
        )
        ledger.resolve_choice(assign.uid, choice_payload=assign.payload)

        end_cycle = next(
            action
            for action in ledger.cursor.edges_out()
            if isinstance(action, Action) and action.label == "End cycle"
        )
        ledger.resolve_choice(end_cycle.uid, choice_payload=end_cycle.payload)

        build = next(
            action
            for action in ledger.cursor.edges_out()
            if isinstance(action, Action) and action.label == "Build signal_fire"
        )
        ledger.resolve_choice(build.uid, choice_payload=build.payload)

        assert ledger.cursor_id == victory.uid
        content = " ".join(
            fragment.content
            for fragment in ledger.get_journal()
            if isinstance(fragment.content, str)
        )
        assert "you build signal_fire" in content.lower()

    def test_context_exports_shell_state(self) -> None:
        graph = Graph(label="incremental_context")
        block = graph.add_node(kind=IncrementalBlock, label="yard")
        block.game_state = _sample_game()
        block.game_handler.setup(block.game)

        frame = Frame(graph=graph, cursor=block)
        ctx = frame._make_ctx()
        object.__setattr__(ctx, "_frame", frame)

        namespace = inject_game_context(caller=block, ctx=ctx)

        assert namespace["incremental_worker_pool"] == 1
        assert "forage" in namespace["incremental_unlocked_tasks"]


class TestIncrementalEscalation:
    """Escalating build costs give the shell its accelerate-then-wall pacing."""

    def test_repeated_builds_escalate_cost(self) -> None:
        game = _sample_game(
            starting_resources={"food": 10},
            build_specs={"hut": BuildSpec(cost={"food": 2}, cost_growth=0.5)},
            unlocked_builds=["hut"],
            victory_resources={},
            upkeep={},
        )
        handler = IncrementalGameHandler()
        handler.setup(game)

        assert handler.get_build_cost(game, "hut") == {"food": 2}

        handler.receive_move(game, IncrementalMove(kind="build", target="hut"))
        assert game.build_counts["hut"] == 1
        assert game.resources["food"] == 8
        assert handler.get_build_cost(game, "hut") == {"food": 3}

        handler.receive_move(game, IncrementalMove(kind="build", target="hut"))
        assert game.build_counts["hut"] == 2
        assert game.resources["food"] == 5
        assert handler.get_build_cost(game, "hut") == {"food": 5}

    def test_flat_cost_builds_stay_flat(self) -> None:
        game = _sample_game(
            starting_resources={"food": 10},
            build_specs={"hut": BuildSpec(cost={"food": 2})},
            unlocked_builds=["hut"],
            victory_resources={},
            upkeep={},
        )
        handler = IncrementalGameHandler()
        handler.setup(game)

        handler.receive_move(game, IncrementalMove(kind="build", target="hut"))
        handler.receive_move(game, IncrementalMove(kind="build", target="hut"))

        assert handler.get_build_cost(game, "hut") == {"food": 2}
        assert game.resources["food"] == 6

    def test_escalating_cost_withdraws_the_build_move(self) -> None:
        game = _sample_game(
            starting_resources={"food": 5},
            build_specs={"hut": BuildSpec(cost={"food": 2}, cost_growth=1.0)},
            unlocked_builds=["hut"],
            victory_resources={},
            upkeep={},
        )
        handler = IncrementalGameHandler()
        handler.setup(game)

        handler.receive_move(game, IncrementalMove(kind="build", target="hut"))

        assert game.resources["food"] == 3
        assert handler.get_build_cost(game, "hut") == {"food": 4}
        build_targets = [
            move.target for move in handler.get_available_moves(game) if move.kind == "build"
        ]
        assert build_targets == []

    def test_move_label_prices_only_escalated_builds(self) -> None:
        game = _sample_game(
            starting_resources={"food": 10},
            build_specs={"hut": BuildSpec(cost={"food": 2}, cost_growth=1.0)},
            unlocked_builds=["hut"],
            victory_resources={},
            upkeep={},
        )
        handler = IncrementalGameHandler()
        handler.setup(game)
        move = IncrementalMove(kind="build", target="hut")

        assert handler.get_move_label(game, move) == "Build hut"

        handler.receive_move(game, move)

        assert handler.get_move_label(game, move) == "Build hut (4 food)"


class TestIncrementalEphemeralResources:
    """Non-bankable resources force per-cycle spending rather than hoarding."""

    def _labor_game(self, **kwargs) -> IncrementalGame:
        config = {
            "starting_resources": {},
            "starting_workers": 1,
            "task_specs": {"forage": TaskSpec(produces={"labor": 1})},
            "build_specs": {},
            "promotion_specs": {},
            "upkeep": {},
            "victory_resources": {},
            "unlocked_tasks": ["forage"],
            "unlocked_builds": [],
            "unlocked_promotions": [],
            "ephemeral_resources": ["labor"],
        }
        config.update(kwargs)
        return _sample_game(**config)

    def test_ephemeral_resources_do_not_bank_across_cycles(self) -> None:
        game = self._labor_game()
        handler = IncrementalGameHandler()
        handler.setup(game)

        handler.receive_move(game, IncrementalMove(kind="assign", target="forage"))
        handler.receive_move(game, IncrementalMove(kind="end_cycle"))

        assert game.resources.get("labor", 0) == 0
        assert (game.last_round.notes or {}).get("spoiled") == {"labor": 1}

        handler.receive_move(game, IncrementalMove(kind="end_cycle"))

        assert game.cycle == 2
        assert game.resources.get("labor", 0) == 0

    def test_durable_resources_still_bank(self) -> None:
        game = self._labor_game(
            task_specs={"forage": TaskSpec(produces={"labor": 1, "scrap": 1})},
        )
        handler = IncrementalGameHandler()
        handler.setup(game)

        handler.receive_move(game, IncrementalMove(kind="assign", target="forage"))
        handler.receive_move(game, IncrementalMove(kind="end_cycle"))
        handler.receive_move(game, IncrementalMove(kind="end_cycle"))

        assert game.resources["scrap"] == 2
        assert game.resources.get("labor", 0) == 0

    def test_victory_is_judged_before_spoilage(self) -> None:
        game = self._labor_game(victory_resources={"labor": 1})
        handler = IncrementalGameHandler()
        handler.setup(game)

        handler.receive_move(game, IncrementalMove(kind="assign", target="forage"))
        result = handler.receive_move(game, IncrementalMove(kind="end_cycle"))

        assert result.name == "WIN"
        assert game.resources.get("labor", 0) == 0


class TestIncrementalCostArithmetic:
    """Escalation must not overcharge on binary-float noise."""

    def test_exact_curve_points_are_not_rounded_up(self) -> None:
        game = _sample_game(
            starting_resources={"gold": 1000},
            build_specs={"mill": BuildSpec(cost={"gold": 100}, cost_growth=0.1)},
            unlocked_builds=["mill"],
            victory_resources={},
            upkeep={},
        )
        handler = IncrementalGameHandler()
        handler.setup(game)

        handler.receive_move(game, IncrementalMove(kind="build", target="mill"))

        # 100 * 1.1 is 110.00000000000001 in binary floating point; ceiling
        # that unrounded would charge 111.
        assert handler.get_build_cost(game, "mill") == {"gold": 110}
        assert game.resources["gold"] == 900

    def test_escalation_stays_monotone_across_many_purchases(self) -> None:
        game = _sample_game(
            starting_resources={"gold": 100_000},
            build_specs={"mill": BuildSpec(cost={"gold": 100}, cost_growth=0.1)},
            unlocked_builds=["mill"],
            victory_resources={},
            upkeep={},
        )
        handler = IncrementalGameHandler()
        handler.setup(game)

        costs = []
        for _ in range(8):
            costs.append(handler.get_build_cost(game, "mill")["gold"])
            handler.receive_move(game, IncrementalMove(kind="build", target="mill"))

        assert costs == sorted(costs)
        assert costs[0] == 100
        assert costs[1] == 110


class TestCostGrowthValidation:
    """A growth premium must be finite and non-negative."""

    @pytest.mark.parametrize("bad", [-0.1, -1.0, -2.0, float("nan"), float("inf"), float("-inf")])
    def test_invalid_growth_is_rejected_at_declaration(self, bad: float) -> None:
        # A negative premium inverts the curve and eventually returns negative
        # prices, which _spend() would credit back to the wallet; NaN and
        # infinities propagate silently into the cost arithmetic.
        with pytest.raises(ValidationError):
            BuildSpec(cost={"gold": 10}, cost_growth=bad)

    def test_zero_growth_remains_valid_flat_pricing(self) -> None:
        spec = BuildSpec(cost={"gold": 10}, cost_growth=0.0)

        assert spec.cost_growth == 0.0

    def test_a_repeated_build_can_never_credit_the_wallet(self) -> None:
        game = _sample_game(
            starting_resources={"gold": 100},
            build_specs={"mill": BuildSpec(cost={"gold": 10}, cost_growth=0.5)},
            unlocked_builds=["mill"],
            victory_resources={},
            upkeep={},
        )
        handler = IncrementalGameHandler()
        handler.setup(game)

        balances = [game.resources["gold"]]
        for _ in range(4):
            handler.receive_move(game, IncrementalMove(kind="build", target="mill"))
            balances.append(game.resources["gold"])

        assert balances == sorted(balances, reverse=True)
        assert all(amount >= 0 for amount in handler.get_build_cost(game, "mill").values())
