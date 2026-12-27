"""The Long Watch: a control panel answered as one choice, by a player who reads only the panel."""

from __future__ import annotations

from collections.abc import Callable
import json

import pytest

from tangl.journal.fragments import ChoiceFragment, ContentFragment
from tangl.persistence import PersistenceManagerFactory
from tangl.presentation.intent import SettingsAccepts
from tangl.service import ServiceManager
from tangl.service.response import (
    CommandEdgeQuery, DirectEdgeRequest, FindEdgeRequest, RuntimeEnvelope,
)
from tangl.service.user import User
from tangl.service.world_registry import clear_discovered_world_registries

Orders = dict[str, str | int]
POWERED = {"shields.fore", "shields.aft", "guns.fore", "guns.aft", "engines"}
RUN: Orders = {"engines": 3, "guns.fore": 0, "guns.aft": 0}


@pytest.fixture(autouse=True)
def fresh_registry() -> None:
    clear_discovered_world_registries()
    yield
    clear_discovered_world_registries()


class Reader:
    """Plays through the Service, from a story saved as JSON between answers."""

    def __init__(self, start: str) -> None:
        self.manager = ServiceManager(PersistenceManagerFactory.create_persistence_manager(
            manager_name="json_sqlite_in_mem"))
        self.user = User(label="reader")
        self.manager.persistence.save(self.user)
        self.page = self.manager.create_story(user_id=self.user.uid, world_id="long_watch")
        self.answer(next(choice for choice in self.choices() if start in choice.text))

    def choices(self) -> list[ChoiceFragment]:
        return [part for part in self.page.fragments if isinstance(part, ChoiceFragment)]

    @property
    def prose(self) -> str:
        return " ".join(part.content for part in self.page.fragments
                        if isinstance(part, ContentFragment))

    @property
    def panel(self) -> SettingsAccepts:
        return self.choices()[0].accepts

    def standing(self) -> Orders:
        return {knob.key: knob.value for knob in self.panel.knobs}

    def answer(self, choice: ChoiceFragment, payload: object = None) -> None:
        self.page = self.manager.resolve_choice(
            user_id=self.user.uid,
            request=DirectEdgeRequest(edge_id=choice.edge_id, payload=payload))

    def send(self, changes: object, *, commit: bool = True) -> RuntimeEnvelope:
        """Submit without turning the page, so a refusal can be looked at."""
        return self.manager.resolve_choice(user_id=self.user.uid, request=DirectEdgeRequest(
            edge_id=self.choices()[0].edge_id, payload={"settings": changes}, commit=commit))

    def hold(self, changes: Orders) -> None:
        self.answer(self.choices()[0], {"settings": changes})
        assert not self.page.ux_events, self.page.ux_events

    def saved(self) -> object:
        with self.manager.open_session(user_id=self.user.uid) as session:
            return json.loads(self.manager.persistence.storage[session.ledger.uid])

    def play(self, orders: Callable[[Reader], Orders]) -> str:
        for _ in range(12):
            if not self.choices():
                return self.prose
            self.hold(orders(self))
        pytest.fail("the watch never ended")


def run_from_announced_side(reader: Reader) -> Orders:
    coming, other = ("aft", "fore") if "lining up aft" in reader.prose else ("fore", "aft")
    return RUN | {f"shields.{coming}": 2, f"shields.{other}": 0}


def run_and_mend(reader: Reader) -> Orders:
    return RUN | {"ito": "repairs"}


def fight_from_aft(reader: Reader) -> Orders:
    return {"shields.fore": 2, "shields.aft": 1, "guns.fore": 0, "guns.aft": 2,
            "engines": 0, "ada": "repairs"}


@pytest.mark.parametrize("start, orders, ending", [
    ("lookout", run_from_announced_side, "she is not there"),
    ("Take", run_and_mend, "she is not there"),
    ("Take", fight_from_aft, "she is not there"),
    ("Take", lambda reader: {}, "The bridge goes dark"),
    ("lookout", lambda reader: {}, "The bridge goes dark"),
])
def test_a_plan_decides_the_ending(
    start: str, orders: Callable[[Reader], Orders], ending: str,
) -> None:
    assert ending in Reader(start).play(orders)


def test_settings_stand_until_changed() -> None:
    reader = Reader("Take")
    before = reader.standing()

    reader.hold(RUN)
    assert reader.standing() == before | RUN
    reader.hold({"ito": "repairs"})
    assert reader.standing()["engines"] == 3


@pytest.mark.parametrize("changes, codes, refs", [
    ({"engines": 3}, ["power"], POWERED),
    ({"ada": "guns"}, ["crowded"], {"ada", "ito"}),
    (RUN | {"ada": "repairs"}, ["unsteered"], {"engines", "ada", "ito"}),
    ({"engines": 3, "ito": "helm"}, ["power", "crowded"],
     POWERED | {"ada", "ito"}),
    ({"engines": 9}, ["unknown_level"], {"engines"}),
    ({"sails": 1}, ["unknown_setting"], {"sails"}),
])
@pytest.mark.parametrize("commit", [True, False])
def test_a_refusal_names_the_settings_and_changes_nothing(
    changes: Orders, codes: list[str], refs: set[str], commit: bool,
) -> None:
    reader = Reader("Take")
    before = reader.saved()

    [event] = reader.send(changes, commit=commit).ux_events

    assert event.event_type == "edge_rejected"
    assert [blocker["code"] for blocker in event.details["blockers"]] == codes
    assert {ref for blocker in event.details["blockers"] for ref in blocker["refs"]} == refs
    assert all(blocker["message"] in event.message for blocker in event.details["blockers"])
    assert reader.saved() == before


def test_a_check_that_passes_is_silent_and_saves_nothing() -> None:
    reader = Reader("Take")
    before = reader.saved()

    for _ in range(3):
        check = reader.send(RUN, commit=False)
        assert (check.ux_events, check.fragments, check.step) == ([], [], reader.page.step)
    typed = reader.manager.resolve_choice(user_id=reader.user.uid, request=FindEdgeRequest(
        find_edge=CommandEdgeQuery(command="Hold the watch"), payload={"settings": RUN},
        commit=False))

    assert typed.fragments == []
    assert reader.saved() == before
    reader.hold(RUN)
    assert reader.saved() != before


def test_a_malformed_answer_is_an_error_whether_or_not_it_commits() -> None:
    reader = Reader("Take")
    for commit in (True, False):
        with pytest.raises(ValueError, match="mapping"):
            reader.send(["engines", 3], commit=commit)


def test_the_raider_reads_the_answer_unless_it_was_announced() -> None:
    weak_fore: Orders = {"shields.fore": 0, "shields.aft": 2}

    reacting, announced = Reader("Take"), Reader("lookout")
    assert "lining up aft" in announced.prose
    reacting.hold(weak_fore)
    announced.hold(weak_fore)

    assert "She came in fore" in reacting.prose
    assert "She came in aft" in announced.prose


def test_a_burnt_bar_blocks_its_level_and_lowers_what_stood_on_it() -> None:
    reader = Reader("Take")
    reader.hold({})
    [aft] = [knob for knob in reader.panel.knobs if knob.key == "shields.aft"]
    assert (aft.value, [bool(level.blocker) for level in aft.levels]) == (1, [False, False, True])
    [event] = reader.send({"shields.aft": 2, "guns.aft": 0}).ux_events
    assert event.details["blockers"][0]["code"] == "damaged"

    reader.hold({})
    [aft] = [knob for knob in reader.panel.knobs if knob.key == "shields.aft"]
    assert (aft.value, [bool(level.blocker) for level in aft.levels]) == (0, [False, True, True])
    assert "stand lower for it" in reader.prose
