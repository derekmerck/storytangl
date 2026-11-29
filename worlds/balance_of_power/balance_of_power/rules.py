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


def outrage(hurt_felt: float, sphere: float, obligation: float, side: int,
            rules: Rules) -> float:
    """What a change is worth to the side it is weighed for (Crawford's Outrage).

    The plain hurt grows when the country lies in that side's sphere of influence
    and with the treaty obligation that side has toward it.
    """
    in_sphere = max(0.0, sphere * side)
    return (hurt_felt * (1 + rules["sphere_weight"] * in_sphere)
            * (1 + obligation / rules["obligation_scale"]))


def nerve(adventurousness: float, nastiness: float) -> float:
    """A side's boldness: its own record, raised by the world's nastiness."""
    return adventurousness * (1 + nastiness / 128)


def objects(own: float, other: float, nerve_: float, rules: Rules) -> bool:
    """Whether the computer challenges a change at all: it must care more than its owner."""
    return (own - rules["anticipation"] * other) * nerve_ >= rules["challenge_threshold"]


def decision_margin(own: float, other: float, rung: int, top: int, nerve_: float,
                    noise: float, rules: Rules) -> float:
    """How firmly the computer means to climb another rung; it escalates above zero.

    Crawford's anticipation: the computer weighs its own stake against the
    player's (Outrage Excess). A bluff tempts it early and fades; dread grows as
    the ladder nears war (rung 1). ``top`` is the opening rung.
    """
    severity = (top - rung) / (top - 1)
    excess = own - rules["anticipation"] * other
    return excess * nerve_ + rules["bluff"] * (1 - severity) - rules["war_dread"] * severity + noise


def accident_chance(rung: int, tension: float, rules: Rules) -> float:
    """Chance that escalating to ``rung`` starts a war nobody chose (Crawford's weights)."""
    return rules["accident_weights"].get(str(rung), 0) * tension / 64 / 256


def grade(value: float, step: float, levels: int) -> int:
    """Which of ``levels`` graded wordings a value earns, mildest first."""
    return int(clamp(value // step, 0, levels - 1))


def prestige_at_risk(target_importance: float, other_importances: list[float], cede: float,
                     rules: Rules) -> int:
    """Prestige lost by backing down now: the contested country's leaning, and a share of every other's."""
    others = sum(other_importances) * rules["credibility_share"]
    return round(10 * cede * (target_importance + others))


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
