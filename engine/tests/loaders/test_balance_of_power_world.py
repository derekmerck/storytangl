"""Balance of Power through discovery, the Service, and JSON persistence."""
from pathlib import Path
import shutil
from uuid import UUID

import pytest

from tangl.core import Selector
from tangl.journal.fragments import ChoiceFragment
from tangl.persistence import PersistenceManagerFactory
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.service import ServiceManager, world_registry
from tangl.service.response import DirectEdgeRequest
from tangl.story import Action
from tangl.vm import Ledger
from tangl.vm.dispatch import do_provision


WORLDS = Path(__file__).resolve().parents[3] / "worlds"
OPEN_CRISIS = ["Take the oath of office", "Raise economic aid to Nicaragua",
               "Raise economic aid to Nicaragua", "End the year",
               "Receive the Soviet ambassador about Nicaragua"]
PREVAIL = [*OPEN_CRISIS, "Stand firm: escalate to a formal protest",
           "Stand firm: escalate to a trade embargo threat", "Stand firm: escalate to DEFCON 4",
           "Stand firm: escalate to DEFCON 2"]


class Game:
    """Drive one story by choice text, as a reader would."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                 worlds: Path = WORLDS) -> None:
        monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [worlds])
        world_registry.clear_discovered_world_registries()
        self.service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path))
        self.user = UUID(self.service.create_user(secret="bop").details["user_id"])
        self.envelope = self.service.create_story(user_id=self.user, world_id="balance_of_power")

    def choices(self) -> dict[str, ChoiceFragment]:
        return {f.text: f for f in self.envelope.fragments if isinstance(f, ChoiceFragment)}

    def play(self, *texts: str) -> "Game":
        for text in texts:
            choice = self.choices()[text]
            assert choice.available, text
            self.envelope = self.service.resolve_choice(
                user_id=self.user, request=DirectEdgeRequest(edge_id=choice.edge_id))
        return self

    def ledger(self):
        return self.service.open_session(user_id=self.user)


def _bop(ledger: Ledger):
    from balance_of_power.domain import Bop

    return Bop(ledger.graph)


def test_standing_firm_wins_and_the_world_moves(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(*PREVAIL, "Return to the briefing")
    assert "Return to the Situation Room" in game.choices()
    with game.ledger() as session:
        bop = _bop(session.ledger)
        (incident,) = bop.locals["incidents"]
        assert incident["status"] == "prevailed" and incident["rung"] == 2
        assert bop.policy("usa", "nicaragua").level == 2
        assert bop.year == 1990
        assert bop.prestige("usa") > -31
        assert bop.country("ussr").adventurousness < 1.0


def test_backing_down_countermands_and_emboldens_moscow(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(*OPEN_CRISIS, "Back down and withdraw the change")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        policy = bop.policy("usa", "nicaragua")
        assert (policy.level, policy.pending) == (0, None)
        assert bop.locals["incidents"][0]["status"] == "backed_down"
        assert bop.country("ussr").adventurousness > 1.0


def test_a_small_change_slips_through_without_a_crisis(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", "Raise economic aid to Angola", "End the year")
    assert "Return to the Situation Room" in game.choices()
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.locals["incidents"] == []
        assert bop.policy("usa", "angola").level == 1


def test_standing_firm_over_poland_ends_in_war(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", "Raise economic aid to Poland", "Raise economic aid to Poland",
        "End the year", "Receive the Soviet ambassador about Poland",
        "Stand firm: escalate to a formal protest", "Stand firm: escalate to a trade embargo threat",
        "Stand firm: escalate to DEFCON 4", "Stand firm: escalate to DEFCON 2")
    assert not any(choice.available for choice in game.choices().values())
    with game.ledger() as session:
        assert session.ledger.cursor.label == "war"


def test_each_challenged_change_is_its_own_incident(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        *PREVAIL, "Return to the briefing", "Return to the Situation Room",
        "Raise economic aid to Poland", "End the year")
    with game.ledger() as session:
        first, second = _bop(session.ledger).locals["incidents"]
        assert first["status"] == "prevailed" and first["target"] == "nicaragua"
        assert second["status"] == "open" and second["target"] == "poland"
        assert second["year"] == 1990


def test_replanning_the_hub_changes_nothing(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        ledger = session.ledger
        bop = _bop(ledger)

        def state():
            return ([(c.label, c.alignment, c.stability) for c in bop.minors],
                    [(p.label, p.level, p.pending) for p in ledger.graph.find_all(Selector(
                        has_kind=type(bop.policy("usa", "poland")))) ],
                    bop.year, list(bop.news))

        before = state()
        for _ in range(2):
            do_provision(ledger.cursor, ctx=ledger.get_frame()._make_ctx())
        assert state() == before


def test_json_restore_mid_crisis_continues_the_same_incident(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(*OPEN_CRISIS, "Stand firm: escalate to a formal protest")
    with game.ledger() as session:
        restored = Ledger.structure(Json.deserialize(Json.serialize(session.ledger.unstructure())))
    escalate = next(edge for edge in restored.cursor.edges_out(Selector(has_kind=Action))
                    if edge.text.startswith("Stand firm"))
    restored.resolve_choice(escalate.uid)
    (incident,) = _bop(restored).locals["incidents"]
    assert incident["rung"] == 5 and len(incident["log"]) == 4


def test_codec_refuses_an_undeclared_name(monkeypatch):
    monkeypatch.syspath_prepend(str(WORLDS / "balance_of_power"))
    from balance_of_power.codec import _check_names

    with pytest.raises(ValueError, match="undeclared"):
        _check_names([{"text": "Raise", "conditions": ["usa.ready"], "effects": []}])


def test_a_full_term_reaches_the_verdict(tmp_path, monkeypatch):
    """Eight years, with stability pinned at its ceiling along the way."""
    year = ["End the year", "Return to the Situation Room"]
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office",
        *["Raise economic aid to Angola", *year] * 3, *year * 5, "Leave office")
    assert any("History will remember" in getattr(f, "content", "")
               for f in game.envelope.fragments)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.over and max(c.stability for c in bop.minors) == 10.0


QUEUE = ["Take the oath of office", *["Raise economic aid to Nicaragua"] * 2,
         "Raise economic aid to Poland", "End the year",
         "Receive the Soviet ambassador about Nicaragua"]


def test_a_queued_incident_waits_until_the_entered_one_ends(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(*QUEUE, "Back down and withdraw the change")
    text = " ".join(getattr(f, "content", None) or "" for f in game.envelope.fragments)
    assert "The crisis over Nicaragua" in text and "Poland" not in text
    game.play("Return to the briefing", "Receive the Soviet ambassador about Poland")
    with game.ledger() as session:
        first, second = _bop(session.ledger).locals["incidents"]
        assert first["status"] == "backed_down" and second["status"] == "open"
        assert session.ledger.cursor.label == "stand"


def test_war_ends_the_game_even_with_incidents_queued(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *["Raise economic aid to Poland"] * 2,
        *["Raise economic aid to the Philippines"] * 3, "End the year",
        "Receive the Soviet ambassador about Poland",
        "Stand firm: escalate to a formal protest", "Stand firm: escalate to a trade embargo threat",
        "Stand firm: escalate to DEFCON 4", "Stand firm: escalate to DEFCON 2")
    with game.ledger() as session:
        assert session.ledger.cursor.label == "war"
        statuses = [i["status"] for i in _bop(session.ledger).locals["incidents"]]
        assert statuses == ["war", "open"]


def test_the_ladder_is_as_tall_as_the_content_makes_it(tmp_path, monkeypatch):
    worlds = tmp_path / "worlds"
    shutil.copytree(WORLDS / "balance_of_power", worlds / "balance_of_power")
    crisis = worlds / "balance_of_power" / "content" / "crisis.yaml"
    crisis.write_text(crisis.read_text().replace(
        "rungs:\n", 'rungs:\n  "10": {name: a quiet word, text: "A quiet word about {target}."}\n', 1))
    game = Game(tmp_path / "store", monkeypatch, worlds).play(*OPEN_CRISIS)
    assert "Stand firm: escalate to a diplomatic note" in game.choices()
    with game.ledger() as session:
        assert _bop(session.ledger).locals["incidents"][0]["rung"] == 10
