from __future__ import annotations

from tangl.mechanics.progression.measures import Quality


def test_quality_values_and_aliases():
    assert Quality.VERY_POOR == 1
    assert Quality.POOR == 2
    assert Quality.MID == 3
    assert Quality.HIGH == 4
    assert Quality.VERY_HIGH == 5

    # Aliases
    assert Quality.OK is Quality.MID
    assert Quality.GOOD is Quality.HIGH
    assert Quality.VERY_GOOD is Quality.VERY_HIGH


def test_quality_casts_from_names():
    assert Quality("mid") is Quality.MID
    assert Quality("GOOD") is Quality.GOOD
    assert Quality("very_good") is Quality.VERY_GOOD
    assert Quality("Average") is Quality.MID
