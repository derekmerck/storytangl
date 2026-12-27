"""World-owned command scripts exercised through the real CLI adapter."""

from __future__ import annotations

import io
from pathlib import Path
import re
import shutil

import pytest
import yaml

from tangl.cli.app import StoryTanglCLI
from tangl.loaders import WorldBundle
from tangl.mechanics.demographics import NameBank
from tangl.persistence import PersistenceManagerFactory
from tangl.service import build_service_manager
from tangl.service.world_registry import clear_discovered_world_registries
from tangl.story import World


WORLDS_DIR = Path(__file__).resolve().parents[3] / "worlds"


@pytest.fixture(autouse=True)
def reset_worlds() -> None:
    clear_discovered_world_registries()
    World.clear_instances()
    yield
    World.clear_instances()
    clear_discovered_world_registries()


def _run_script(script: Path) -> str:
    """Run one command script and fail on errors reported through cmd2."""

    errors: list[str] = []

    def record_error(message: object = "", **_kw: object) -> None:
        errors.append(str(message))

    manager = build_service_manager(PersistenceManagerFactory.native_in_mem())
    app = StoryTanglCLI(service_manager=manager, terminal_style="plain")
    app.stdout = io.StringIO()
    app.perror = record_error  # type: ignore[method-assign]
    app.onecmd_plus_hooks("create_user world-witness")
    app.stdout.seek(0)
    app.stdout.truncate(0)

    app.onecmd_plus_hooks(f"run_script {script}")
    if errors:
        pytest.fail(f"cmd2 errors while running {script}:\n" + "\n".join(errors))
    return app.stdout.getvalue()


def _run_world_script(world_id: str) -> str:
    """Run one world-owned command script through cmd2's script command."""

    return _run_script(WORLDS_DIR / world_id / "cli_witness.txt")


def _proof_class(world_id: str) -> str:
    bundle = WorldBundle.load(WORLDS_DIR / world_id)
    return str(bundle.manifest.metadata["proof_class"])


def test_credential_gate_cli_witness_reaches_declared_ending() -> None:
    transcript = _run_world_script("credential_gate")

    assert _proof_class("credential_gate") == "finite"
    assert "Tomas Vey steps forward." in transcript
    assert "Shift complete: 3 of 3 calls correct." in transcript
    assert "The last traveler clears the counter." in transcript
    assert transcript.rstrip().endswith("No available choices.")


def test_world_script_runner_surfaces_cmd2_errors(tmp_path: Path) -> None:
    script = tmp_path / "invalid-cli-witness.txt"
    script.write_text("not_a_storytangl_command\n", encoding="utf-8")

    with pytest.raises(pytest.fail.Exception, match="not a recognized command"):
        _run_script(script)


def test_adventure_sandbox_cli_witness_remains_open_and_coherent() -> None:
    transcript = _run_world_script("adventure_sandbox_slice")

    assert _proof_class("adventure_sandbox_slice") == "open-ended"
    assert "You are inside a building, a well house for a large spring." in transcript
    assert transcript.count("You are standing at the end of a road") >= 3
    final_road = transcript.rsplit("You are standing at the end of a road", 1)[1]
    assert "Choices:" in final_road
    assert "5. Wait" in final_road
    assert "Time:" in final_road


def test_concept_naming_cli_witness_introduces_and_remembers_provider() -> None:
    transcript = _run_world_script("concept_naming_demo")
    before = transcript.index("the blonde girl approaches at Market Square.")
    intro = transcript.index("Hi, I am Rin.")
    after = transcript.index("Rin smiles.")
    choice = transcript.index("Say hi to Rin")
    later = transcript.index("Hello again, Rin.")
    assert before < intro < after < choice < later
    assert "You find an old sword." in transcript
    assert "Its inscription reads Dawnblade of the East." in transcript
    assert "You carry Dawnblade." in transcript
    assert "the blonde girl waits at Market Square beside an old sword." in transcript
    assert "This is my sister, Nanae. Rin #intro stays spoken." in transcript
    assert "Nanae smiles. Nanae waves. Rin nods." in transcript
    assert "Dawnblade of the East gleams. Dawnblade rests here." in transcript
    assert "Rin and Nanae remember Market Square and Dawnblade." in transcript


def test_destination_choice_cli_witness_renders_live_cast_and_source_scope() -> None:
    transcript = _run_world_script("destination_choice_demo")
    before = transcript.index("the blonde girl is performing in the square")
    introduction = transcript.index("The performer says, 'I am Rin.'")
    after = transcript.index("Rin is performing in the square")
    assert before < introduction < after
    assert transcript.count("Beth invites you") == 2
    assert transcript.count("Rest on the bench") == 2


@pytest.mark.parametrize("world_id", ["crossroads_receiver", "crossroads_sponsor"])
def test_crossroads_authoring_cli_witness(world_id: str) -> None:
    transcript = _run_world_script(world_id)
    assert _proof_class(world_id) == "finite"
    assert 'Aria says, "The northern road is open again."' in transcript
    assert "A map lies open on the table." in transcript
    assert "Ask Aria about the northern road [locked:" in transcript
    assert "You carry the news of the northern road into the rain." in transcript
    assert transcript.rstrip().endswith("No available choices.")


def test_crossroads_media_cli_witness() -> None:
    transcript = _run_world_script("tanglbit_music_probe")

    unknown = transcript.index("Northern road: Unknown")
    reply = transcript.index("Aria lowers her voice")
    learned = transcript.index("Northern road: Open")
    assert unknown < reply < learned
    assert transcript.count("Northern road: Open") == 2
    assert transcript.count("A jig drifts from the inn") == 2
    assert "inn.pdi" in transcript
    assert "aria.pdi" in transcript


def test_balance_of_power_cli_witness() -> None:
    transcript = _run_world_script("balance_of_power")
    assert _proof_class("balance_of_power") == "finite"
    assert "Moscow objects to Washington's economic aid to Nicaragua." in transcript
    assert "Prestige at risk:" in transcript
    assert "Moscow blinks." in transcript
    assert "Washington questions Moscow's economic aid to Poland." in transcript
    assert "SECRETARY OF STATE (dialog):" in transcript
    assert "You let the matter drop." in transcript
    assert "**1990.**" in transcript


def test_salon_season_cli_witness() -> None:
    transcript = _run_world_script("salon_season")
    assert _proof_class("salon_season") == "finite"
    assert "record as 4.0 influence" in transcript
    assert "Lucien\ntakes the examiner's chair." in transcript
    assert transcript.count("The committee orders release.") == 2
    assert "Madeleine: release. Hélène: release." in transcript
    assert transcript.rstrip().endswith("No available choices.")


def test_scoped_local_action_through_cli(tmp_path: Path, monkeypatch) -> None:
    from tangl.service import world_registry

    bundle = tmp_path / "worlds" / "crossroads_sponsor"
    shutil.copytree(WORLDS_DIR / "crossroads_sponsor", bundle)
    path = bundle / "script.yaml"
    script = yaml.safe_load(path.read_text())
    script["globals"]["lamp_lit"] = False
    script["scenes"]["inn"]["blocks"]["hearth"]["offered_actions"] = [{
        "text": "Light the lamp", "successor": "current",
        "conditions": ["not lamp_lit"], "journal_text": "The lamp glows.",
        "effects": ["graph.locals['lamp_lit'] = True"],
    }]
    path.write_text(yaml.safe_dump(script, sort_keys=False))
    monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [bundle.parent])
    manager = build_service_manager(PersistenceManagerFactory.native_in_mem())
    app = StoryTanglCLI(service_manager=manager, terminal_style="plain")
    app.stdout = io.StringIO()
    app.onecmd_plus_hooks("create_user local-offer")
    app.onecmd_plus_hooks("create_story crossroads_sponsor")
    initial = app.stdout.getvalue()
    number = re.search(r"(?m)^\s*(\d+)\. Light the lamp", initial)
    assert number is not None
    app.onecmd_plus_hooks(f"do {number.group(1)}")
    assert "The lamp glows." in app.stdout.getvalue()


def test_casting_desk_cli_witness_completes_inspects_and_revisits() -> None:
    transcript = _run_world_script("casting_desk")
    unwrapped = " ".join(transcript.split())
    assert _proof_class("casting_desk") == "finite"
    assert transcript.count("Origin: River Guild.") == 3
    assert "Origin: Hill Guild." in transcript
    assert "Origin: Grove Kin." in transcript
    ready = re.findall(r"^Application ready: (.+)\.$", transcript, re.MULTILINE)
    inspected = re.findall(r"^Applicant: (.+)\.$", transcript, re.MULTILINE)
    assert len(ready) == 4
    assert ready[0] == ready[3]
    assert inspected == [ready[0], ready[0], ready[1], ready[2], ready[0]]
    human = NameBank.get_instance("casting_desk.salon").forms["female"]
    assert ready[0] in {f"Ari {family}" for family in human.family.pool.candidates}
    assert ready[1] in human.given.pool.candidates
    sprite = NameBank.get_instance("casting_desk.sprite").forms["female"]
    given, family = ready[2].rsplit(" ", 1)
    assert given in sprite.given.pool.candidates
    assert any(
        family.startswith(stem) and family[len(stem):] in sprite.family.suffix.candidates
        for stem in sprite.family.pool.candidates
    )
    assert "Naming source: salon; form female; revision salon-season-v1." in unwrapped
    assert "Naming source: sprite; form female; revision faie-cities-v1." in unwrapped
    assert "Gender: neutral." in transcript
    assert "Age band: not requested. Gender: not requested. Country: not requested." in unwrapped
    assert "The desk closes. The three files remain themselves." in transcript
    assert transcript.rstrip().endswith("No available choices.")


def test_long_watch_cli_witness_checks_a_draft_and_outruns_the_raider() -> None:
    transcript = _run_world_script("long_watch")

    assert _proof_class("long_watch") == "finite"
    assert "e. Engines: 0 | 1 | 2 | [3]  (was 1)" in transcript
    assert "Not yet: That takes 7 bars, and the reactor makes 5." in transcript
    assert "She falls back, and then she is a light" in transcript
    assert transcript.rstrip().endswith("No available choices.")


def test_settings_draft_survives_a_refusal(tmp_path: Path) -> None:
    script = tmp_path / "refused.txt"
    script.write_text(
        "create_story long_watch\ndo 1\nadjust e 3\nadjust z 1\nadjust e 4\ndo 1\nadjust e 1\n",
        encoding="utf-8")

    transcript = _run_script(script)

    refused = transcript[transcript.index("edge_rejected"):]
    assert "There is no setting 'z' here." in transcript
    assert "Engines can be: 0, 1, 2, 3." in transcript
    assert "Hold the watch <1 change>" in refused
    assert "Hold the watch <no changes>" in refused


def test_settings_draft_lasts_as_long_as_the_page_it_was_made_on(tmp_path: Path) -> None:
    script = tmp_path / "again.txt"
    script.write_text("create_story long_watch\ndo 1\nadjust e 0\nstory\ndo 3\n",
                      encoding="utf-8")   # `story` numbers the page before it too

    transcript = _run_script(script)

    drafted = "Engines: [0] | 1 | 2 | 3  (was 1)"
    assert transcript.count(drafted) == 2   # once set, and once more when shown again
    # Submitted: it stands on the next page, and nothing is pending there.
    assert "Engines: [0] | 1 | 2 | 3\n" in transcript.rpartition(drafted)[2]
