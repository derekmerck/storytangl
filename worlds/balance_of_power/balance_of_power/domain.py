"""Balance of Power: the glue between the content, the rules and the engine.

The ``bop`` codec lowers ``content/`` into ordinary story data (``codec.py``) and
``rules.py`` holds the formulas. What is left here is what neither can say:

- the types: every nation is a :class:`BoPCountry`; a superpower is a
  :class:`BoPPrincipal`, which sponsors policies and faces crises; a
  :class:`BoPPolicy` is a sponsor's standing policy of one type toward one minor,
  a concept on the graph whose level changes but which is never created at runtime;
- the ``bop`` facade published into every namespace, which authored conditions,
  effects and text call to read the world and, from effects only, to change it.

Effects run at UPDATE, so every mutation below happens there. Re-entering a
block without choosing anything changes nothing.

A year runs: the player sets provisional policies, which changes nothing else in
the world, however many pages are visited; *End the year* hears the
computer's objections and records its own provisional move; at the briefing the
player answers objections and may question the computer's move; *Return to the
Situation Room* settles what is left and runs the world processes.

An incident record names its challenger, respondent, contested nation, policy and
proposed change. Whoever holds the ball decides; the computer decides by the same
rule whichever part it plays.

Stand-ins, each to be replaced when its engine contract lands:

- **The computer's crisis reply** is computed inside the player's move rather than
  as its own automatic step (automatic chains within one turn, asked on #719).
- **War** is reached from the briefing once the crisis call returns, not from inside
  the call (#732 run-ending completion).
- **A generic page's subject** is written to its locals when it is entered, rather
  than read from the visit's arrival record (#754).
"""
from __future__ import annotations

import hashlib
from collections import ChainMap
from collections.abc import Mapping
from typing import Any

from pydantic import Field

from tangl.core import Node, Priority, Selector
from tangl.journal.fragments import KvFragment
from tangl.presentation import KvRow
from tangl.core.behavior import BehaviorRegistry, DispatchLayer
from tangl.prose.naming import NamedActor, naming_dispatch
from tangl.prose.portraits import HasPortraits, portrait_dispatch
from tangl.story import Actor, Block, invocation
from tangl.story.fabula.materializer import action_template_from_spec
from tangl.story.scoped_offers import ScopedActionOffer, project_scoped_action_offers, withdraw_offer
from tangl.vm import Requirement
from tangl.vm import TraversableNode
from tangl.vm.runtime.frame import PhaseCtx

from . import rules
from .codec import BopCodec


class BoPCountry(Actor):
    """A nation. Minors are contested: they move through world processes."""

    region: str = ""
    importance: float = 0.0
    alignment: float = 0.0
    stability: float = 5.0
    insurgency: float = 0.0
    sphere: float = 0.0
    map_region: str = ""    # the country's id on the map plate, when not its label
    #: Changes of government: ``{year, event, toward}``, oldest first.
    history: list[dict[str, Any]] = []


class BoPPrincipal(BoPCountry):
    """A superpower: it sponsors policies and escalates or backs down in a crisis."""

    short: str = ""
    side: int = 1
    adventurousness: float = 1.0
    integrity: float = 127.0
    #: Contested nations it can reach overland (Crawford's ``Contigus``).
    borders: list[str] = Field(default_factory=list)


class Advisor(HasPortraits, NamedActor):
    """One of the President's advisors: a named speaker with Crawford's portrait."""


class MapBlock(Block):
    """The Situation Room map: the plate as media, the current view as key/value rows."""


class Briefing(Block):
    """The President's Daily Brief: where each crisis of the year is offered."""


class Profiled(Block):
    """A generic page bound to a subject: the keys named in ``binds``.

    Entering it records each key from the entering choice's authored payload, or
    else from the namespace of the page it was entered from, in its own locals. So
    one page serves every country, or every policy, or every pair, and its
    self-loops keep the subject. This stands in for the visit's own arrival record (storytangl #754).

    A self-loop's id is the same on every visit, so "source is cursor" cannot tell
    which subject the reader saw. The engine can: a submission names the step of the
    page it answers (``as_of``), and an answer to an earlier page is refused.
    """

    binds: list[str] = Field(default_factory=list)

    @property
    def subject(self) -> dict[str, Any]:
        return {key: self.locals[key] for key in self.binds}


class BoPPolicy(Node):
    """One sponsor's standing policy of one type toward one minor.

    ``pending`` is a provisional change: recorded and challengeable, with no
    effect until it settles.
    """

    policy_type: str
    sponsor_label: str
    target_label: str
    level: int = 0
    pending: int | None = None


#: The computer's own reckoning: its nerve enters the decision, not the stake.
HONEST = {"nerve": 0.0}


def _proposed(policy: BoPPolicy) -> int:
    """A policy's level as it will stand: its pending change, or else its level."""
    return policy.level if policy.pending is None else policy.pending


class Bop:
    """Read and change the world on behalf of authored text, conditions and effects."""

    def __init__(self, graph: Any, cause: Mapping[str, Any] | None = None) -> None:
        self.graph = graph
        #: The policy change a called crisis is about, from the call (``call.args``).
        self.cause = cause
        self.locals = graph.locals
        self.data = graph.locals["bop_data"]
        self.rules = self._level_rules()

    # -- lookups -----------------------------------------------------------

    def country(self, label: str) -> BoPCountry:
        return self.graph.find_one(Selector(has_kind=BoPCountry, label=label))

    def policy(self, sponsor: str, target: str, ptype: str) -> BoPPolicy:
        return self.graph.find_one(Selector(has_kind=BoPPolicy, label=f"{sponsor}_{ptype}_{target}"))

    def _policies(self) -> list[BoPPolicy]:
        return list(self.graph.find_all(Selector(has_kind=BoPPolicy)))

    @property
    def minors(self) -> list[BoPCountry]:
        return [self.country(label) for label in self.data["nations"]["minors"]]

    @property
    def principals(self) -> list[BoPPrincipal]:
        return [self.country(label) for label in self.data["nations"]["principals"]]

    @property
    def player(self) -> BoPPrincipal:
        return self.country(self.data["nations"]["player"])

    @property
    def computer(self) -> BoPPrincipal:
        return next(p for p in self.principals if p is not self.player)

    def other(self, principal: BoPPrincipal) -> BoPPrincipal:
        return self.computer if principal is self.player else self.player

    def title(self, ptype: str) -> str:
        return self.data["policies"][ptype]["title"]

    def preposition(self, ptype: str) -> str:
        """The word joining a policy to its country: "aid to", "treaty ties with"."""
        return self.data["policies"][ptype].get("preposition", "to")

    def level_name(self, ptype: str, level: int) -> str:
        return self.data["policies"][ptype]["levels"][level]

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

    @property
    def report(self) -> list[str]:
        """What the world processes did when the last year closed."""
        return self.locals.get("report", [])

    def prestige(self, label: str) -> int:
        side = self.country(label).side
        return rules.prestige([(c.importance, c.alignment) for c in self.minors], side)

    def leaning(self, country: BoPCountry) -> str:
        toward = next((p for p in self.principals if country.alignment * p.side > 0.15), None)
        where = f"toward {toward.short}" if toward else "neutral"
        return f"{where} ({country.alignment:+.2f})"

    def policy_text(self, sponsor: str, country: BoPCountry, ptype: str) -> str:
        policy = self.policy(sponsor, country.label, ptype)
        text = self.level_name(ptype, policy.level)
        if policy.pending is not None:
            text += f" (changing to {self.level_name(ptype, policy.pending)})"
        return text

    # -- the policy phase --------------------------------------------------

    def can_set(self, sponsor: str, target: str, ptype: str, level: int) -> bool:
        policy = self.policy(sponsor, target, ptype)
        current = _proposed(policy)
        return (not self.over and level != current and 0 <= level <= self.cap(sponsor, target, ptype)
                and self._troops_fit(policy, level))

    def cap(self, sponsor: str, target: str, ptype: str) -> int:
        """The highest level ``sponsor`` may hold: troops need a treaty or a border to carry
        them, and a government takes only as much military aid as its lean allows."""
        spec = self.data["policies"][ptype]
        top = len(spec["levels"]) - 1
        if "cap_by_treaty" in spec:
            top = min(top, spec["cap_by_treaty"][_proposed(self.policy(sponsor, target, "treaty"))])
        if "cap_by_border" in spec:
            top = min(top, spec["cap_by_border"][target in self.country(sponsor).borders])
        if "cap_by_lean" in spec:
            lean = self.country(target).alignment * self.country(sponsor).side
            top = min(top, sum(lean > bound for bound in spec["cap_by_lean"]))
        return top

    def _troops_fit(self, policy: BoPPolicy, level: int) -> bool:
        """Whether ``policy`` at ``level`` keeps its sponsor's troops under the ceiling."""
        troops = self.data["policies"][policy.policy_type].get("troops")
        if troops is None:
            return True
        committed = sum(self.data["policies"][p.policy_type]["troops"][_proposed(p)]
                        for p in self._policies()
                        if p.sponsor_label == policy.sponsor_label and p is not policy
                        and "troops" in self.data["policies"][p.policy_type])
        return committed + troops[level] <= self.rules["troop_ceiling"]

    def set_policy(self, sponsor: str, target: str, ptype: str, level: int) -> None:
        """Propose ``level``; proposing the standing level withdraws the change."""
        policy = self.policy(sponsor, target, ptype)
        policy.pending = None if level == policy.level else level

    def _headline(self, key: str, **names: Any) -> None:
        self.locals["news"] = [*self.news, self.data["news"][key].format(**names)]

    def _stake(self, policy: BoPPolicy, principal: BoPPrincipal) -> float:
        """What a proposed change is worth to ``principal``, from its own side of the desk."""
        return self._weighed(self.country(policy.target_label), policy.policy_type,
                             policy.pending - policy.level, principal, HONEST)

    def _weighed(self, country: BoPCountry, ptype: str, delta: int, principal: BoPPrincipal,
                 bias: dict[str, float]) -> float:
        """A change's stake for ``principal``, weighed through ``bias`` (empty is honest)."""
        magnitude = abs(delta) * self.data["policies"][ptype]["hurt_weight"] * country.importance
        factors = rules.stake_factors(country.alignment, country.sphere,
                                      self._obligation(principal, country), self._nerve(principal),
                                      principal.side, self.rules)
        return rules.weigh(magnitude, factors, bias)

    def _level_rules(self) -> dict[str, Any]:
        """The rules, with the chosen level's overrides on top."""
        base = self.data["rules"]
        return {**base, **base["levels"][self.locals.get("level", "intermediate")]}

    def set_level(self, level: str) -> None:
        """Choose the level of play; its rules override the defaults from then on."""
        self.locals["level"] = level
        self.rules = self._level_rules()
        self.locals["nastiness"] = self.data["rules"]["levels"][level].get(
            "nastiness_start", self.data["rules"]["nastiness_start"])

    def _obligation(self, principal: BoPPrincipal, country: BoPCountry) -> float:
        """Crawford's treaty obligation of ``principal`` toward ``country``."""
        return self.rules["obligations"][self.policy(principal.label, country.label, "treaty").level]

    def _rand(self, *keys: object) -> float:
        """Seeded dice in [0, 1): the same scenario seed and keys always roll the same."""
        text = "|".join(str(key) for key in (self.rules["seed"], *keys))
        return int(hashlib.sha256(text.encode()).hexdigest()[:12], 16) / 16 ** 12

    def _nerve(self, principal: BoPPrincipal) -> float:
        return rules.nerve(principal.adventurousness, self.locals["nastiness"])

    def _settle(self, policy: BoPPolicy, *, quiet: bool = False) -> None:
        policy.level, policy.pending = policy.pending, None
        if not quiet:
            self._headline("settled", sponsor_short=self.country(policy.sponsor_label).short,
                           level=self.level_name(policy.policy_type, policy.level),
                           policy=self.title(policy.policy_type),
                           preposition=self.preposition(policy.policy_type),
                           target=self.country(policy.target_label).name)

    def advance(self) -> None:
        """End the year: the computer objects, then makes its own provisional move."""
        self.locals["news"] = []
        self.locals["turn_year"] = self.year
        player, computer = self.player, self.computer
        self._hold_to_caps(player)
        # Weigh every proposal against the same settled world before any of them settles.
        proposals = [(policy, {p.label: self._stake(policy, p) for p in (computer, player)})
                     for policy in self._policies()
                     if policy.pending is not None and policy.sponsor_label == player.label]
        for policy, stakes in proposals:
            if policy.pending > policy.level and rules.objects(
                    stakes[computer.label], stakes[player.label], self._nerve(computer), self.rules):
                self._open(policy, challenger=computer, stakes=stakes)
                self._headline("challenged", rival_short=computer.short, sponsor_short=player.short,
                               policy=self.title(policy.policy_type),
                               preposition=self.preposition(policy.policy_type),
                               target=self.country(policy.target_label).name)
            else:
                self._settle(policy)
        self._computer_move()

    def _hold_to_caps(self, sponsor: BoPPrincipal) -> None:
        """Hold each proposal to what the year's proposals together can carry.

        A proposal was allowed when it was made, but a later one can take away what
        carried it: troops proposed under a treaty proposal that is then withdrawn.
        Nothing is weighed or objected to beyond what can actually go.
        """
        for policy in self._policies():
            if policy.sponsor_label != sponsor.label or policy.pending is None:
                continue
            cap = self.cap(sponsor.label, policy.target_label, policy.policy_type)
            if policy.pending > cap:
                held = max(cap, 0)
                policy.pending = None if held == policy.level else held
                self._headline("held", sponsor_short=sponsor.short,
                               policy=self.title(policy.policy_type),
                               preposition=self.preposition(policy.policy_type),
                               target=self.country(policy.target_label).name,
                               level=self.level_name(policy.policy_type, held))

    def _computer_move(self) -> None:
        """The computer's own policy, after Crawford's CompuAI.

        For each minor and policy type it proposes the level the country needs,
        scaled by how friendly or hostile it is and capped by the type's budget. A
        raise is then stepped down while it would matter more to the player than to
        the computer, so it does not start fights it expects to lose. The largest
        changes are made, up to ``computer_moves`` a year.
        """
        player, computer = self.player, self.computer
        proposals = []
        for ptype, spec in self.data["policies"].items():
            held = {c.label: self.policy(computer.label, c.label, ptype).level for c in self.minors}
            for country in self.minors:
                lean = country.alignment * computer.side
                friendliness = max(0.0, 2 * lean + self._obligation(computer, country) / 128)
                hostility = max(0.0, -2 * lean) * (1 + self.nastiness / 128)
                wanted = rules.need(spec["computer_need"], friendliness=friendliness,
                                    hostility=hostility, stability=country.stability,
                                    insurgency=country.insurgency, importance=country.importance,
                                    rules=self.rules)
                room = self.rules["budgets"][ptype] - (sum(held.values()) - held[country.label])
                level = held[country.label]
                top = min(self.cap(computer.label, country.label, ptype), room)
                target = int(rules.clamp(round(wanted), 0, max(top, 0)))
                if spec.get("computer_keeps"):
                    target = max(target, level)
                while target > level and (
                        self._weighed(country, ptype, target - level, player, HONEST)
                        > self._weighed(country, ptype, target - level, computer, HONEST)
                        + self.rules["restraint_slack"]
                        * self._rand("restraint", self.year, ptype, country.label)):
                    target -= 1
                if target != level:
                    proposals.append((abs(target - level) * country.importance, ptype, country, target))
        proposals.sort(key=lambda p: (-p[0], p[1], p[2].label))
        # Spend each budget as moves are chosen, so that raises together stay within it.
        totals = {ptype: sum(self.policy(computer.label, c.label, ptype).level for c in self.minors)
                  for ptype in self.data["policies"]}
        moves = 0
        for _, ptype, country, target in proposals:
            if moves == self.rules["computer_moves"]:
                break
            policy = self.policy(computer.label, country.label, ptype)
            if target > policy.level and (
                    totals[ptype] + target - policy.level > self.rules["budgets"][ptype]
                    or not self._troops_fit(policy, target)):
                continue
            totals[ptype] += target - policy.level
            moves += 1
            policy.pending = target
            self._headline("rival_move" if target > policy.level else "rival_cut",
                           sponsor_short=computer.short, policy=self.title(ptype),
                           preposition=self.preposition(ptype),
                           target=country.name, level=self.level_name(ptype, target))

    def question(self, sponsor: str, target: str, ptype: str) -> None:
        """The player challenges the computer's move; the computer answers at once."""
        policy = self.policy(sponsor, target, ptype)
        incident = self._open(policy, challenger=self.player)
        self._log(incident, "question", self.player)
        self._computer_turn(incident)

    def close_year(self) -> None:
        """Settle what nobody questioned, then run the world processes."""
        for policy in self._policies():
            if policy.pending is not None:
                self._settle(policy, quiet=True)
        self.locals["report"] = []
        news, self.locals["news"] = self.news, []
        # Every government weighs its protector as it stood when the year closed, so a fall
        # elsewhere this year cannot decide it, and the order of countries never matters.
        credibility = {p.label: p.integrity for p in self.principals}
        # Troops come home before they act, and a clash anywhere emboldens every
        # government check alike: both are settled before any country moves.
        for country in self.minors:
            self._withdraw(country)
        for country in self.minors:
            if self._clash(country):
                self.locals["tension"] = self.locals["nastiness"] = 127
                self._headline("clash", target=country.name)
        for country in self.minors:
            drift = rules.turn_drift([
                (p.side, self.policy(p.label, country.label, ptype).level, spec["effects"])
                for p in self.principals for ptype, spec in self.data["policies"].items()])
            d_insurgency, d_stability = rules.insurgency_pressure(
                country.insurgency, country.stability, self.rules)
            country.insurgency = rules.clamp(
                country.insurgency + drift.get("insurgency", 0) + d_insurgency, 0, 10)
            country.stability = rules.clamp(
                country.stability + drift.get("stability", 0) + d_stability
                - self.rules["stability_decay"], 0, 10)
            d_alignment = drift.get("alignment", 0)
            country.alignment = rules.clamp(country.alignment + d_alignment, -1, 1)
            if abs(d_alignment) >= self.rules["drift_threshold"]:
                up, down = sorted(self.principals, key=lambda p: -p.side)
                self._headline("drift_up" if d_alignment > 0 else "drift_down", target=country.name,
                               side_up=up.short, side_down=down.short)
            if country.insurgency >= self.rules["insurgency_alert"]:
                self._headline("insurgency", target=country.name)
            if country.stability < self.rules["unrest_below"]:
                self._headline("unrest", target=country.name)
            self._government(country, credibility)
            self._withdraw(country)   # a fallen government's protector loses its treaty
        for policy in self._policies():
            if self.data["policies"][policy.policy_type].get("lapses"):
                policy.level = 0
        self.locals["report"], self.locals["news"] = self.news, news
        self.locals["tension"] = max(0, self.tension - self.rules["tension_decay"])
        self.locals["nastiness"] = max(0, self.nastiness - self.rules["nastiness_decay"])
        for principal in self.principals:
            principal.integrity = min(127.0, principal.integrity + self.rules["integrity_recovery"])
        self.locals["year"] = self.year + 1

    # -- governments -------------------------------------------------------

    def _sum(self, country: BoPCountry, ptype: str) -> dict[str, int]:
        return {p.label: self.policy(p.label, country.label, ptype).level for p in self.principals}

    def _clash(self, country: BoPCountry) -> bool:
        """Troops for the government and the other side's troops for its rebels: the
        superpowers are fighting (Crawford sets their relations, nastiness and
        pugnacity to the limit)."""
        governing = self._sum(country, "intervention_government")
        rebels = self._sum(country, "intervention_rebels")
        return any(governing[p.label] and rebels[self.other(p).label] for p in self.principals)

    def _withdraw(self, country: BoPCountry) -> None:
        """Whatever a treaty, border or lean no longer carries is cut back (Crawford's
        ``MinorRej``): troops come home, and a cooling government refuses aid."""
        for ptype, spec in self.data["policies"].items():
            for principal in self.principals:
                policy = self.policy(principal.label, country.label, ptype)
                cap = self.cap(principal.label, country.label, ptype)
                if policy.level > cap:
                    policy.level = cap
                    self._headline(spec.get("cut_news", "rival_cut"), sponsor_short=principal.short,
                                   policy=self.title(ptype), preposition=self.preposition(ptype),
                                   target=country.name, level=self.level_name(ptype, cap))

    def _government(self, country: BoPCountry, credibility: dict[str, float]) -> None:
        """A government may fall to a coup or a revolution, or bow to pressure (Crawford)."""
        destab = self._sum(country, "destabilization")
        arms = self._sum(country, "arms_to_insurgents")
        troops = self._sum(country, "intervention_rebels")
        if rules.coup(country.stability, sum(destab.values()), self.rules):
            self._turnover(country, "coup", backers=destab)
        elif rules.revolution(country.insurgency, country.stability, self.rules):
            # Troops for the rebels count twice what arms do, as in Crawford.
            self._turnover(country, "revolution",
                           backers={p: arms[p] + 2 * troops[p] for p in arms})
            country.insurgency = 0.0
        else:
            self._finlandize(country, credibility)

    def _turnover(self, country: BoPCountry, event: str, *, backers: dict[str, int]) -> None:
        """A new government: it leans to whoever backed it, and turns on the side that lost.

        The losing side's treaty and aid end, and its integrity suffers in proportion
        to the treaty it failed to keep. After a coup the winner's arms to insurgents
        stop; after a revolution every side's support changes sides. Prestige
        follows from the new lean.

        Plotters and rebels stand against the government's camp. So when neither side
        backed them, or both backed them equally, the new government turns to the other
        camp, and the old camp still loses its client. A neutral government falls toward
        the +1 side, so the outcome never depends on listing order.
        """
        winner = max(self.principals,
                     key=lambda p: (backers[p.label], -country.alignment * p.side, p.side))
        loser = self.other(winner)
        country.alignment = rules.new_alignment(country.alignment, winner.side, self.rules)
        country.stability = self.rules["new_government_stability"]
        loser.integrity *= 1 - self._obligation(loser, country) / self.rules["obligation_scale"]
        for ptype in ("treaty", "economic_aid"):
            self.policy(loser.label, country.label, ptype).level = 0
        if event == "revolution":
            self._swap_sides(country, winner)
        else:
            self.policy(winner.label, country.label, "arms_to_insurgents").level = 0
        self._record(country, event, winner)

    def _swap_sides(self, country: BoPCountry, winner: BoPPrincipal) -> None:
        """After a revolution, arms and troops for the rebels are military aid and troops
        for the government, and what backed the old government backs the old regime in
        its turn. The winner's treaty rises until it carries its troops (Crawford)."""
        for principal in self.principals:
            for governing, rebels in (("military_aid", "arms_to_insurgents"),
                                      ("intervention_government", "intervention_rebels")):
                governing = self.policy(principal.label, country.label, governing)
                rebels = self.policy(principal.label, country.label, rebels)
                governing.level, rebels.level = rebels.level, governing.level
        troops = self.policy(winner.label, country.label, "intervention_government").level
        treaty = self.policy(winner.label, country.label, "treaty")
        carries = self.data["policies"]["intervention_government"]["cap_by_treaty"]
        treaty.level = max(treaty.level, next(t for t, top in enumerate(carries) if top >= troops))

    def _finlandize(self, country: BoPCountry, credibility: dict[str, float]) -> None:
        """The country gives way to the superpower pulling hardest, if it pulls hard enough."""
        pulls = []
        for principal in self.principals:
            protector = self.other(principal)
            pull = rules.finland_pull(self.policy(principal.label, country.label, "pressure").level,
                                      self._nerve(principal), country.alignment, principal.side,
                                      self.rules)
            resist = rules.defense(country.stability, self._obligation(protector, country),
                                   credibility[protector.label], self.rules)
            pulls.append((pull / resist, principal))
        ratio, winner = max(pulls, key=lambda p: (p[0], p[1].side))
        if ratio > self.rules["finland_ratio"]:
            country.alignment += (winner.side - country.alignment) * self.rules["finland_shift"]
            self._record(country, "finlandization", winner)

    def _record(self, country: BoPCountry, event: str, winner: BoPPrincipal) -> None:
        country.history = [*country.history,
                           {"year": self.year, "event": event, "toward": winner.label}]
        self._headline(event, target=country.name, winner_short=winner.short)

    def history_text(self, country: BoPCountry) -> str:
        """The country's changes of government, for its hub."""
        names = self.data["news"]["events"]
        return "; ".join(f"{names[h['event']]} in {h['year']}, toward {self.country(h['toward']).short}"
                         for h in country.history) or "none"

    # -- crises ------------------------------------------------------------

    def _open(self, policy: BoPPolicy, *, challenger: BoPPrincipal,
              stakes: dict[str, float] | None = None) -> dict:
        """Record an incident, with what the change is worth to each side."""
        respondent = self.country(policy.sponsor_label)
        stakes = stakes or {p.label: self._stake(policy, p) for p in (challenger, respondent)}
        record = {"id": len(self.locals["incidents"]), "year": self.year,
                  "challenger": challenger.label, "respondent": policy.sponsor_label,
                  "target": policy.target_label, "policy": policy.label,
                  "policy_type": policy.policy_type, "change": [policy.level, policy.pending],
                  "stakes": stakes,
                  "rung": self.top_rung, "status": "open", "log": []}
        self.locals["incidents"] = [*self.locals["incidents"], record]
        if challenger is self.computer:
            excess = record["stakes"][challenger.label] - record["stakes"][respondent.label]
            self._say(record, "objection", grade=rules.grade(excess, self.rules["reply_grade_step"], 5))
        return record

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

    @property
    def crisis(self) -> dict | None:
        """The incident this crisis call is about, open or resolved: its cause's record."""
        if self.cause is None:
            return None
        return next((i for i in reversed(self.locals["incidents"])
                     if i["policy"] == self.cause["policy"] and i["year"] == self.cause["year"]), None)

    @property
    def at_war(self) -> bool:
        return any(i["status"] == "war" for i in self.locals["incidents"])

    def causes(self) -> list[tuple[BoPPolicy, dict, dict[str, Any]]]:
        """This year's crises: each objection still open, and each Soviet raise still open to question.

        A cause is a policy change: the policy and the year it was raised. Each yields
        ``(policy, cause, action)``, the Action its contested nation offers at the briefing.
        """
        year, computer = self.turn_year, self.computer
        found = []
        for incident in self.locals["incidents"]:
            if incident["year"] == year and incident["status"] == "open" \
                    and incident["challenger"] == computer.label:
                policy = self.graph.find_one(Selector(has_kind=BoPPolicy, label=incident["policy"]))
                found.append((policy, {"text": f"Receive the Soviet ambassador about {self.country(policy.target_label).name}",
                                       "conditions": [f"bop.incident['id'] == {incident['id']}"]}))
        for policy in self._policies():
            questioned = any(i["policy"] == policy.label and i["year"] == year for i in self.locals["incidents"])
            if (policy.sponsor_label == computer.label and policy.pending is not None
                    and policy.pending > policy.level and not questioned):
                ptype, target = policy.policy_type, policy.target_label
                found.append((policy, {
                    "text": f"Question {computer.short}'s {self.title(ptype)} {self.preposition(ptype)} "
                            f"{self.country(target).name}",
                    "conditions": ["bop.incident is None"],
                    "effects": [f"bop.question({computer.label!r}, {target!r}, {ptype!r})"]}))
        return [(policy, {"policy": policy.label, "year": year}, action) for policy, action in found]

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

    @property
    def tension(self) -> float:
        return self.locals["tension"]

    @property
    def nastiness(self) -> float:
        return self.locals["nastiness"]

    @property
    def prestige_at_risk(self) -> int:
        """What backing down now would cost the player: the same projection settlement applies."""
        side = self.player.side
        before = rules.prestige([(c.importance, c.alignment) for c in self.minors], side)
        after = rules.prestige([(c.importance, a) for c, a in
                                self._settled_alignments(self.crisis, winner=self.computer)], side)
        return before - after

    def _settled_alignments(self, incident: dict, *, winner: BoPPrincipal
                            ) -> list[tuple[BoPCountry, float]]:
        """Each minor's leaning once ``winner`` takes the crisis, clamped as settlement clamps it."""
        target = self.country(incident["target"])
        stake = rules.stake(incident["rung"], self.top_rung, self.rules)
        return [(c, rules.clamp(c.alignment + winner.side * stake
                                * (1 if c is target else self.rules["credibility_share"]), -1, 1))
                for c in self.minors]

    def interest(self, label: str) -> str:
        """The advisors' word for how much ``label`` cares about the open crisis."""
        crisis, words = self.crisis, self.data["crisis"]["interest_words"]
        error = (2 * self._rand(crisis["id"], "interest", label) - 1) * self.rules["interest_noise"]
        return words[rules.grade(abs(crisis["stakes"][label] + error), self.rules["interest_step"],
                                 len(words))]

    def advice(self, key: str) -> str:
        """What advisor ``key`` says about the open crisis, read through that advisor's bias."""
        crisis, data = self.crisis, self.data["advisors"]
        if crisis["status"] != "open":
            return ""
        country, ptype = self.country(crisis["target"]), crisis["policy_type"]
        delta = crisis["change"][1] - crisis["change"][0]
        bias = data["advisors"][key]["bias"]
        advantage = (self._weighed(country, ptype, delta, self.player, bias)
                     - self._weighed(country, ptype, delta, self.computer, bias))
        advantage += (2 * self._rand(crisis["id"], "advisor", key) - 1) * self.rules["advisor_noise"]
        return data["lines"][rules.advice(advantage, self.rules["advice_step"], len(data["lines"]))]

    # -- the map ---------------------------------------------------------

    @property
    def map_view(self) -> str:
        return self.locals.get("map_view", next(iter(self.data["views"])))

    def set_map_view(self, name: str) -> None:
        self.locals["map_view"] = name

    @property
    def view_title(self) -> str:
        return self.data["views"][self.map_view]["title"]

    def view_label(self, view: str, country: BoPCountry) -> str:
        """The semantic label ``view`` gives ``country``: a band of one of its fields."""
        spec = self.data["views"][view]
        value = getattr(country, spec["field"])
        return spec["labels"][sum(1 for bound in spec["bounds"] if value >= bound)]

    def region(self, country: BoPCountry) -> str:
        return country.map_region or country.label

    @property
    def war_text(self) -> str:
        """How the war began: a standoff nobody broke, or an accident nobody chose."""
        war = next(i for i in self.locals["incidents"] if i["status"] == "war")
        return self.data["crisis"]["endings"][war.get("cause", "standoff")]

    @property
    def outcome_text(self) -> str:
        crisis = self.crisis
        part = "challenger" if crisis["challenger"] == self.player.label else "respondent"
        return self.data["crisis"]["outcomes"][part][crisis["status"]].format(
            other=self.computer.short, player=self.player.short, target=self.crisis_target.name,
            policy=self.title(crisis["policy_type"]),
            preposition=self.preposition(crisis["policy_type"]))

    def _log(self, incident: dict, move: str, actor: BoPPrincipal) -> None:
        incident["log"].append(self.data["crisis"]["log"][move].format(
            actor=actor.short, other=self.other(actor).short, rung=self._rung(incident["rung"])["name"],
            policy=self.title(incident["policy_type"]),
            preposition=self.preposition(incident["policy_type"]),
            target=self.country(incident["target"]).name))
        self.locals["incidents"] = list(self.locals["incidents"])

    def _say(self, incident: dict, kind: str, *, rung: int | None = None, grade: int = 0) -> bool:
        """Log the computer's own words from the reply grammar; return whether it had any."""
        replies = self.data["replies"][kind]
        slots = replies if rung is None else replies.get(str(rung))
        if not slots:
            return False
        words = []
        for i, slot in enumerate(slots):
            if "graded" in slot:
                words.append(slot["graded"][min(grade, len(slot["graded"]) - 1)])
            else:
                choices = slot["any"]
                words.append(choices[int(self._rand(incident["id"], kind, rung, i) * len(choices))])
        incident["log"].append("".join(words).strip())
        self.locals["incidents"] = list(self.locals["incidents"])
        return True

    def _step_down(self, incident: dict, actor: BoPPrincipal, *, grade: int = 0) -> bool:
        """Climb one rung, with what that costs the world; return whether that was war."""
        incident["rung"] -= 1
        rung, top = incident["rung"], self.top_rung
        if actor is self.player or not self._say(incident, "escalate", rung=rung, grade=grade):
            self._log(incident, "escalate", actor)
        self.locals["tension"] = min(127, self.tension + top - rung)
        self.locals["nastiness"] = min(127, self.nastiness + top - rung)
        actor.integrity = min(127.0, actor.integrity + self._reputation(incident, actor))
        if rung == 1:
            incident["status"] = "war"
            if actor is self.computer:
                self._say(incident, "war")
        elif self._rand(incident["id"], "accident", rung) < rules.accident_chance(
                rung, self.tension, self.rules):
            incident["status"], incident["cause"] = "war", "accident"
            incident["log"].append(self.data["crisis"]["accident"])
        return incident["status"] == "war"

    def _reputation(self, incident: dict, principal: BoPPrincipal) -> float:
        """Integrity at stake for ``principal``: its treaty obligation, weighted by its stake."""
        obligation = self._obligation(principal, self.country(incident["target"]))
        return obligation / 128 * incident["stakes"][principal.label] * self.rules["integrity_step"]

    def _computer_turn(self, incident: dict) -> None:
        computer, player = self.computer, self.player
        margin = rules.decision_margin(
            incident["stakes"][computer.label], incident["stakes"][player.label], incident["rung"],
            self.top_rung, self._nerve(computer),
            (2 * self._rand(incident["id"], "decide", incident["rung"]) - 1) * self.rules["noise"],
            self.rules)
        if margin > 0:
            self._step_down(incident, computer,
                            grade=rules.grade(margin, self.rules["reply_grade_step"], 5))
        else:
            if not self._say(incident, "back_down", rung=incident["rung"]):
                self._log(incident, "back_down", computer)
            self._resolve(incident, winner=player)

    def escalate(self) -> None:
        if not self._step_down(self.crisis, self.player):
            self._computer_turn(self.crisis)

    def back_down(self) -> None:
        self._log(self.crisis, "back_down", self.player)
        self._resolve(self.crisis, winner=self.computer)

    def _resolve(self, incident: dict, *, winner: BoPPrincipal) -> None:
        incident["status"] = "prevailed" if winner is self.player else "backed_down"
        policy = self.graph.find_one(Selector(has_kind=BoPPolicy, label=incident["policy"]))
        target, loser = self.country(incident["target"]), self.other(winner)
        sphere_shift = self.rules["sphere_step"] * (self.top_rung + 1 - incident["rung"])
        target.sphere = rules.clamp(target.sphere + winner.side * sphere_shift, -1, 1)
        loser.integrity = max(1.0, loser.integrity - 2 * self._reputation(incident, loser))
        for country, alignment in self._settled_alignments(incident, winner=winner):
            country.alignment = alignment
        step = self.rules["adventure_step"]
        self.computer.adventurousness *= (1 - step) if winner is self.player else (1 + step)
        if winner.label == incident["respondent"]:
            self._settle(policy)
        else:
            policy.pending = None
        self._headline("backs_down", loser_short=loser.short, target=target.name)
        self._lapse_stranded()

    def _lapse_stranded(self) -> None:
        """A crisis can take away what carried another proposal: a treaty refused leaves
        the troops it would have carried with nowhere to go. Those proposals are held to
        what is still carried, and their queued objections lapse unanswered."""
        for principal in self.principals:
            self._hold_to_caps(principal)
        for incident in self.locals["incidents"]:
            if incident["status"] != "open":
                continue
            policy = self.graph.find_one(Selector(has_kind=BoPPolicy, label=incident["policy"]))
            if policy.pending is None or policy.pending <= policy.level:
                incident["status"] = "lapsed"
                self._headline("lapsed", target=self.country(incident["target"]).name)
        self.locals["incidents"] = list(self.locals["incidents"])


#: This world's own handlers, consulted only for its stories (``get_authorities``).
bop_dispatch = BehaviorRegistry(label="balance_of_power", default_dispatch_layer=DispatchLayer.AUTHOR)


@bop_dispatch.register(task="gather_ns", wants_caller_kind=TraversableNode, wants_exact_kind=False)
def contribute_bop(*, caller: TraversableNode, ctx: PhaseCtx, **_kw: object) -> dict[str, Bop]:
    """Publish the facade wherever a Balance of Power story is being read.

    Inside a crisis call it is about the call's cause.
    """
    call = invocation(ctx)
    return {"bop": Bop(caller.graph, cause=call.args if call is not None else None)}


@bop_dispatch.register(task="provision_node", wants_caller_kind=Briefing, wants_exact_kind=False)
def offer_crises(*, caller: Briefing, ctx: PhaseCtx, **_kw: object) -> None:
    """Each contested nation offers one crisis call per cause it is party to this year.

    The call carries its cause as its payload, so one crisis scene serves them all.
    An offer whose cause is gone is withdrawn; an open call that names it keeps it,
    and its Action, until the call returns.
    """
    graph, stand = caller.graph, caller.graph.find_one(Selector(label="stand"))
    bop, live = Bop(graph), {}
    for policy, cause, action in bop.causes():
        label = f"crisis_{policy.label}_{cause['year']}"
        live[label] = (bop.country(policy.target_label), cause, action)
    for offer in list(graph.find_edges(Selector(has_kind=ScopedActionOffer))):
        if (offer.get_label().startswith("crisis_") and offer.get_label() not in live
                and "retired_offer" not in offer.tags):
            withdraw_offer(offer, ctx=ctx)
    for label, (nation, cause, action) in live.items():
        if next(nation.edges_out(Selector(has_kind=ScopedActionOffer, label=label)), None) is None:
            ScopedActionOffer(
                registry=graph, label=label, predecessor_id=nation.uid, successor_id=stand.uid,
                requirement=Requirement(provider_id=stand.uid),
                source_requirement=Requirement(uid=caller.uid),
                action_template=action_template_from_spec(
                    {**action, "successor_id": stand.uid, "return": True, "payload": cause}, label=label),
            )
    # This world's handlers run after the engine's, so ask the (idempotent) reconciler
    # again now that this pass's declarations are in place.
    project_scoped_action_offers(caller=caller, ctx=ctx)


@bop_dispatch.register(task="apply_update", wants_caller_kind=Profiled, wants_exact_kind=False,
                       priority=Priority.EARLY)
def bind_subject(*, caller: Profiled, ctx: PhaseCtx, **_kw: object) -> None:
    """Record the page's whole subject on entry; a self-loop keeps the one it has.

    The subject comes from the entering choice's own authored payload over the
    namespace of the page it was entered from, never from what a client sends with
    the choice, so the page's effects and its text always agree on whom they concern.
    """
    edge = ctx.incoming_edge
    if edge.predecessor is caller:
        return
    known = ChainMap(edge.payload or {}, ctx.get_ns(edge.predecessor))
    if missing := [key for key in caller.binds if key not in known]:
        raise ValueError(f"{caller.label} entered without its subject {missing}")
    caller.locals.update({key: known[key] for key in caller.binds})


@bop_dispatch.register(task="render_journal", wants_caller_kind=MapBlock, wants_exact_kind=False,
                       priority=Priority.LATE)
def render_map_view(*, caller: MapBlock, **_kw: object) -> KvFragment:
    """The current view as rows a client can bind to the plate: region id and semantic label."""
    bop = Bop(caller.graph)
    rows = []
    for country in bop.minors:
        label = bop.view_label(bop.map_view, country)
        rows.append(KvRow(key=country.name[:1].upper() + country.name[1:], value=label.replace("-", " "),
                          hint="tag", hints={"region": bop.region(country), "label": label}))
    return KvFragment(content=rows, source_id=caller.uid)


def get_authorities() -> list[BehaviorRegistry]:
    """This world's handlers, plus speaker naming and portraits for the advisors' lines."""
    return [bop_dispatch, naming_dispatch, portrait_dispatch]


def get_story_codecs() -> dict[str, BopCodec]:
    """Contribute the ``bop`` codec for this world's content directory."""
    codec = BopCodec()
    return {codec.codec_id: codec}
