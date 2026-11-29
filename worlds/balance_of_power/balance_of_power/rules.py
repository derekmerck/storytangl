"""Crawford-inspired formulas as pure functions over plain numbers.

Every constant comes from ``content/rules.yaml``. Nothing here touches the graph,
so a different rule set can replace this module without changing the glue.
"""
from __future__ import annotations

from collections.abc import Mapping

Rules = Mapping[str, float]


def clamp(value: float, low: float, high: float) -> float:
    return float(max(low, min(high, value)))


def hurt(delta: int, hurt_weight: float, importance: float, alignment: float, side: int) -> float:
    """How much a policy change pains the rival on ``side`` (+1 American, -1 Soviet).

    A rival minds half as much about a minor already leaning away from it, and
    more the further the minor sits inside its own camp.
    """
    in_rival_camp = max(0.0, alignment * side)
    return abs(delta) * hurt_weight * importance * (0.5 + in_rival_camp)


def objects(hurt_felt: float, adventurousness: float, rules: Rules) -> bool:
    """Whether the rival challenges a change at all."""
    return hurt_felt * adventurousness >= rules["challenge_threshold"]


def rival_escalates(hurt_felt: float, rung: int, top: int, adventurousness: float,
                    rules: Rules) -> bool:
    """Whether the rival climbs another rung rather than backing down.

    Resolve grows with what is at stake and the rival's nerve. Dread grows as the
    ladder nears war (rung 1), and the bluff that tempts an early escalation fades.
    ``top`` is the opening rung.
    """
    severity = (top - rung) / (top - 1)
    resolve = hurt_felt * adventurousness
    bluff = rules["bluff"] * (1 - severity)
    dread = rules["war_dread"] * severity
    return resolve + bluff > dread


def stake(rung: int, top: int, rules: Rules) -> float:
    """Alignment the loser of a crisis surrenders, growing with every rung climbed."""
    return rules["stake_per_rung"] * (top + 1 - rung)


def prestige(minors: list[tuple[float, float]], side: int) -> int:
    """A projection over relations: each minor's importance times its leaning."""
    return round(10 * sum(importance * alignment * side for importance, alignment in minors))


def turn_drift(policies: list[tuple[int, int, Mapping[str, float]]]) -> dict[str, float]:
    """Per-field change from one turn of settled policies, each ``(side, level, effects)``.

    Every effect scales with the policy's level; ``alignment`` also moves toward
    the sponsor's side.
    """
    drift: dict[str, float] = {}
    for side, level, effects in policies:
        for field, per_level in effects.items():
            sign = side if field == "alignment" else 1
            drift[field] = drift.get(field, 0.0) + per_level * level * sign
    return drift


def insurgency_pressure(insurgency: float, stability: float, rules: Rules) -> tuple[float, float]:
    """Stable governments wear insurgencies down; insurgencies wear governments down."""
    return -rules["insurgency_damping"] * stability, -rules["insurgency_drag"] * insurgency
