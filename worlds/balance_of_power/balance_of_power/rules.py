"""Crawford-inspired formulas as pure functions over plain numbers.

Every constant comes from ``content/rules.yaml``. Nothing here touches the graph,
so a different rule set can replace this module without changing the glue.
"""
from __future__ import annotations

from collections.abc import Mapping

Rules = Mapping[str, float]


def clamp(value: float, low: float, high: float) -> float:
    return float(max(low, min(high, value)))


def stake_factors(alignment: float, sphere: float, obligation: float, nerve_: float, side: int,
                  rules: Rules) -> dict[str, float]:
    """The factors that make a change matter to the side it is weighed for (Crawford's GImpt).

    A side minds half as much about a minor leaning away from it, more the further
    the minor sits in its own camp (affinity) or sphere of influence, more with
    its treaty obligation, and more with its own nerve.
    """
    return {"affinity": 0.5 + max(0.0, alignment * side),
            "sphere": 1 + rules["sphere_weight"] * max(0.0, sphere * side),
            "treaty": 1 + obligation / rules["obligation_scale"],
            "nerve": nerve_}


def weigh(magnitude: float, factors: Mapping[str, float], bias: Mapping[str, float]) -> float:
    """A stake: the change's magnitude times its factors, each raised to the weigher's bias.

    An empty bias is the honest reckoning; an advisor's bias inflates one factor
    and discounts another.
    """
    product = magnitude
    for name, value in factors.items():
        product *= value ** bias.get(name, 1.0)
    return product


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


def need(rule: str, *, friendliness: float, hostility: float, stability: float,
         insurgency: float, importance: float, rules: Rules) -> float:
    """The level of a policy the computer thinks a country should get (Crawford's CompuAI).

    ``support`` gives friends a base of aid, more where their stability is short;
    ``subvert`` arms the rebels
    of a country leaning toward the player, more where they are already strong;
    ``ally`` offers treaties to friends in proportion to their importance;
    ``destabilize`` works against hostile governments, harder the weaker they are;
    ``press`` leans on hostile countries in proportion to their importance;
    ``defend`` sends troops to friends whose rebels outgrow the government;
    ``invade`` sends troops to strong rebellions in hostile countries;
    ``arm`` sends weapons to friends in proportion to the rebels they face.
    """
    if rule == "support":
        shortfall = max(0.0, rules["support_stability"] - stability) / rules["support_step"]
        return friendliness * (rules["support_base"] + shortfall)
    if rule == "subvert":
        return (hostility * rules["subvert_scale"]
                * (1 + insurgency / rules["subvert_insurgency"]))
    if rule == "ally":
        return friendliness * importance / rules["ally_step"]
    if rule == "destabilize":
        return hostility * rules["destabilize_scale"] * (10 - stability) / 10
    if rule == "press":
        return hostility * importance / rules["press_step"]
    if rule == "defend":
        return friendliness * max(0.0, insurgency - stability) / rules["defend_step"]
    if rule == "invade":
        return hostility * max(0.0, insurgency - rules["invade_floor"]) / rules["invade_step"]
    if rule == "arm":
        return friendliness * insurgency / rules["arm_step"]
    raise ValueError(f"unknown computer need {rule!r}")


def coup(stability: float, destabilization: int, rules: Rules) -> bool:
    """A government falls to a coup when destabilization outweighs its grip (Crawford)."""
    return destabilization > 0 and stability <= rules["coup_per_level"] * destabilization


def revolution(insurgency: float, stability: float, rules: Rules) -> bool:
    """Rebels take power when they are strong and far stronger than the government."""
    return (insurgency >= rules["revolution_floor"]
            and insurgency > rules["revolution_ratio"] * stability)


def new_alignment(alignment: float, side: int, rules: Rules) -> float:
    """A new government's lean toward its backer: at least ``turnover_lean``."""
    return side * max(abs(alignment), rules["turnover_lean"])


def finland_pull(pressure: int, nerve_: float, alignment: float, side: int, rules: Rules) -> float:
    """How hard a superpower's pressure pulls a country, less the more it already leans its way."""
    return rules["finland_reach"] * pressure * nerve_ * (1 - alignment * side)


def defense(stability: float, obligation: float, integrity: float, rules: Rules) -> float:
    """A country's will to resist: its own grip plus a protector's word, as far as it is kept.

    Never below one, as in Crawford's ``SelfPowr``.
    """
    return max(1.0, stability + rules["treaty_defense"] * obligation / 128 * integrity / 127)


def advice(advantage: float, step: float, lines: int) -> int:
    """Which of an advisor's graded lines fits Washington's advantage, worst first."""
    return int(clamp(advantage // step + lines // 2, 0, lines - 1))