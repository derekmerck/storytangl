"""Balance of Power through discovery, the Service, and JSON persistence."""
from pathlib import Path
import shutil
from uuid import UUID

import pytest

from tangl.core import Selector
from tangl.journal.fragments import ChoiceFragment, ContentFragment
from tangl.persistence import PersistenceManagerFactory
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.service import ServiceManager, world_registry
from tangl.service.response import DirectEdgeRequest
from tangl.story import Action, World
from tangl.vm import Ledger
from tangl.vm.dispatch import do_provision


WORLDS = Path(__file__).resolve().parents[3] / "worlds"


def propose(country: str, policy: str, level: str) -> list[str]:
    """From the Situation Room, by way of the country's hub, and back again."""
    return [f"Visit {country}", f"{policy}: {country}", f"Set to {level}",
            f"Back to {country}", "Return to the Situation Room"]


OPEN_CRISIS = ["Take the oath of office", *propose("Nicaragua", "Economic aid", "modest"),
               "End the year", "Receive the Soviet ambassador about Nicaragua"]
PREVAIL = [*OPEN_CRISIS, "Stand firm: escalate to a formal protest",
           "Stand firm: escalate to a trade embargo threat", "Stand firm: escalate to DEFCON 4"]


class Game:
    """Drive one story by choice text, as a reader would."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                 worlds: Path = WORLDS) -> None:
        monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [worlds])
        world_registry.clear_discovered_world_registries()
        World.clear_instances()
        self.service = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp_path))
        self.user = UUID(self.service.create_user(secret="bop").details["user_id"])
        self.envelope = self.service.create_story(user_id=self.user, world_id="balance_of_power")

    def choices(self) -> dict[str, ChoiceFragment]:
        return {f.text: f for f in self.envelope.fragments if isinstance(f, ChoiceFragment)}

    def play(self, *texts: str) -> "Game":
        for text in texts:
            choice = self.choices()[text]
            assert choice.available, text
            self.envelope = self.service.resolve_choice(user_id=self.user, request=DirectEdgeRequest(
                edge_id=choice.edge_id, payload=choice.activation_payload, as_of=choice.step))
        return self

    def ledger(self):
        return self.service.open_session(user_id=self.user)


def _bop(ledger: Ledger):
    """The facade as the cursor reads it: inside a crisis call, about that call's cause."""
    from balance_of_power.domain import Bop
    from tangl.story import invocation

    call = invocation(ledger.get_frame()._make_ctx())
    return Bop(ledger.graph, cause=call.args if call is not None else None)


def test_standing_firm_wins_and_the_world_moves(tmp_path, monkeypatch):
    """Prevailing leaves the world further your way than backing down in the same year.

    The comparison is with the same year played the other way, not with the opening:
    the rest of the world drifts too (Moscow's starting military aid, for one).
    """
    def year_ending(*moves: str):
        game = Game(tmp_path / str(len(moves)), monkeypatch).play(
            *OPEN_CRISIS, *moves, "Return to the Situation Room")
        with game.ledger() as session:
            return _bop(session.ledger)

    won = year_ending(*PREVAIL[len(OPEN_CRISIS):])
    (incident,) = won.locals["incidents"]
    assert incident["status"] == "prevailed" and incident["rung"] == 4
    assert won.policy("usa", "nicaragua", "economic_aid").level == 2
    assert won.year == 1990
    assert won.country("ussr").adventurousness < 1.0
    assert won.prestige("usa") > year_ending("Back down").prestige("usa")


def test_backing_down_countermands_and_emboldens_moscow(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(*OPEN_CRISIS, "Back down")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        policy = bop.policy("usa", "nicaragua", "economic_aid")
        assert (policy.level, policy.pending) == (0, None)
        assert bop.locals["incidents"][0]["status"] == "backed_down"
        assert bop.country("ussr").adventurousness > 1.0


def test_a_small_change_slips_through_without_a_crisis(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("Angola", "Economic aid", "token"), "End the year")
    assert "Return to the Situation Room" in game.choices()
    assert not any(text.startswith("Receive") for text in game.choices())
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.locals["incidents"] == []
        assert bop.policy("usa", "angola", "economic_aid").level == 1


def test_standing_firm_over_poland_ends_in_war(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("Poland", "Economic aid", "modest"), "End the year", "Receive the Soviet ambassador about Poland",
        "Stand firm: escalate to a formal protest", "Stand firm: escalate to a trade embargo threat",
        "Stand firm: escalate to DEFCON 4", "Stand firm: escalate to DEFCON 2")
    assert not any(choice.available for choice in game.choices().values())
    with game.ledger() as session:
        assert session.ledger.cursor.label == "war"


def test_each_challenged_change_is_its_own_incident(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        *PREVAIL, "Return to the Situation Room",
        *propose("Poland", "Economic aid", "token"), "End the year")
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
                        has_kind=type(bop.policy("usa", "poland", "economic_aid")))) ],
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
    assert incident["rung"] == 5 and len(incident["log"]) == 5


def test_codec_refuses_an_undeclared_name(monkeypatch):
    monkeypatch.syspath_prepend(str(WORLDS / "balance_of_power"))
    from balance_of_power.codec import _check_names

    with pytest.raises(ValueError, match="undeclared"):
        _check_names([{"text": "Raise", "conditions": ["usa.ready"], "effects": []}])


def test_a_full_term_reaches_the_verdict(tmp_path, monkeypatch):
    """Eight years, through replay, with values pinned at their bounds along the way."""
    year = ["End the year", "Return to the Situation Room"]
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office",
        *(step for level in ("token", "modest", "substantial")
          for step in (*propose("Angola", "Economic aid", level), *year)),
        *year * 5, "Leave office")
    assert any("History will remember" in getattr(f, "content", "")
               for f in game.envelope.fragments)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.over
        # Values pinned at a bound must stay float through JSON replay.
        assert all(isinstance(value, float) for c in bop.minors
                   for value in (c.alignment, c.stability, c.insurgency))


QUEUE = ["Take the oath of office", *propose("Nicaragua", "Economic aid", "modest"),
         *propose("Poland", "Economic aid", "token"), "End the year",
         "Receive the Soviet ambassador about Nicaragua"]


def test_a_queued_incident_waits_until_the_entered_one_ends(tmp_path, monkeypatch):
    """Each objection is its own call; the next is offered once the call before it returns."""
    game = Game(tmp_path, monkeypatch).play(*QUEUE)
    assert "Receive the Soviet ambassador about Poland" not in game.choices()
    game.play("Back down")
    assert "The crisis over Nicaragua" in _texts(game)
    with game.ledger() as session:
        assert session.ledger.cursor.label == "briefing", "deciding the crisis returns the call"
    assert "Receive the Soviet ambassador about Nicaragua" not in game.choices()
    game.play("Receive the Soviet ambassador about Poland")
    with game.ledger() as session:
        first, second = _bop(session.ledger).locals["incidents"]
        assert first["status"] == "backed_down" and second["status"] == "open"
        assert session.ledger.cursor.label == "stand"


def test_war_ends_the_game_even_with_incidents_queued(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("Poland", "Economic aid", "modest"),
        *propose("Nicaragua", "Arms to insurgents", "heavy weapons"), "End the year",
        "Receive the Soviet ambassador about Poland",
        "Stand firm: escalate to a formal protest", "Stand firm: escalate to a trade embargo threat",
        "Stand firm: escalate to DEFCON 4", "Stand firm: escalate to DEFCON 2")
    with game.ledger() as session:
        assert session.ledger.cursor.label == "war"
        statuses = [i["status"] for i in _bop(session.ledger).locals["incidents"]]
        assert statuses == ["war", "open"]


QUESTION = "Question Moscow's economic aid to Poland"


def test_questioning_a_soviet_move_reverses_the_roles(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office", "End the year", QUESTION)
    assert "categorically refuses" in _texts(game)
    game.play("Back down")
    assert "Moscow's increase in economic aid to Poland stands" in _texts(game)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        (incident,) = bop.locals["incidents"]
        assert (incident["challenger"], incident["respondent"]) == ("usa", "ussr")
        assert incident["status"] == "backed_down"
        policy = bop.policy("ussr", "poland", "economic_aid")
        assert (policy.level, policy.pending) == (incident["change"][1], None)


def test_two_incidents_share_one_scene_with_their_own_roles(tmp_path, monkeypatch):
    """An objection to the player, then, after a JSON restore, a question by the player."""
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("Nicaragua", "Economic aid", "modest"), "End the year",
        "Receive the Soviet ambassador about Nicaragua", "Back down")
    with game.ledger() as session:
        restored = Ledger.structure(Json.deserialize(Json.serialize(session.ledger.unstructure())))
    question = next(edge for edge in restored.cursor.edges_out(Selector(has_kind=Action))
                    if edge.text == QUESTION)
    restored.resolve_choice(question.uid)
    first, second = _bop(restored).locals["incidents"]
    assert (first["challenger"], first["status"]) == ("ussr", "backed_down")
    assert (second["challenger"], second["respondent"]) == ("usa", "ussr")
    assert _bop(restored).crisis is second and first["log"][-1] == "Washington backs down."


def test_insurgency_moves_with_arms_and_stability(monkeypatch):
    monkeypatch.syspath_prepend(str(WORLDS / "balance_of_power"))
    from balance_of_power import rules

    drift = rules.turn_drift([(1, 2, {"insurgency": 0.4, "alignment": 0.02}),
                              (-1, 3, {"insurgency": -0.1, "alignment": 0.04})])
    assert drift["insurgency"] == pytest.approx(0.8 - 0.3)
    assert drift["alignment"] == pytest.approx(0.04 - 0.12)
    damping, drag = rules.insurgency_pressure(6.0, 5.0, {"insurgency_damping": 0.08,
                                                         "insurgency_drag": 0.1})
    assert (damping, drag) == (pytest.approx(-0.4), pytest.approx(-0.6))


def test_arms_to_rebels_raise_insurgency_over_a_year(tmp_path, monkeypatch):
    def angola(*moves):
        game = Game(tmp_path / str(len(moves)), monkeypatch).play(
            "Take the oath of office", *moves, "End the year", "Return to the Situation Room")
        with game.ledger() as session:
            return _bop(session.ledger).country("angola").insurgency

    assert angola(*propose("Angola", "Arms to insurgents", "light weapons")) > angola()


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


def test_each_side_weighs_its_own_stake_against_the_other(tmp_path, monkeypatch):
    """Moscow defends its Polish aid by what it is worth to Moscow, against Washington's stake."""
    monkeypatch.syspath_prepend(str(WORLDS / "balance_of_power"))
    from balance_of_power import rules

    game = Game(tmp_path, monkeypatch).play("Take the oath of office", "End the year", QUESTION)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        incident = bop.locals["incidents"][0]
        stakes, top, nerve = incident["stakes"], bop.top_rung, bop._nerve(bop.computer)
        # Poland is in the Soviet sphere under a Soviet nuclear treaty.
        assert stakes["ussr"] > stakes["usa"]
        assert rules.decision_margin(stakes["ussr"], stakes["usa"], top, top, nerve, 0, bop.rules) > 0
        assert rules.decision_margin(stakes["usa"], stakes["ussr"], top, top, nerve, 0, bop.rules) < 0
        assert incident["status"] == "open" and incident["rung"] == top - 1


def _copy_world(tmp_path: Path) -> Path:
    worlds = tmp_path / "worlds"
    shutil.copytree(WORLDS / "balance_of_power", worlds / "balance_of_power")
    return worlds


def test_moscow_respects_a_shorter_level_table(tmp_path, monkeypatch):
    worlds = _copy_world(tmp_path)
    policies = worlds / "balance_of_power" / "content" / "policies.yaml"
    policies.write_text(policies.read_text().replace(
        "levels: [none, small arms, light weapons, heavy weapons, advisers, an army]",
        "levels: [none, small arms]"))
    game = Game(tmp_path / "store", monkeypatch, worlds).play("Take the oath of office", "End the year")
    assert "Return to the Situation Room" in game.choices()


def test_the_codec_refuses_a_gap_in_the_ladder(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(WORLDS / "balance_of_power"))
    from balance_of_power.codec import lower

    content = _copy_world(tmp_path) / "balance_of_power" / "content"
    crisis = content / "crisis.yaml"
    crisis.write_text("\n".join(line for line in crisis.read_text().splitlines()
                                if not line.lstrip().startswith('"8":')))
    with pytest.raises(ValueError, match="without gaps"):
        lower(content)


@pytest.mark.parametrize("file, old, new, match", [
    ("nations.yaml", "  angola:\n", "  angola:\n    map_region: poland\n", "both claim map region poland"),
    ("views.yaml", "labels: [soviet-ally, leans-moscow, neutral, leans-washington, american-ally]",
     "labels: [soviet-ally, neutral, american-ally]", "one more label than bounds"),
])
def test_the_codec_refuses_a_malformed_map_declaration(tmp_path, monkeypatch, file, old, new, match):
    monkeypatch.syspath_prepend(str(WORLDS / "balance_of_power"))
    from balance_of_power.codec import lower

    content = _copy_world(tmp_path) / "balance_of_power" / "content"
    path = content / file
    assert path.read_text().count(old) == 1
    path.write_text(path.read_text().replace(old, new))
    with pytest.raises(ValueError, match=match):
        lower(content)


def _texts(game):
    # Media fragments are content fragments too, carrying a resource rather than text.
    return " ".join(f.content for f in game.envelope.fragments
                    if isinstance(f, ContentFragment) and isinstance(f.content, str))


def test_moscow_speaks_from_crawfords_reply_grammar(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(*OPEN_CRISIS)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        objection = bop.locals["incidents"][0]["log"][0]
        subject, graded, *_ = bop.data["replies"]["objection"]
        assert any(objection.startswith(word.strip()) for word in subject["any"])
        assert any(word in objection for word in graded["graded"])
    assert "Prestige at risk:" in _texts(game) and "Soviet interest" in _texts(game)


def test_the_same_play_gives_the_same_game(tmp_path, monkeypatch):
    def logs(run):
        game = Game(tmp_path / run, monkeypatch).play(*PREVAIL)
        with game.ledger() as session:
            return _bop(session.ledger).locals["incidents"][0]["log"]

    assert logs("a") == logs("b")


def test_standing_firm_moves_sphere_tension_and_integrity(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(*PREVAIL)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.country("nicaragua").sphere > 0
        assert bop.tension > 80 and bop.nastiness > 16
        assert bop.country("ussr").integrity < 127 and bop.country("usa").integrity == 127


def test_an_accident_can_start_the_war(tmp_path, monkeypatch):
    worlds = _copy_world(tmp_path)
    rules_file = worlds / "balance_of_power" / "content" / "rules.yaml"
    rules_file.write_text(rules_file.read_text().replace(
        'accident_weights: {"4": 2, "3": 8, "2": 16}', 'accident_weights: {"8": 100000}'))
    game = Game(tmp_path / "store", monkeypatch, worlds).play(
        *OPEN_CRISIS, "Stand firm: escalate to a formal protest")
    assert "a flock of geese" in _texts(game)
    assert "Nobody chose this war." in _texts(game) and "Neither side" not in _texts(game)
    with game.ledger() as session:
        assert session.ledger.cursor.label == "war"


def test_prestige_at_risk_is_what_backing_down_costs(tmp_path, monkeypatch):
    """Near the bounds the preview must clamp as settlement does (Poland leans hard to Moscow)."""
    year = ["Return to the Situation Room"]
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("Poland", "Economic aid", "token"), "End the year",
        "Receive the Soviet ambassador about Poland", "Stand firm: escalate to a formal protest",
        "Stand firm: escalate to a trade embargo threat", "Stand firm: escalate to DEFCON 4",
        "Back down", *year, *propose("Poland", "Economic aid", "token"), "End the year",
        "Receive the Soviet ambassador about Poland", "Stand firm: escalate to a formal protest",
        "Stand firm: escalate to a trade embargo threat")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        shown, before = bop.prestige_at_risk, bop.prestige("usa")
    game.play("Back down")
    with game.ledger() as session:
        assert before - _bop(session.ledger).prestige("usa") == shown


def test_objections_weigh_one_treaty_snapshot(tmp_path, monkeypatch):
    """Cutting a treaty in the same year must not change the stake of another proposal."""
    def stakes(order: str):
        worlds = _copy_world(tmp_path / order)
        if order == "treaty_first":
            policies = worlds / "balance_of_power" / "content" / "policies.yaml"
            text = policies.read_text()
            head, treaty = text.split("treaty:\n", 1)
            policies.write_text("treaty:\n" + treaty.rstrip() + "\n" + head)
        game = Game(tmp_path / order / "store", monkeypatch, worlds).play(
            "Take the oath of office", *propose("Poland", "Economic aid", "token"),
            *propose("Poland", "Treaty ties", "none"), "End the year")
        with game.ledger() as session:
            return _bop(session.ledger).locals["incidents"][0]["stakes"]

    assert stakes("aid_first") == stakes("treaty_first")


def test_advisors_speak_their_own_lines_beside_their_own_faces(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("Poland", "Economic aid", "token"), "End the year",
        "Receive the Soviet ambassador about Poland")
    fragments = game.envelope.fragments
    lines = {f.speaker_id: f.content for f in fragments if type(f).__name__ == "AttributedFragment"}
    faces = {str(f.speaker_id): f.content.label if hasattr(f.content, "label") else f.content
             for f in fragments if getattr(f, "media_role", None) == "dialog_im"}
    assert len(lines) == 4 and set(lines) == set(faces), "each line pairs with its speaker's face"
    with game.ledger() as session:
        bop = _bop(session.ledger)
        catalog = bop.data["advisors"]
        assert set(lines.values()) <= set(catalog["lines"])
        assert len(set(lines.values())) > 1, "the biases should disagree over Poland"
        assert sorted(bop.advice(key) for key in catalog["advisors"]) == sorted(lines.values())


def test_advisors_fall_silent_once_the_crisis_ends(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(*OPEN_CRISIS, "Back down")
    assert not [f for f in game.envelope.fragments if type(f).__name__ == "AttributedFragment"]


def test_the_level_of_play_changes_the_rules(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office as an expert (advisors you cannot trust)")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.locals["level"] == "expert" and bop.nastiness == 32
        assert bop.rules["advisor_noise"] > 0 and bop.rules["computer_moves"] == 4
        bop.set_level("beginner")
        assert bop.rules["computer_moves"] == 2, "the same facade sees the new level"


def test_the_computer_keeps_to_its_budgets_and_treaties(tmp_path, monkeypatch):
    year = ["End the year", "Return to the Situation Room"]
    game = Game(tmp_path, monkeypatch).play("Take the oath of office", *year * 7)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        start = bop.data["policies"]["treaty"]["initial"]["ussr"]
        for ptype, budget in bop.rules["budgets"].items():
            assert sum(bop.policy("ussr", c.label, ptype).level for c in bop.minors) <= budget
        for country, level in start.items():
            assert bop.policy("ussr", country, "treaty").level >= level


def test_the_advisor_portraits_match_their_manifest():
    import hashlib, json

    media = WORLDS / "balance_of_power" / "media"
    manifest = json.loads((media / "manifest.json").read_text())
    for asset in manifest["assets"].values():
        data = (media / "images" / asset["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == asset["sha256"]


def test_the_map_plate_is_generated_from_the_chain_codes(monkeypatch):
    """The committed plate must be exactly what the chain codes and nations draw."""
    monkeypatch.syspath_prepend(str(WORLDS / "balance_of_power"))
    from balance_of_power import worldmap

    world = WORLDS / "balance_of_power"
    plate = (world / "media" / "images" / "world_map.svg").read_text()
    assert worldmap.build(world) == plate, "rerun python -m balance_of_power.worldmap"
    for region, role in (("usa", "principal"), ("soviet_union", "principal"),
                         ("nicaragua", "contested"), ("poland", "contested"),
                         ("cuba", "backdrop")):
        assert f'<g id="{region}" class="country {role}">' in plate


def test_the_map_view_names_each_region_with_a_semantic_label(tmp_path, monkeypatch):
    def rows(game):
        (kv,) = [f for f in game.envelope.fragments if type(f).__name__ == "KvFragment"]
        return {row.presentation_hints["region"]: row.presentation_hints["label"] for row in kv.content}

    game = Game(tmp_path, monkeypatch).play("Take the oath of office", "Study the map")
    (plate,) = [f for f in game.envelope.fragments if getattr(f, "media_role", None) == "map_im"]
    assert plate.presentation_handle == "world"  # the plate the close-up tags name
    relations = rows(game)
    assert set(relations) == {"nicaragua", "angola", "poland", "philippines"}
    assert relations["poland"] == "leans-moscow" and relations["philippines"] == "leans-washington"
    game.play("Show the map by insurgency")
    assert rows(game)["angola"] == "guerrilla-war"
    tags = {c.text: c.tags for c in game.envelope.fragments if isinstance(c, ChoiceFragment)}
    assert tags["Visit Angola"] == {"ui:plate:world:angola"}
    game.play("Visit Angola")
    assert "**Angola**, africa." in _texts(game) and "insurgency: guerrilla war" in _texts(game)



@pytest.mark.parametrize("navigation", ["sponsored", "stamped"])
def test_one_setting_is_reached_by_place_or_by_policy(tmp_path, monkeypatch, navigation):
    """Both indexes lead to the same setting page, whichever way the codec lowers them."""
    worlds = _copy_world(tmp_path)
    rules = worlds / "balance_of_power" / "content" / "rules.yaml"
    rules.write_text(rules.read_text().replace("navigation: sponsored", f"navigation: {navigation}"))
    game = Game(tmp_path / "store", monkeypatch, worlds).play("Take the oath of office")
    assert {"Visit Angola", "Visit Nicaragua", "Visit Poland", "Visit the Philippines",
            "Set policies"} <= set(game.choices())

    def offered(*path: str) -> UUID:
        """The page "Economic aid: Angola" leads to, as offered (menus rebuild each visit)."""
        edge_id = game.play(*path).choices()["Economic aid: Angola"].edge_id
        with game.ledger() as session:
            return session.ledger.graph.get(edge_id).successor.uid

    assert offered("Visit Angola") == offered("Return to the Situation Room", "Set policies",
                                              "Economic aid")
    game.play("Economic aid: Angola", "Set to modest", "Back to Angola")
    assert "Economic aid: American none (changing to modest)" in _texts(game)
    game.play("Economic aid: Angola", "Back to economic aid")
    assert "Angola: American none (changing to modest)" in _texts(game)



def test_a_setting_page_keeps_its_subject_whatever_the_client_sends(tmp_path, monkeypatch):
    """A self-loop is not an entry: a payload naming another country does not rebind the page."""
    game = Game(tmp_path, monkeypatch).play("Take the oath of office", "Visit Angola",
                                            "Economic aid: Angola")
    choice = game.choices()["Set to modest"]
    game.envelope = game.service.resolve_choice(user_id=game.user, request=DirectEdgeRequest(
        edge_id=choice.edge_id, payload={"active_nation": "poland", "active_policy": "treaty"},
        as_of=choice.step))
    assert "**Economic aid to Angola.** American: none (changing to modest)." in _texts(game)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.policy("usa", "angola", "economic_aid").pending == 2
        assert bop.policy("usa", "poland", "economic_aid").pending is None
        assert bop.policy("usa", "poland", "treaty").pending is None
        assert not {"active_nation", "active_policy"} & set(session.ledger.cursor.parent.locals), \
            "a page's subject stays on the page, never in the scene"


@pytest.mark.parametrize(("navigation", "refusal"), [
    ("stamped", "Stale choice"),
    ("sponsored", "Stale choice"),
])
def test_an_old_offer_does_not_act_on_the_pages_new_subject(tmp_path, monkeypatch, navigation,
                                                            refusal):
    """The reader saw Angola's offer; replaying it once the page shows Poland is refused.

    The sponsored page keeps one id per level on every visit, so cursor alone cannot
    tell; the step of the page the reader answered can, in both navigations alike.
    """
    worlds = _copy_world(tmp_path)
    rules = worlds / "balance_of_power" / "content" / "rules.yaml"
    rules.write_text(rules.read_text().replace("navigation: sponsored", f"navigation: {navigation}"))
    game = Game(tmp_path / "store", monkeypatch, worlds).play(
        "Take the oath of office", "Visit Angola", "Economic aid: Angola")
    angola = game.choices()["Set to modest"]
    game.play("Back to Angola", "Return to the Situation Room", "Visit Poland",
              "Economic aid: Poland")
    with pytest.raises(ValueError, match=refusal):
        game.service.resolve_choice(user_id=game.user, request=DirectEdgeRequest(
            edge_id=angola.edge_id, payload=angola.activation_payload, as_of=angola.step))
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.policy("usa", "poland", "economic_aid").pending is None
        assert bop.policy("usa", "angola", "economic_aid").pending is None
    game.play("Set to modest")
    with game.ledger() as session:
        assert _bop(session.ledger).policy("usa", "poland", "economic_aid").pending == 2


def test_only_ending_the_year_changes_the_world(tmp_path, monkeypatch):
    """Moving between pages and picking levels are steps of the story; only proposals move."""
    def world(bop):
        return ({c.label: (c.alignment, c.stability, c.insurgency) for c in bop.minors},
                {p.label: (p.integrity, p.adventurousness) for p in bop.principals},
                {key: bop.locals[key] for key in ("year", "tension", "nastiness", "incidents", "news")},
                {p.label: p.level for p in bop._policies()})

    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        before = world(_bop(session.ledger))
    game.play(*propose("Angola", "Destabilization", "riots"), "Set policies", "Treaty ties",
              "Treaty ties: Poland", "Set to nuclear defense", "Back to treaty ties",
              "Return to the Situation Room", "Study the map", "Visit Nicaragua",
              "Economic aid: Nicaragua", "Set to massive", "Set to none")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert world(bop) == before
        assert {p.label: p.pending for p in bop._policies() if p.pending is not None} == {
            "usa_destabilization_angola": 3, "usa_treaty_poland": 5}

FIRM = ["Stand firm: escalate to a formal protest", "Stand firm: escalate to a trade embargo threat",
        "Stand firm: escalate to DEFCON 4"]


def test_destabilization_moscow_cannot_stop_ends_in_a_coup(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("Angola", "Destabilization", "riots"), "End the year",
        "Receive the Soviet ambassador about Angola", *FIRM,
        "Return to the Situation Room")
    assert "Coup d'état in Angola. The new government looks to Washington." in _texts(game)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        angola = bop.country("angola")
        assert angola.history == [{"year": 1989, "event": "coup", "toward": "usa"}]
        assert angola.alignment >= 0.3 and angola.stability == 5.0
        # Moscow's ties end, and its broken treaty costs it integrity.
        assert bop.policy("ussr", "angola", "treaty").level == 0
        assert bop.policy("ussr", "angola", "economic_aid").level == 0
        assert bop.computer.integrity < 127
        # Destabilization is this year's work, not a standing policy.
        assert bop.policy("usa", "angola", "destabilization").level == 0
    game.play("Visit Angola")
    assert "Changes of government: a coup in 1989, toward Washington." in _texts(game)


def test_pressure_nicaragua_cannot_resist_finlandizes_it(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("Nicaragua", "Diplomatic pressure", "a diplomatic offensive"),
        "End the year",
        "Receive the Soviet ambassador about Nicaragua", *FIRM,
        "Stand firm: escalate to DEFCON 2",
        "Return to the Situation Room")
    assert "Nicaragua bows to pressure from Washington." in _texts(game)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        nicaragua = bop.country("nicaragua")
        assert nicaragua.history == [{"year": 1989, "event": "finlandization", "toward": "usa"}]
        assert nicaragua.alignment > 0
        assert bop.policy("usa", "nicaragua", "pressure").level == 0


def test_rebels_take_power_when_they_outgrow_the_government(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        angola = bop.country("angola")
        angola.insurgency, angola.stability = 9.0, 3.0
        bop.close_year()
        assert angola.history == [{"year": 1989, "event": "revolution", "toward": "usa"}]
        assert angola.insurgency == 0.0 and angola.alignment >= 0.3
        # The rebels Washington armed are the government now.
        assert bop.policy("usa", "angola", "arms_to_insurgents").level == 0
        assert "Rebels take power in Angola. The new government looks to Washington." in bop.report


@pytest.mark.parametrize("label, old_camp, new_camp", [("angola", "ussr", "usa"),
                                                       ("philippines", "usa", "ussr")])
def test_unbacked_rebels_turn_the_country_against_its_camp(tmp_path, monkeypatch,
                                                           label, old_camp, new_camp):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        country = bop.country(label)
        for principal in bop.principals:
            bop.policy(principal.label, label, "arms_to_insurgents").level = 0
        bop.policy(old_camp, label, "treaty").level = 3
        country.insurgency, country.stability = 9.0, 3.0
        bop.close_year()
        assert country.history == [{"year": 1989, "event": "revolution", "toward": new_camp}]
        assert country.alignment * bop.country(new_camp).side >= 0.3
        # Nobody's rebels won, but the old camp's ties end and its broken treaty costs it.
        assert bop.policy(old_camp, label, "treaty").level == 0
        assert bop.country(old_camp).integrity < bop.country(new_camp).integrity


def test_one_fall_does_not_decide_another_in_the_same_year(tmp_path, monkeypatch):
    """Angola's coup costs Moscow integrity, but not before Nicaragua weighs its protector."""
    def nicaragua(order: str):
        worlds = _copy_world(tmp_path / order)
        if order == "angola_first":
            nations = worlds / "balance_of_power" / "content" / "nations.yaml"
            text = nations.read_text()
            head, rest = text.split("  nicaragua:\n", 1)
            block, tail = rest.split("  angola:\n", 1)
            angola, after = tail.split("  poland:\n", 1)
            nations.write_text(head + "  angola:\n" + angola + "  nicaragua:\n" + block
                               + "  poland:\n" + after)
        game = Game(tmp_path / order / "store", monkeypatch, worlds).play("Take the oath of office")
        with game.ledger() as session:
            bop = _bop(session.ledger)
            assert [c.label for c in bop.minors][:2] == (
                ["angola", "nicaragua"] if order == "angola_first" else ["nicaragua", "angola"])
            bop.policy("usa", "angola", "destabilization").level = 5
            for label in ("angola", "nicaragua"):  # Moscow's word is at stake in both
                bop.policy("ussr", label, "treaty").level = 5
            bop.policy("usa", "nicaragua", "pressure").level = 4  # Moscow's full word holds
            bop.close_year()
            assert bop.country("angola").history[0]["event"] == "coup"
            return bop.country("nicaragua").history

    assert nicaragua("nicaragua_first") == nicaragua("angola_first") == []


def test_passive_play_topples_no_government(tmp_path, monkeypatch):
    """The opening years stay as they were: only the player's levers bring governments down.

    Played through the annual choices, so the computer's own proposals are in force.
    """
    year = ["End the year", "Return to the Situation Room"]
    game = Game(tmp_path, monkeypatch).play("Take the oath of office", *year * 8)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.year == 1997
        assert all(country.history == [] for country in bop.minors)


# -- Part 4b: military intervention ---------------------------------------------------


def _troops(bop, sponsor: str, target: str, side: str) -> int:
    return bop.policy(sponsor, target, f"intervention_{side}").level


def test_troops_need_a_treaty_or_a_border_to_carry_them(tmp_path, monkeypatch):
    """No treaty, no troops for a government; a defense treaty carries 100,000, not 500,000."""
    def levels(game):
        return [text for text in game.choices() if text.startswith("Set to")]

    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", "Visit Angola", "Intervention for the government: Angola")
    assert levels(game) == []
    game.play("Back to Angola", "Intervention for the rebels: Angola")
    assert levels(game) == ["Set to 1,000 troops", "Set to 5,000 troops"]  # no border
    game.play("Back to Angola", "Return to the Situation Room", "Visit the Philippines",
              "Intervention for the government: the Philippines")
    assert levels(game)[-1] == "Set to 100,000 troops"
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.cap("ussr", "poland", "intervention_rebels") == 5  # across its border


def test_every_side_keeps_its_troops_under_the_ceiling(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        for target in ("philippines", "angola"):
            bop.policy("usa", target, "treaty").level = 5
        assert bop.can_set("usa", "philippines", "intervention_government", 5)
        bop.set_policy("usa", "philippines", "intervention_government", 5)   # 500,000 men
        assert not bop.can_set("usa", "angola", "intervention_government", 5)
        assert bop.can_set("usa", "angola", "intervention_government", 4)    # 100,000 more fits


def test_troops_for_a_government_hold_off_its_rebels(tmp_path, monkeypatch):
    def angola(troops: int):
        game = Game(tmp_path / str(troops), monkeypatch).play("Take the oath of office")
        with game.ledger() as session:
            bop = _bop(session.ledger)
            bop.policy("ussr", "angola", "intervention_government").level = troops
            bop.close_year()
            country = bop.country("angola")
            return country.stability, country.insurgency

    (held, rebels), (alone, rebels_alone) = angola(2), angola(0)
    assert held > alone and rebels < rebels_alone


def test_troops_on_both_sides_mean_the_superpowers_are_fighting(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        bop.policy("ussr", "angola", "intervention_government").level = 1
        bop.policy("usa", "angola", "intervention_rebels").level = 1
        bop.close_year()
        assert "American and Soviet troops are fighting in Angola." in bop.report
        # At the limit when the year closed, less one year's fading.
        assert bop.tension == 127 - bop.rules["tension_decay"]
        assert bop.nastiness == 127 - bop.rules["nastiness_decay"]


def test_troops_one_treaty_no_longer_carries_come_home(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        bop.policy("usa", "philippines", "intervention_government").level = 4
        bop.policy("usa", "philippines", "treaty").level = 3   # down to military bases
        bop.close_year()
        assert _troops(bop, "usa", "philippines", "government") == 2
        assert "Washington withdraws troops from the Philippines: 5,000 troops." in bop.report


def test_after_a_revolution_the_troops_change_sides(tmp_path, monkeypatch):
    """The rebels' troops now guard the government, under a treaty that carries them;
    the old government's troops now back the old regime (Crawford)."""
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        angola = bop.country("angola")
        angola.insurgency, angola.stability = 9.0, 3.0
        bop.policy("usa", "angola", "intervention_rebels").level = 2
        bop.policy("ussr", "angola", "intervention_government").level = 1
        bop.close_year()
        assert angola.history == [{"year": 1989, "event": "revolution", "toward": "usa"}]
        assert _troops(bop, "usa", "angola", "government") == 2
        assert _troops(bop, "usa", "angola", "rebels") == 0
        assert bop.policy("usa", "angola", "treaty").level == 3   # bases carry 5,000 men
        assert _troops(bop, "ussr", "angola", "rebels") == 1
        assert _troops(bop, "ussr", "angola", "government") == 0


def test_moscow_sends_troops_to_a_friend_its_rebels_are_beating(tmp_path, monkeypatch):
    """Crawford's computer defends a friendly government, as far as its treaty carries troops."""
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        angola = bop.country("angola")
        angola.insurgency, angola.stability = 8.0, 3.0
        bop.advance()
        assert bop.policy("ussr", "angola", "intervention_government").pending == 2  # bases carry 2


def test_troops_no_treaty_carries_have_no_effect_that_year(tmp_path, monkeypatch):
    """Propose a treaty and troops, then withdraw the treaty: the troops come home first."""
    def angola(troops: bool):
        game = Game(tmp_path / str(troops), monkeypatch).play("Take the oath of office")
        with game.ledger() as session:
            bop = _bop(session.ledger)
            if troops:
                bop.set_policy("usa", "angola", "treaty", 5)
                bop.set_policy("usa", "angola", "intervention_government", 5)
                bop.set_policy("usa", "angola", "treaty", 0)   # changed our mind
            bop.close_year()
            country = bop.country("angola")
            return (country.stability, country.insurgency, country.alignment,
                    _troops(bop, "usa", "angola", "government"))

    assert angola(True) == angola(False)


def test_a_clash_emboldens_every_government_check_alike(tmp_path, monkeypatch):
    """A clash in Angola raises nastiness before any country is weighed, whatever the order."""
    def philippines(order: str):
        worlds = _copy_world(tmp_path / order)
        if order == "philippines_first":
            nations = worlds / "balance_of_power" / "content" / "nations.yaml"
            head, rest = nations.read_text().split("  nicaragua:\n", 1)
            others, last = rest.split("  philippines:\n", 1)
            nations.write_text(head + "  philippines:\n" + last.rstrip("\n") + "\n"
                               + "  nicaragua:\n" + others)
        game = Game(tmp_path / order / "store", monkeypatch, worlds).play("Take the oath of office")
        with game.ledger() as session:
            bop = _bop(session.ledger)
            assert (bop.minors[0].label == "philippines") == (order == "philippines_first")
            bop.policy("ussr", "angola", "intervention_government").level = 1
            bop.policy("usa", "angola", "intervention_rebels").level = 1
            bop.policy("ussr", "philippines", "pressure").level = 4
            bop.close_year()
            return bop.country("philippines").history

    assert philippines("authored") == philippines("philippines_first")


# -- Part 4c: military aid, and how policies are named ------------------------------


def test_a_government_takes_only_the_military_aid_its_lean_allows(tmp_path, monkeypatch):
    def offered(country: str) -> list[str]:
        game.play(f"Visit {country}", f"Military aid: {country}")
        levels = [text for text in game.choices() if text.startswith("Set to")]
        game.play(f"Back to {country}", "Return to the Situation Room")
        return levels

    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    assert offered("Nicaragua") == []                                   # leans to Moscow
    assert offered("Angola") == ["Set to $20 million", "Set to $100 million"]   # nearly neutral
    assert offered("the Philippines")[-1] == "Set to $2 billion"        # a friend


def test_a_government_that_cools_refuses_the_aid(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        bop.policy("ussr", "philippines", "military_aid").level = 2
        bop.close_year()
        assert bop.policy("ussr", "philippines", "military_aid").level == 0
        assert "Moscow scales back military aid to the Philippines: none." in bop.report


def test_after_a_revolution_arms_for_the_rebels_become_military_aid(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        angola = bop.country("angola")
        angola.insurgency, angola.stability = 9.0, 3.0
        bop.close_year()
        assert angola.history[-1]["event"] == "revolution"
        # Washington's arms for the rebels now arm the government ...
        assert bop.policy("usa", "angola", "military_aid").level == 1
        assert bop.policy("usa", "angola", "arms_to_insurgents").level == 0
        # ... and Moscow's army for the old government arms the old regime.
        assert bop.policy("ussr", "angola", "arms_to_insurgents").level == 3
        assert bop.policy("ussr", "angola", "military_aid").level == 0


def test_moscow_arms_a_friend_its_rebels_are_pressing(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        bop.country("nicaragua").insurgency = 8.0
        bop.advance()
        assert bop.policy("ussr", "nicaragua", "military_aid").pending > 2


def test_each_policy_reads_with_its_own_preposition(tmp_path, monkeypatch):
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", *propose("the Philippines", "Treaty ties", "nuclear defense"),
        "Visit Angola", "Destabilization: Angola")
    assert "**Destabilization of Angola.**" in _texts(game)
    game.play("Back to Angola", "Return to the Situation Room", "End the year")
    assert "Washington settles treaty ties with the Philippines at nuclear defense." in _texts(game)


def test_a_deployment_nothing_carries_is_held_before_moscow_weighs_it(tmp_path, monkeypatch):
    """Propose a treaty and troops, then cancel the treaty: no crisis over troops that cannot go."""
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", "Visit Angola",
        "Treaty ties: Angola", "Set to nuclear defense", "Back to Angola",
        "Intervention for the government: Angola", "Set to 500,000 troops", "Back to Angola",
        "Treaty ties: Angola", "Set to none", "Back to Angola",
        "Return to the Situation Room", "End the year")
    assert "Receive the Soviet ambassador about Angola" not in game.choices()
    assert ("Nothing carries Washington's intervention for the government in Angola; "
            "it is held at none.") in _texts(game)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert bop.locals["incidents"] == []
        troops = bop.policy("usa", "angola", "intervention_government")
        assert (troops.level, troops.pending) == (0, None)


def test_an_objection_lapses_when_its_deployment_loses_its_treaty(tmp_path, monkeypatch):
    """Back down over the treaty, and the queued crisis over the troops it carried lapses."""
    game = Game(tmp_path, monkeypatch).play(
        "Take the oath of office", "Visit Poland",
        "Treaty ties: Poland", "Set to nuclear defense", "Back to Poland",
        "Intervention for the government: Poland", "Set to 500,000 troops", "Back to Poland",
        "Return to the Situation Room", "End the year")
    with game.ledger() as session:
        statuses = [(i["policy_type"], i["status"]) for i in _bop(session.ledger).locals["incidents"]]
        assert statuses == [("treaty", "open"), ("intervention_government", "open")]
    game.play("Receive the Soviet ambassador about Poland", "Back down")
    assert "Receive the Soviet ambassador about Poland" not in game.choices()
    assert ("Nothing carries Washington's intervention for the government in Poland; "
            "it is held at none.") in _texts(game)
    with game.ledger() as session:
        bop = _bop(session.ledger)
        assert [i["status"] for i in bop.locals["incidents"]] == ["backed_down", "lapsed"]
        troops = bop.policy("usa", "poland", "intervention_government")
        assert (troops.level, troops.pending) == (0, None)


def test_budgets_limit_what_moscow_proposes_not_what_it_inherits(tmp_path, monkeypatch):
    """A revolution can leave Moscow over its military aid budget; it keeps the aid and
    proposes no more until it is back under."""
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        philippines = bop.country("philippines")
        philippines.insurgency, philippines.stability = 9.0, 3.0
        bop.policy("ussr", "philippines", "arms_to_insurgents").level = 3
        bop.close_year()
        assert philippines.history[-1]["event"] == "revolution"

        def held() -> int:
            return sum(bop.policy("ussr", c.label, "military_aid").level for c in bop.minors)

        budget = bop.rules["budgets"]["military_aid"]
        assert held() > budget                     # inherited, not chosen
        bop.country("nicaragua").insurgency = 6.0  # a friend Moscow would otherwise arm, short of revolt
        bop.advance()
        assert not any(p.pending is not None and p.pending > p.level
                       for p in bop._policies()
                       if p.sponsor_label == "ussr" and p.policy_type == "military_aid")
        bop.close_year()
        assert held() > budget                     # and kept


def test_a_coup_sends_the_losers_troops_and_aid_home(tmp_path, monkeypatch):
    """Within their caps when the year closes, cut back once the government falls: the
    loser's treaty ends, so its troops go, and the new lean refuses its aid."""
    game = Game(tmp_path, monkeypatch).play("Take the oath of office")
    with game.ledger() as session:
        bop = _bop(session.ledger)
        angola = bop.country("angola")
        bop.policy("ussr", "angola", "intervention_government").level = 1   # bases carry it
        assert bop.policy("ussr", "angola", "military_aid").level == 3      # its lean allows 3
        bop.policy("usa", "angola", "destabilization").level = 5
        angola.stability = 2.0
        bop.close_year()
        assert angola.history[-1] == {"year": 1989, "event": "coup", "toward": "usa"}
        assert bop.policy("ussr", "angola", "intervention_government").level == 0
        assert bop.policy("ussr", "angola", "military_aid").level == 0
        assert "Moscow withdraws troops from Angola: none." in bop.report
        assert "Moscow scales back military aid to Angola: none." in bop.report
