"""Salon Season first slice (#669): design doc Appendix C as deterministic tests.

Played through the Service with JSON file persistence, so every choice already
crosses a store. Readout and assembly checks then read the restored graph.
"""
from pathlib import Path
from uuid import UUID

import pytest
from tangl.core import Selector
from tangl.journal.fragments import ChoiceFragment, ContentFragment
from tangl.mechanics.credentials import CREDENTIAL_PACKET_SLOT
from tangl.mechanics.games.credentials_game import CredentialDisposition as D
from tangl.persistence import PersistenceManagerFactory
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.service import ServiceManager, world_registry
from tangl.service.response import DirectEdgeRequest
from tangl.story import Action, World
from tangl.vm import Ledger

WORLDS = Path(__file__).resolve().parents[3] / "worlds"

MADELEINE, HELENE = "Take up Madeleine's case", "Take up Hélène's case"
SEASON = ["Call on the modiste", "Order the white gown à la reine, on credit",
          "Go to Mme d'Arcy's salon", "Pocket the letter",
          "\"Excess. A kingdom cannot eat diamonds.\""]
LUCIEN = [*SEASON, "Bind yourself to Lucien", "Pay him (30 livres)",
          "Attend the Section committee with your proxy", MADELEINE]
PRINCE = [*SEASON, "Bind yourself to the prince", "Promise him next month",
          "Attend the Section committee with your proxy", MADELEINE]


class Game:
    """Drive one story by choice text, as a reader would."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [WORLDS])
        world_registry.clear_discovered_world_registries()
        World.clear_instances()
        self.service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path))
        self.user = UUID(self.service.create_user(secret="salon").details["user_id"])
        self.envelope = self.service.create_story(user_id=self.user, world_id="salon_season")

    def choices(self) -> dict[str, ChoiceFragment]:
        return {f.text: f for f in self.envelope.fragments if isinstance(f, ChoiceFragment)}

    def play(self, *texts: str) -> "Game":
        for text in texts:
            choice = self.choices()[text]
            assert choice.available, text
            self.envelope = self.service.resolve_choice(
                user_id=self.user, request=DirectEdgeRequest(edge_id=choice.edge_id))
        return self

    def offered(self, text: str) -> bool:
        choice = self.choices().get(text)
        return choice is not None and choice.available

    def text(self) -> str:
        return "\n".join(f.content for f in self.envelope.fragments
                         if isinstance(f, ContentFragment) and isinstance(f.content, str))

    def restored(self) -> Ledger:
        """A fresh JSON round-trip of the stored ledger."""
        with self.service.open_session(user_id=self.user) as session:
            return Ledger.structure(Json.deserialize(Json.serialize(session.ledger.unstructure())))


def _domain():
    from salon_season import domain
    return domain


def _player(ledger: Ledger):
    return ledger.graph.find_one(Selector(has_kind=_domain().Debutante))


def _case(ledger: Ledger, accused: str):
    return next(case for case in ledger.graph.find_all(Selector(has_kind=_domain().CaseBlock))
                if case.accused == accused)


def _session(ledger: Ledger):
    return ledger.graph.find_one(Selector(has_kind=_domain().SessionBlock))


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(WORLDS / "salon_season"))
    return lambda: Game(tmp_path, monkeypatch)


# --- Flip and readouts -------------------------------------------------------


def test_flip_rereads_the_same_record_and_the_boundary_writes_nothing(game):
    g = game().play(*SEASON, "Bind yourself to Lucien")
    before = _player(g.restored()).wallet.unstructure()
    g.play("Promise him next month")  # crosses four years
    assert "record as 4.0 influence and\n2.0 taint" in g.text()
    g.play("Attend the Section committee with your proxy")
    player = _player(g.restored())
    assert player.wallet.unstructure() == before
    assert player.influence("season_1789") == 2.0   # crown 2
    assert player.influence("late_1793") == 4.0     # revolution 4
    assert player.taint("late_1793") == 2.0         # crown 2, now held against you


def test_readouts_ignore_money(game):
    d = _domain()
    player = _player(game().play(*SEASON).restored())
    renown, alignment = d.renown(player.wallet), d.alignment(player.wallet)
    player.tally("livres", 500)
    assert (d.renown(player.wallet), d.alignment(player.wallet)) == (renown, alignment)


# --- Offers: the truth is derived from state ---------------------------------


def test_offers_derive_deny_and_arrest_from_state_and_materialize(game):
    """Paying cash leaves no invoice; returning the letter leaves Hélène nothing to show."""
    g = game().play("Call on the modiste", "Pay cash for a plain gown (20 livres)",
                    "Go to Mme d'Arcy's salon", "Return it to her, and say nothing",
                    "Smile and say nothing", "Bind yourself to Lucien",
                    "Promise him next month", "Attend the Section committee with your proxy",
                    MADELEINE, "Let the committee rule", HELENE)
    ledger = g.restored()
    # open() derives the target from state, then materialize() checks it
    assert _case(ledger, "madeleine").truth is D.DENY
    assert _case(ledger, "helene").truth is D.ARREST
    kept = game().play(*LUCIEN, "Let the committee rule", HELENE).restored()
    assert _case(kept, "madeleine").truth is D.PASS


# --- Assembly ------------------------------------------------------------------


@pytest.mark.parametrize("route, moves, accused, ruling", [
    (LUCIEN, ["Present the invoice for the white gown", "Let the committee rule"],
     "madeleine", "release"),
    (LUCIEN, ["Let the committee rule"], "madeleine", "surveillance"),
    # A concealed charge: Lucien accepts the documented excuse, so the letter frees her
    (LUCIEN, ["Let the committee rule", HELENE, "Present her steward's letter",
              "Let the committee rule"], "helene", "release"),
    (LUCIEN, ["Let the committee rule", HELENE, "Let the committee rule"],
     "helene", "referral"),
    # ...the prince's word carries no discretion there: answered, but still concealed
    (PRINCE, ["Let the committee rule", HELENE, "Present her steward's letter",
              "Let the committee rule"], "helene", "surveillance"),
])
def test_assembly_presenting_and_sandbagging(game, route, moves, accused, ruling):
    g = game().play(*route, *moves)
    assert _case(g.restored(), accused).ruling == ruling
    assert f"The committee orders {ruling}." in g.text()


def test_proxy_convictions_gate_moves(game):
    lucien = game().play(*LUCIEN)
    assert not lucien.offered(
        "Commission Victoire to forge an account book that names someone else (20 livres)")
    assert "Withdraw the invoice" not in lucien.choices(), "nothing presented, nothing to withdraw"
    prince = game().play(*PRINCE)
    assert not prince.offered("Present the invoice for the white gown")


def test_a_proxy_without_standing_is_said_and_sells_no_useless_forgery(game):
    """On the crown route the Section counts you at nothing, and the prose says so."""
    g = game().play(*POWER[:-3])
    assert "you have no standing to put a single" in g.text()
    g.play(MADELEINE)
    assert "You have no standing left" in g.text()
    assert not g.offered(
        "Commission Victoire to forge an account book that names someone else (20 livres)")


# --- Forgery ---------------------------------------------------------------------

FORGE = [*PRINCE, "Commission Victoire to forge an account book that names someone else (20 livres)",
         "Present the forged account book"]


def test_a_presented_forgery_can_be_withdrawn_before_the_ruling(game):
    g = game().play(*FORGE, "Withdraw the forged account book")
    case = _case(g.restored(), "madeleine")
    assert case.presented() == [] and case.preview_cost() == 0
    assert g.offered("Present the forged account book")


def test_uncaught_forgery_wins(game):
    g = game().play(*FORGE)
    ledger = g.restored()
    case = _case(ledger, "madeleine")
    session = _session(ledger)
    session.catch_chance = 0.0
    assert session.rule(case) is D.PASS
    assert _player(ledger).ledger("suspicion") == 0


def test_caught_forgery_is_struck_withheld_stays_withheld_and_suspicion_rises(game):
    ledger = game().play(*FORGE).restored()
    case, player = _case(ledger, "madeleine"), _player(ledger)
    genuine = player.get_asset("account_royalist_clientele")
    session = _session(ledger)
    session.catch_chance = 1.0
    assert session.rule(case) is D.DENY          # sabotage: restoring the invoice would PASS
    assert genuine not in case.packet.get_slot(CREDENTIAL_PACKET_SLOT)
    assert [p.label for p in case.presented()] == []
    assert len(case.struck) == 1
    assert player.ledger("suspicion") == 1


# --- Committed influence ---------------------------------------------------------


def test_committed_influence_outlives_the_case_and_withdrawal_refunds_within_it(game):
    g = game().play(*LUCIEN, "Present the invoice for the white gown",
                    "Withdraw the invoice")
    ledger = g.restored()
    assert _case(ledger, "madeleine").preview_cost() == 0
    assert _player(ledger).ledger("committed_influence") == 0

    g.play("Present the invoice for the white gown", "Let the committee rule", HELENE)
    player = _player(g.restored())
    assert player.ledger("committed_influence") == 2
    assert _session(g.restored()).available_influence() == 2.0  # case two's capacity shrank


# --- Season reuse ----------------------------------------------------------------


def test_each_case_presents_a_piece_traced_to_a_season_event(game):
    g = game().play(*LUCIEN, "Present the invoice for the white gown",
                    "Let the committee rule", HELENE, "Present her steward's letter")
    ledger = g.restored()
    landlord = ledger.graph.find_one(Selector(label="landlord"))
    (invoice,) = _case(ledger, "madeleine").presented()
    (letter,) = _case(ledger, "helene").presented()
    assert "provenance:fitting" in invoice.tags and landlord.has_asset(invoice)
    assert "provenance:salon_one" in letter.tags and _player(ledger).has_asset(letter)


def test_mid_session_restore_continues(game):
    g = game().play(*LUCIEN, "Present the invoice for the white gown")
    restored = g.restored()
    commit = next(edge for edge in restored.cursor.edges_out(Selector(has_kind=Action))
                  if edge.text == "Let the committee rule")
    restored.resolve_choice(commit.uid)
    assert _case(restored, "madeleine").ruling == "release"
    assert _player(restored).ledger("committed_influence") == 2


def _choose(ledger: Ledger, *texts: str) -> None:
    for text in texts:
        edge = next(e for e in ledger.cursor.edges_out(Selector(has_kind=Action))
                    if e.text == text)
        ledger.resolve_choice(edge.uid)


COMMISSION = ["Commission Victoire to forge an account book that names someone else (20 livres)",
              "Present the forged account book", "Let the committee rule"]


def test_forgery_roll_replays_from_before_the_forgery_exists(game):
    """Commission -> verdict from a pre-commission checkpoint, catch roll left to the seed.

    The forgery is provisioned at setup; commissioning only moves custody, so every
    replay meets the same entity and the same seeded roll.
    """
    g = game().play(*PRINCE)  # checkpoint: Madeleine's case open, no forgery yet
    outcomes = []
    for _ in range(2):
        ledger = g.restored()
        assert not _player(ledger).has_asset("account_royalist_clientele:forged")
        _choose(ledger, *COMMISSION)
        case = _case(ledger, "madeleine")
        forged = _player(ledger).get_asset("account_royalist_clientele:forged")
        outcomes.append((forged.uid, case.verdict, list(case.struck)))
    live = g.play(*COMMISSION).restored()
    forged = _player(live).get_asset("account_royalist_clientele:forged")
    assert outcomes[0] == outcomes[1] == (
        forged.uid, _case(live, "madeleine").verdict, list(_case(live, "madeleine").struck))


@pytest.mark.parametrize("route, moves, onward", [
    (PRINCE, COMMISSION, HELENE),
    (LUCIEN, ["Present the invoice for the white gown", "Let the committee rule"], HELENE),
    (LUCIEN, ["Let the committee rule", HELENE, "Present her steward's letter",
              "Let the committee rule"], "Leave the Section house"),
])
def test_the_ruling_closes_the_record(game, route, moves, onward):
    g = game().play(*route, *moves)
    offered = {text for text, choice in g.choices().items() if choice.available}
    assert offered == {onward}


def test_the_docket_is_heard_in_any_order_from_one_purse(game):
    """Each accused brings her own case; the session decides only who is on the docket.

    Hélène first: the letter's cost is charged at her ruling, so Madeleine's case
    opens with less to spend, and the session adjourns once both are ruled.
    """
    route = [*LUCIEN[:-1], HELENE, "Present her steward's letter", "Let the committee rule"]
    g = game().play(*route)
    assert {text for text, choice in g.choices().items() if choice.available} == {MADELEINE}
    g.play(MADELEINE)
    assert "Influence available: 2.0." in g.text()
    g.play("Let the committee rule", "Leave the Section house")
    assert "Madeleine: surveillance. Hélène: release." in g.text()
    assert g.choices() == {}, "the coda is not a committee session"


def test_a_ruled_case_cannot_be_charged_twice(game):
    ledger = game().play(*LUCIEN, "Present the invoice for the white gown",
                         "Let the committee rule").restored()
    case, player = _case(ledger, "madeleine"), _player(ledger)
    assert player.ledger("committed_influence") == 2
    with pytest.raises(ValueError, match="closed"):
        _session(ledger).rule(case)
    assert player.ledger("committed_influence") == 2
    assert case.ruling == "release"


# --- Retrospective reversal ----------------------------------------------------

POWER = ["Call on the modiste", "Order the white gown à la reine, on credit",
         "Go to Mme d'Arcy's salon", "Pocket the letter",
         "\"Power. A queen who looks poor is a queen who is.\"",
         "Bind yourself to the prince", "Promise him next month",
         "Attend the Section committee with your proxy", MADELEINE, "Let the committee rule",
         HELENE]


def test_the_winning_salon_answer_costs_helene_her_life(game):
    """One necklace answer: the stronger 1789 record is the weaker 1793 hand.

    Same gown, same letter, same proxy. Only the remark differs. Defending the
    Queen buys more standing in 1789 and leaves no influence to present the letter
    in 1793; mocking her does the reverse.
    """
    excess = [*POWER[:4], "\"Excess. A kingdom cannot eat diamonds.\"", *POWER[5:]]
    courtier = game().play(*POWER)  # one story per user: read it before the next
    c_player = _player(courtier.restored())
    assert not courtier.offered("Present her steward's letter")
    courtier.play("Let the committee rule")
    assert _case(courtier.restored(), "helene").ruling == "referral"

    critic = game().play(*excess)
    k_player = _player(critic.restored())
    assert critic.offered("Present her steward's letter")
    critic.play("Present her steward's letter", "Let the committee rule")

    assert c_player.influence("season_1789") > k_player.influence("season_1789")
    assert c_player.influence("late_1793") < k_player.influence("late_1793")
    assert _case(critic.restored(), "helene").ruling == "surveillance"
