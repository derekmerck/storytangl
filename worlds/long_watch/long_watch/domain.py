"""The rules of a watch. The ship is data (``ship.yaml``) and the prose is the script's."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar
from uuid import UUID

from pydantic import ConfigDict, Field
import yaml

from tangl.mechanics.games import GameHandler, GameResult, HasGame, RoundResult
from tangl.mechanics.games.game import Game, RoundRecord
from tangl.mechanics.games.strategies import opponent_strategies
from tangl.mechanics.policies import PolicyElement, PolicyManager, Setting
from tangl.presentation.intent import (
    AnswerRefused, Blocker, Knob, KnobLevel, SettingsAccepts,
)
from tangl.story import Block

SHIP = yaml.safe_load((Path(__file__).parents[1] / "ship.yaml").read_text(encoding="utf-8"))
STARTING = {key: spec["start"] for key, spec in (SHIP["systems"] | SHIP["hands"]).items()}


def manned(settings: Mapping[str, Setting], station: str) -> bool:
    return any(settings[hand] == station for hand in SHIP["hands"])


@dataclass
class System(PolicyElement):
    """Something that takes power, up to the bars it has left."""

    key: str
    text: str
    at: dict[str, str]
    bars: int
    start: int
    damage: int
    unsteered: int | None = None

    def knob(self, settings: Mapping[str, Setting]) -> Knob:
        burnt = Blocker(code="damaged", message="That bar is burnt out.")
        return Knob(key=self.key, text=self.text, at=self.at, value=settings[self.key], levels=[
            KnobLevel(value=bar, text=str(bar),
                      blocker=burnt if bar > self.bars - self.damage else None)
            for bar in range(self.bars + 1)])

    def objections(self, settings: Mapping[str, Setting]) -> list[Blocker]:
        if (self.unsteered is None or settings[self.key] <= self.unsteered
                or manned(settings, "helm")):
            return []
        return [Blocker(
            code="unsteered", refs=[self.key, *SHIP["hands"]],
            message=(f"Past {self.unsteered} bars the {self.text.lower()} "
                     "need someone at the helm."))]


@dataclass
class Hand(PolicyElement):
    """Somebody who can be sent to a station."""

    key: str
    text: str
    at: dict[str, str]
    start: str

    def knob(self, settings: Mapping[str, Setting]) -> Knob:
        return Knob(key=self.key, text=self.text, at=self.at, value=settings[self.key], levels=[
            KnobLevel(value=station, text=text) for station, text in SHIP["stations"].items()])


class Reactor(PolicyElement):
    """Makes so many bars and no more."""

    def objections(self, settings: Mapping[str, Setting]) -> list[Blocker]:
        powered = [key for key in SHIP["systems"] if settings[key]]
        taken = sum(settings[key] for key in powered)
        if taken <= SHIP["power"]:
            return []
        return [Blocker(code="power", refs=powered,
                        message=f"That takes {taken} bars, and the reactor makes {SHIP['power']}.")]


@dataclass
class Station(PolicyElement):
    """Has room for one."""

    key: str
    text: str

    def objections(self, settings: Mapping[str, Setting]) -> list[Blocker]:
        crew = [hand for hand in SHIP["hands"] if settings[hand] == self.key]
        if len(crew) < 2:
            return []
        names = " and ".join(SHIP["hands"][hand]["text"] for hand in crew)
        return [Blocker(code="crowded", refs=crew,
                        message=f"{names} can't both be at one station ({self.text.lower()}).")]


@dataclass(frozen=True)
class Watch:
    """One watch: the settings changed for it, and nothing about how they were reached."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    settings: dict[str, Setting] = field(default_factory=dict)


class ShipGame(Game[Watch]):
    """A raider that reads the submitted settings before it picks a side."""

    opponent_strategy: str | None = "raider_weaker_side"
    opponent_revision_strategy: str | None = "raider_weaker_side"

    settings: dict[str, Setting] = Field(
        default_factory=dict, json_schema_extra={"reset_field": True})
    damage: dict[str, int] = Field(
        default_factory=dict, json_schema_extra={"reset_field": True})
    hull: int = Field(default=SHIP["hull"], json_schema_extra={"reset_field": True})
    raider_hull: int = Field(
        default=SHIP["raider"]["hull"], json_schema_extra={"reset_field": True})
    lead: int = Field(default=0, json_schema_extra={"reset_field": True})
    outcome: dict[str, object] | None = Field(
        default=None, json_schema_extra={"reset_field": True})
    history: list[RoundRecord[Watch | str]] = Field(
        default=None, json_schema_extra={"reset_field": True, "include": True})

    @property
    def policies(self) -> PolicyManager:
        """The ship's parts, and what each has to say about how she is set."""
        return PolicyManager(settings=self.settings, arrange=["system", "side"], elements=[
            *(System(key, damage=self.damage[key], **spec)
              for key, spec in SHIP["systems"].items()),
            *(Hand(key, **spec) for key, spec in SHIP["hands"].items()),
            Reactor(),
            *(Station(key, text) for key, text in SHIP["stations"].items()),
        ])

    @property
    def announced(self) -> str | None:
        """The side the raider is committed to, if it cannot change its mind."""
        return None if self.opponent_revision_strategy else self.opponent_next_move

    def to_namespace(self) -> dict[str, object]:
        return super().to_namespace() | {
            "ship": self, "escape": SHIP["escape"],
            "last": self.outcome,
        }


class AnnouncedGame(ShipGame):
    """The same raider, seen coming: it picks from the settings that already stand."""

    opponent_revision_strategy: str | None = None


@opponent_strategies.register("raider_weaker_side")
def raider_weaker_side(game: ShipGame, player_move: Watch | None = None, **_: object) -> str:
    """The side with less shield, then less gun, then aft."""
    settings = game.settings | (player_move.settings if player_move else {})
    return min(("aft", "fore"), key=lambda side: (
        settings[f"shields.{side}"], settings[f"guns.{side}"]))


class ShipHandler(GameHandler[ShipGame]):
    """One move a watch, which carries the whole panel."""

    game_cls: ClassVar[type[Game]] = ShipGame
    move_cls: ClassVar[type] = Watch

    def on_setup(self, game: ShipGame) -> None:
        game.settings = dict(STARTING)
        game.damage = {key: 0 for key in SHIP["systems"]}

    def get_available_moves(self, game: ShipGame) -> list[Watch]:
        return [Watch()]

    def is_valid_move(self, game: ShipGame, move: Watch) -> bool:
        return not game.policies.can_set(move.settings)

    def get_move_label(self, game: ShipGame, move: Watch) -> str:
        return "Hold the watch"

    def get_move_accepts(self, game: ShipGame, move: Watch) -> SettingsAccepts:
        return game.policies.panel()

    def resolve_move_payload(
        self, game: ShipGame, move: Watch, payload: dict[str, object],
        *, offered_payload: dict[str, object],
    ) -> Watch:
        self.check_move_payload(payload, offered_payload=offered_payload,
                                input_fields=frozenset({"settings"}))
        watch = Watch(settings=dict(payload.get("settings", {})))
        if blockers := game.policies.can_set(watch.settings):
            raise AnswerRefused(blockers)
        return watch

    def resolve_round(self, game: ShipGame, player_move: Watch, opponent_move: str) -> RoundResult:
        game.policies.set(player_move.settings)
        guns, shields = f"guns.{opponent_move}", f"shields.{opponent_move}"

        dealt = game.settings[guns]
        if dealt and manned(game.settings, "guns"):
            dealt += 1
        game.raider_hull -= dealt
        # One bar keeps pace.
        game.lead = max(game.lead + game.settings["engines"] - 1, 0)
        shield = game.settings[shields]
        through = SHIP["raider"]["strength"] - shield
        game.hull -= through

        mended = None
        if manned(game.settings, "repairs"):
            mended = next((key for key, bars in game.damage.items() if bars), None)
            if mended:
                game.damage[mended] -= 1
        lowered = False
        left = SHIP["systems"][shields]["bars"] - game.damage[shields]
        burnt = through > 1 and left > 0
        if burnt:
            game.damage[shields] += 1
            # What stands has to be possible, so the watch lowers it and says so.
            if lowered := game.settings[shields] > left - 1:
                game.settings[shields] = left - 1

        game.outcome = {
            "side": opponent_move, "exploited": shields, "shield": shield, "through": through,
            "dealt": dealt, "burnt": burnt, "lowered": lowered,
            "mended": mended and SHIP["systems"][mended]["text"],
        }
        return RoundResult.CONTINUE

    def build_round_notes(
        self, game: ShipGame, player_move: Watch, opponent_move: str, round_result: RoundResult,
    ) -> dict[str, object]:
        return dict(game.outcome)

    def evaluate(self, game: ShipGame) -> GameResult:
        if game.hull <= 0:
            return GameResult.LOSE
        if game.raider_hull <= 0 or game.lead >= SHIP["escape"]:
            return GameResult.WIN
        return GameResult.IN_PROCESS

    def get_journal_fragments(self, game: ShipGame, *, ctx: object = None) -> list:
        """The script tells the watch, from ``last``."""
        return []


class WatchBlock(HasGame, Block):
    """The bridge, with a raider that reacts to how the ship is set."""

    _game_class = ShipGame
    _game_handler_class = ShipHandler


class LookoutBlock(HasGame, Block):
    """The bridge, with a raider the lookout has already read."""

    _game_class = AnnouncedGame
    _game_handler_class = ShipHandler


WatchBlock.model_rebuild(_types_namespace={"UUID": UUID})
LookoutBlock.model_rebuild(_types_namespace={"UUID": UUID})
