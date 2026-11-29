"""Balance of Power: the glue between the content, the rules and the engine.

The ``bop`` codec lowers ``content/`` into ordinary story data (``codec.py``) and
``rules.py`` holds the formulas. What is left here is what neither can say:

- the types: every nation is a :class:`BoPCountry`; a superpower is a
  :class:`BoPPrincipal`, which sponsors policies and faces crises; a
  :class:`BoPPolicy` is a sponsor's standing policy toward one minor, a concept
  on the graph whose level changes but which is never created at runtime;
- the ``bop`` facade published into every namespace, which authored conditions,
  effects and text call to read the world and, from effects only, to change it.

Effects run at UPDATE, so every mutation below happens there. Re-entering a
block without choosing anything changes nothing.

Stand-ins, each to be replaced when its engine contract lands:

- **Which incident a crisis block serves** is pinned in world state when the
  player receives it, not passed by the call (scoped-donation invocation
  context).
- **The rival's crisis reply** is computed inside the player's move rather than
  as its own automatic step (automatic chains within one turn, asked on #719).
- **War** jumps to a terminal block; crises are entered by plain jumps, so no
  call is left open (#732 run-ending completion).
"""
from __future__ import annotations

from typing import Any

from tangl.core import Node, Selector
from tangl.core.behavior import BehaviorRegistry, DispatchLayer
from tangl.story import Actor
from tangl.vm import TraversableNode

from . import rules
from .codec import BopCodec


class BoPCountry(Actor):
    """A nation. Minors are contested: they move through world processes."""

    region: str = ""
    importance: float = 0.0
    alignment: float = 0.0
    stability: float = 5.0


class BoPPrincipal(BoPCountry):
    """A superpower: it sponsors policies and escalates or backs down in a crisis."""

    short: str = ""
    side: int = 1
    adventurousness: float = 1.0


class BoPPolicy(Node):
    """One sponsor's standing policy of one type toward one minor.

    ``pending`` is a provisional change: recorded and challengeable, with no
    effect until the year ends and it settles.
    """

    policy_type: str
    sponsor_label: str
    target_label: str
    level: int = 0
    pending: int | None = None


class Bop:
    """Read and change the world on behalf of authored text, conditions and effects."""

    def __init__(self, graph: Any) -> None:
        self.graph = graph
        self.locals = graph.locals
        self.data = graph.locals["bop_data"]
        self.rules = self.data["rules"]

    # -- lookups -----------------------------------------------------------

    def country(self, label: str) -> BoPCountry:
        return self.graph.find_one(Selector(has_kind=BoPCountry, label=label))

    def policy(self, sponsor: str, target: str, ptype: str = "economic_aid") -> BoPPolicy:
        return self.graph.find_one(Selector(has_kind=BoPPolicy, label=f"{sponsor}_{ptype}_{target}"))

    @property
    def minors(self) -> list[BoPCountry]:
        return [self.country(label) for label in self.data["nations"]["minors"]]

    @property
    def principals(self) -> list[BoPPrincipal]:
        return [self.country(label) for label in self.data["nations"]["principals"]]

    def rival(self, principal: BoPPrincipal) -> BoPPrincipal:
        return next(p for p in self.principals if p is not principal)

    # -- readouts ----------------------------------------------------------

    @property
    def year(self) -> int:
        return self.locals["year"]

    @property
    def turn_year(self) -> int:
        return self.locals.get("turn_year", self.year)

    @property
    def end_year(self) -> int:
        return self.rules["end_year"]

    @property
    def over(self) -> bool:
        return self.year > self.end_year

    @property
    def news(self) -> list[str]:
        return self.locals["news"]

    def prestige(self, label: str) -> int:
        side = self.country(label).side
        return rules.prestige([(c.importance, c.alignment) for c in self.minors], side)

    def leaning(self, country: BoPCountry) -> str:
        if country.alignment > 0.15:
            return f"toward Washington ({country.alignment:+.2f})"
        if country.alignment < -0.15:
            return f"toward Moscow ({country.alignment:+.2f})"
        return f"neutral ({country.alignment:+.2f})"

    def _level_name(self, ptype: str, level: int) -> str:
        return self.data["policies"][ptype]["levels"][level]

    def aid_text(self, sponsor: str, country: BoPCountry, ptype: str = "economic_aid") -> str:
        policy = self.policy(sponsor, country.label, ptype)
        text = self._level_name(ptype, policy.level)
        if policy.pending is not None:
            text += f" (changing to {self._level_name(ptype, policy.pending)})"
        return text

    @property
    def pending_count(self) -> int:
        return sum(1 for p in self.graph.find_all(Selector(has_kind=BoPPolicy)) if p.pending is not None)

    # -- the policy phase --------------------------------------------------

    def can_adjust(self, sponsor: str, target: str, ptype: str, delta: int) -> bool:
        policy = self.policy(sponsor, target, ptype)
        current = policy.level if policy.pending is None else policy.pending
        return not self.over and 0 <= current + delta < len(self.data["policies"][ptype]["levels"])

    def adjust(self, sponsor: str, target: str, ptype: str, delta: int) -> None:
        policy = self.policy(sponsor, target, ptype)
        new = (policy.level if policy.pending is None else policy.pending) + delta
        policy.pending = None if new == policy.level else new

    def _headline(self, key: str, **names: Any) -> None:
        self.locals["news"] = [*self.news, self.data["news"][key].format(**names)]

    def _settle(self, policy: BoPPolicy) -> None:
        policy.level, policy.pending = policy.pending, None
        sponsor = self.country(policy.sponsor_label)
        self._headline("settled", sponsor_short=sponsor.short,
                       level=self._level_name(policy.policy_type, policy.level),
                       target=self.country(policy.target_label).name)

    def advance(self) -> None:
        """End the year: objections, the rival's own move, then world processes."""
        self.locals["news"] = []
        self.locals["turn_year"] = self.year
        for policy in list(self.graph.find_all(Selector(has_kind=BoPPolicy))):
            if policy.pending is None:
                continue
            sponsor = self.country(policy.sponsor_label)
            rival, target = self.rival(sponsor), self.country(policy.target_label)
            felt = rules.hurt(policy.pending - policy.level,
                              self.data["policies"][policy.policy_type]["hurt_weight"],
                              target.importance, target.alignment, rival.side)
            if policy.pending > policy.level and rules.objects(felt, rival.adventurousness, self.rules):
                self._open_incident(policy, rival, felt)
            else:
                self._settle(policy)
        self._rival_move()
        if self.incident is None:
            self._finish_turn()

    def _rival_move(self) -> None:
        """The Soviets answer American aid where it most threatens them."""
        ussr = self.country("ussr")
        contested = [c for c in self.minors
                     if self.policy("usa", c.label).level > self.policy("ussr", c.label).level
                     and self.policy("ussr", c.label).level < 5]
        if contested:
            target = max(contested, key=lambda c: c.importance)
            policy = self.policy("ussr", target.label)
            policy.level += 1
            self._headline("rival_move", sponsor_short=ussr.short, target=target.name,
                           level=self._level_name("economic_aid", policy.level))

    def _finish_turn(self) -> None:
        effects = self.data["policies"]["economic_aid"]["effects"]
        for country in self.minors:
            aid = {p.side: self.policy(p.label, country.label).level for p in self.principals}
            d_stability, d_alignment = rules.turn_drift(aid, effects)
            country.stability = rules.clamp(
                country.stability + d_stability - self.rules["stability_decay"], 0, 10)
            country.alignment = rules.clamp(country.alignment + d_alignment, -1, 1)
            if abs(d_alignment) >= self.rules["drift_threshold"]:
                self._headline("drift_usa" if d_alignment > 0 else "drift_ussr", target=country.name)
            if country.stability < self.rules["unrest_below"]:
                self._headline("unrest", target=country.name)
        self.locals["year"] = self.year + 1

    # -- crises ------------------------------------------------------------

    def _open_incident(self, policy: BoPPolicy, rival: BoPPrincipal, felt: float) -> None:
        sponsor, target = self.country(policy.sponsor_label), self.country(policy.target_label)
        record = {"id": len(self.locals["incidents"]), "policy": policy.label,
                  "target": target.label, "year": self.year, "hurt": felt, "rung": self.top_rung,
                  "status": "open", "log": []}
        self.locals["incidents"] = [*self.locals["incidents"], record]
        self._headline("challenged", rival_short=rival.short, sponsor_short=sponsor.short,
                       target=target.name)

    @property
    def incident(self) -> dict | None:
        """The next open incident waiting at the briefing."""
        return next((i for i in self.locals["incidents"] if i["status"] == "open"), None)

    @property
    def incident_target(self) -> BoPCountry | None:
        return self.country(self.incident["target"]) if self.incident else None

    @property
    def incident_opening(self) -> str:
        return self._rung(self.top_rung)["text"].format(target=self.incident_target.name) if self.incident else ""

    def enter_crisis(self) -> None:
        """Pin the incident the player is receiving, so the crisis keeps it through its outcome."""
        self.locals["crisis_id"] = self.incident["id"]

    @property
    def crisis(self) -> dict | None:
        """The incident the player entered, open or resolved."""
        crisis_id = self.locals.get("crisis_id")
        return None if crisis_id is None else self.locals["incidents"][crisis_id]

    @property
    def outcome(self) -> str | None:
        crisis = self.crisis
        return None if crisis is None or crisis["status"] == "open" else crisis["status"]

    @property
    def crisis_target(self) -> BoPCountry | None:
        return self.country(self.crisis["target"]) if self.crisis else None

    @property
    def top_rung(self) -> int:
        """The opening rung: the ladder is as tall as ``crisis.yaml`` makes it."""
        return max(int(number) for number in self.data["crisis"]["rungs"])

    def _rung(self, number: int) -> dict:
        # Persisted JSON keeps mapping keys as strings.
        return self.data["crisis"]["rungs"][str(number)]

    @property
    def rung(self) -> dict:
        return self._rung(self.crisis["rung"])

    @property
    def next_rung(self) -> dict:
        return self._rung(max(1, self.crisis["rung"] - 1))

    @property
    def rung_text(self) -> str:
        return self.rung["text"].format(target=self.crisis_target.name) if self.crisis else ""

    def _update_crisis(self, **changes: Any) -> dict:
        crisis = self.crisis
        crisis.update(changes)
        self.locals["incidents"] = list(self.locals["incidents"])
        return crisis

    def escalate(self) -> None:
        incident = self._update_crisis(rung=self.crisis["rung"] - 1)
        incident["log"].append(f"Washington escalates to {self.rung['name']}.")
        if incident["rung"] == 1:
            incident["status"] = "war"
            return
        ussr = self.country("ussr")
        if rules.rival_escalates(incident["hurt"], incident["rung"], self.top_rung,
                                 ussr.adventurousness, self.rules):
            incident["rung"] -= 1
            incident["log"].append(f"Moscow escalates to {self.rung['name']}.")
            if incident["rung"] == 1:
                incident["status"] = "war"
        else:
            incident["log"].append("Moscow backs down.")
            self._resolve(incident, "prevailed")

    def back_down(self) -> None:
        incident = self._update_crisis()
        incident["log"].append("Washington backs down.")
        self._resolve(incident, "backed_down")

    def _resolve(self, incident: dict, outcome: str) -> None:
        incident["status"] = outcome
        policy = self.graph.find_one(Selector(has_kind=BoPPolicy, label=incident["policy"]))
        target, ussr = self.country(incident["target"]), self.country("ussr")
        winner = 1 if outcome == "prevailed" else -1
        stake = rules.stake(incident["rung"], self.top_rung, self.rules)
        for country in self.minors:
            share = 1 if country is target else self.rules["credibility_share"]
            country.alignment = rules.clamp(country.alignment + winner * stake * share, -1, 1)
        step = self.rules["adventure_step"]
        ussr.adventurousness *= (1 - step) if outcome == "prevailed" else (1 + step)
        if outcome == "prevailed":
            self._settle(policy)
            self._headline("prevailed", loser_short=ussr.short, target=target.name)
        else:
            policy.pending = None
            self._headline("prevailed", loser_short=self.country("usa").short, target=target.name)
        if self.incident is None:
            self._finish_turn()


#: This world's own handlers, consulted only for its stories (``get_authorities``).
bop_dispatch = BehaviorRegistry(label="balance_of_power", default_dispatch_layer=DispatchLayer.AUTHOR)


@bop_dispatch.register(task="gather_ns", wants_caller_kind=TraversableNode, wants_exact_kind=False)
def contribute_bop(*, caller: TraversableNode, **_kw: object) -> dict[str, Bop]:
    """Publish the facade wherever a Balance of Power story is being read."""
    return {"bop": Bop(caller.graph)}


def get_authorities() -> list[BehaviorRegistry]:
    """Scope this world's handlers to its own stories."""
    return [bop_dispatch]


def get_story_codecs() -> dict[str, BopCodec]:
    """Contribute the ``bop`` codec for this world's content directory."""
    codec = BopCodec()
    return {codec.codec_id: codec}
