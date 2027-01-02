from __future__ import annotations

from enum import IntEnum

from tangl.utils.enum_plus import EnumPlusMixin


class Quality(EnumPlusMixin, IntEnum):
    """
    Five-tier quality scale for stat “qv” representation.

    Values:
        1: VERY_POOR
        2: POOR
        3: MID
        4: HIGH
        5: VERY_HIGH

    Names and aliases cast, in any case: ``Quality("very good")``.
    """

    VERY_POOR = 1
    POOR = 2
    MID = 3
    HIGH = 4
    VERY_HIGH = 5

    # Aliases
    OK = MID
    GOOD = HIGH
    VERY_GOOD = VERY_HIGH

    @classmethod
    def rev_aliases(cls) -> dict[Quality, list[str]]:
        return {cls.MID: ["average", "medium"]}
