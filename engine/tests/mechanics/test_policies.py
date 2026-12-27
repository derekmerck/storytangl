"""Policies: each element speaks for its own side, and a batch is judged by where it ends up."""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from tangl.mechanics.policies import PolicyElement, PolicyManager, Setting
from tangl.presentation.intent import AnswerRefused, Blocker, Knob, KnobLevel


class Dial(PolicyElement):
    def __init__(self, key: str) -> None:
        self.key = key

    def knob(self, settings: Mapping[str, Setting]) -> Knob:
        return Knob(key=self.key, text=self.key.title(), value=settings[self.key],
                    levels=[KnobLevel(value=bar, text=str(bar)) for bar in range(4)])


class Supply(PolicyElement):
    def objections(self, settings: Mapping[str, Setting]) -> list[Blocker]:
        total = sum(settings.values())
        return [Blocker(code="supply", message=f"{total} is more than 3.", refs=list(settings))
                ] if total > 3 else []


class Lamp(Dial):
    def objections(self, settings: Mapping[str, Setting]) -> list[Blocker]:
        return [Blocker(code="dark", message="The lamp can't stand alone.", refs=[self.key, "fan"])
                ] if settings["lamp"] and not settings["fan"] else []


@pytest.fixture
def desk() -> PolicyManager:
    return PolicyManager(
        elements=[Lamp("lamp"), Dial("fan"), Supply()], settings={"lamp": 1, "fan": 2})


def test_only_settings_have_knobs(desk: PolicyManager) -> None:
    assert [(knob.key, knob.value) for knob in desk.panel().knobs] == [("lamp", 1), ("fan", 2)]


def test_a_trade_is_judged_whole_and_in_either_order(desk: PolicyManager) -> None:
    assert desk.can_set({"lamp": 2})
    for trade in ({"lamp": 2, "fan": 1}, {"fan": 1, "lamp": 2}):
        assert desk.can_set(trade) == []
    desk.set({"lamp": 2, "fan": 1})
    assert desk.settings == {"lamp": 2, "fan": 1}


@pytest.mark.parametrize("changes, codes", [
    ({"lamp": 3}, ["supply"]),
    ({"fan": 0}, ["dark"]),
    ({"lamp": 9, "fan": 0}, ["unknown_level"]),
    ({"bell": 1}, ["unknown_setting"]),
])
def test_can_and_do_agree_and_a_refusal_writes_nothing(
    desk: PolicyManager, changes: dict[str, int], codes: list[str],
) -> None:
    before = dict(desk.settings)

    asked = desk.can_set(changes)
    assert desk.settings == before
    with pytest.raises(AnswerRefused) as refused:
        desk.set(changes)

    assert [blocker.code for blocker in asked] == codes
    assert refused.value.blockers == asked
    assert desk.settings == before


def test_every_element_is_heard() -> None:
    desk = PolicyManager(elements=[Lamp("lamp"), Dial("fan"), Dial("bell"), Supply()],
                         settings={"lamp": 1, "fan": 1, "bell": 1})
    assert [b.code for b in desk.can_set({"fan": 0, "bell": 3})] == ["dark", "supply"]
