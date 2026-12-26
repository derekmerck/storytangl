from __future__ import annotations
from pathlib import Path
from uuid import UUID, uuid5
import yaml
from pydantic import Field
from tangl.core import BehaviorRegistry, DispatchLayer, EntityTemplate, Selector, contribute_ns
from tangl.mechanics.demographics import (GenerationReceipt, GenerationRequest, HasDemographics,
    NameBank, complete_generation, name_catalog)
from tangl.mechanics.transaction import CallbackCommitment, TransactionOffer, TransactionCheck
from tangl.prose.naming import PersonalNamedActor
from tangl.presentation.projection import InfoAffordance, ProjectedSection, TableValue
from tangl.story import Action, Block, Player, invocation
from tangl.story.concepts.asset import CountableAsset, HasAssets
from tangl.story.scoped_offers import ScopedActionOffer, project_scoped_action_offers, withdraw_offer
from tangl.story.fabula.materializer import action_template_from_spec
from tangl.vm import Requirement

NAMES = name_catalog(overrides=(NameBank.model_validate(yaml.safe_load(
    (Path(__file__).parents[5] / "worlds/casting_desk/resources/names/sprite.yaml").read_text())),))
def get_token_catalogs(**_): return [NAMES]

class Kind(CountableAsset): pass
def menial(): return Kind.get_instance("menial") or Kind(label="menial")
menial()

FACILITIES = {"workshop": ("craft", 1), "corsairs": ("wings", 1)}  # skill used, places

class Faie(PersonalNamedActor, HasDemographics):
    hobbled: bool = False
    craft: int = 0
    wings: int = 0
    post: str | None = None
    pooled: bool = False  # written down once, now one of the count again
    folded: int = 0       # how many times someone was done with her
    generation_receipt: GenerationReceipt | None = Field(default=None,
        json_schema_extra={"include": True, "unstructurable": True})

class Catcher(Player, HasAssets):
    minted: int = 0  # identities written down so far
    drawn: int = 0   # times anyone was taken out; seeds which one comes next
    @property
    def pool(self): return self.wallet[menial()]
    def gain(self, n): self.wallet.gain({menial(): n})
    def kept(self): return list(self.member_sources(Selector(has_kind=Faie)))
    def _swap(self, faie, pool_delta, fail=False):
        """One transaction, two legs: a count on one side, custody on the other."""
        w = self.wallet
        step = (lambda: w.spend({menial(): 1})) if pool_delta < 0 else (lambda: w.gain({menial(): 1}))
        undo = (lambda: w.gain({menial(): 1})) if pool_delta < 0 else (lambda: w.spend({menial(): 1}))
        def custody():
            if fail: raise RuntimeError("second leg refused")
            (self.add_asset if pool_delta < 0 else self.remove_asset)(faie)
        TransactionOffer(label="swap", commitments=[
            CallbackCommitment("count", step, undo=undo,
                can_apply=lambda: pool_delta > 0 or self.pool > 0),
            CallbackCommitment("custody", custody)]).accept()
    def promote(self, mews, fail=False):
        faie = self.graph.get(next_out(self, mews))
        self._swap(faie, -1, fail)
        if faie.pooled: faie.pooled = False
        else: self.minted += 1
        self.drawn += 1
    def demote(self, faie):
        self._swap(faie, +1)
        faie.pooled, faie.post = True, None
        faie.folded += 1
    def assign(self, orders):
        """The one commit both routes use. All or nothing."""
        kept = {f.get_label(): f for f in self.kept()}
        posts = {k: f.post for k, f in kept.items()} | orders
        if orders.keys() - kept.keys() or any(v is not None and v not in FACILITIES for v in posts.values()):
            raise ValueError("no such creature or facility")
        for name, (_, places) in FACILITIES.items():
            if sum(v == name for v in posts.values()) > places: raise ValueError(f"{name} is full")
        for k, v in orders.items(): kept[k].post = v

# --- What the Catcher can currently know. Prose and info channels both read these. ---
def roster(p):
    return [{"key": f.get_label(), "name": f.personal_name.forms()["full"] if f.personal_name else "unnamed",
             "craft": f.craft, "wings": f.wings, "post": f.post or "idle"}
            for f in sorted(p.kept(), key=lambda f: f.get_label())]
def facilities(p):
    return [{"facility": n, "uses": skill, "filled": sum(f.post == n for f in p.kept()), "places": places}
            for n, (skill, places) in FACILITIES.items()]
CHANNELS = {"mews-roster": roster, "mews-facilities": facilities}

def address(mews, n): return uuid5(mews.uid, f"faie:{n}")
def next_out(p, mews):
    """Which creature the Catcher's hand closes on: each of the count is equally likely, and the
    folded are among them. Pure in (mews, state), so planning and the effect agree, and so does replay."""
    folded = [a for a in (address(mews, n) for n in range(p.minted)) if (f := p.graph.get(a)) and f.pooled]
    pick = uuid5(mews.uid, f"draw:{p.drawn}").int % max(p.pool, 1)
    return folded[pick] if pick < len(folded) else address(mews, p.minted)

class Mews(Block): pass
class Look(Block): pass

d = BehaviorRegistry(label="faie_spike", default_dispatch_layer=DispatchLayer.AUTHOR)
def catcher(g): return g.find_one(Selector(has_kind=Catcher))
@d.register(task="story_ready")
def ready(*, caller, **_):
    # LAZY starts with no authored cast realized; the protagonist is whole-story setup.
    if catcher(caller) is None: caller.add(Catcher(uid=uuid5(caller.uid, "player"), label="player"))
    catcher(caller).prepare_discrete_wallet()

@d.register(task="gather_ns", wants_caller_kind=Block, wants_exact_kind=False)
def symbols(*, caller, ctx, **_):
    call = invocation(ctx)
    out = {"player": catcher(caller.graph), "roster": roster(catcher(caller.graph)), "mews_block": caller.graph.find_one(Selector(has_kind=Mews))}
    if call and "faie" in call.args: out["subject"] = caller.graph.get(call.args["faie"])
    if isinstance(caller, Mews):
        p = catcher(caller.graph); nxt = caller.graph.get(next_out(p, caller))
        out |= {f.get_label(): f for f in [*p.kept(), nxt] if f is not None}
    return out

@d.register(task="provision_node", wants_caller_kind=Mews, wants_exact_kind=False)
def stock(*, caller, ctx, **_):
    """Shape in provisioning: the next creature exists, unheld, before anyone picks her."""
    g, p = caller.graph, catcher(caller.graph)
    p.prepare_discrete_wallet()
    if g.get(next_out(p, caller)) is None:
        g.add(Faie(uid=address(caller, p.minted), label=f"faie_{p.minted}", demographic={}, craft=(3, 9, 5)[p.minted % 3], wings=(8, 2, 6)[p.minted % 3]), _ctx=ctx)
    live = {f.uid: f for f in [*p.kept(), g.get(next_out(p, caller))]}
    for o in list(g.find_edges(Selector(has_kind=ScopedActionOffer))):
        if o.get_label().startswith("attend_") and o.predecessor_id not in live:
            withdraw_offer(o, ctx=ctx)
    for f in live.values():
        label = f"attend_{f.get_label()}"
        if next(f.edges_out(Selector(has_kind=ScopedActionOffer, label=label)), None) is None:
            ScopedActionOffer(registry=g, label=label, predecessor_id=f.uid,
                requirement=Requirement(), source_requirement=Requirement(uid=caller.uid),
                action_template=action_template_from_spec({"text": f"Attend {f.get_label()}",
                    "successor": "attend.look", "return": True, "conditions": [f"player.has_asset('{f.get_label()}')"], "unavailable_choice_disclosure": "hide", "payload": {"faie": f.uid}}, label=label))
    project_scoped_action_offers(caller=caller, ctx=ctx)

@d.register(task="apply_update", wants_caller_kind=Look, wants_exact_kind=False)
def name_her(*, caller, ctx, **_):
    f = ctx.get_ns()["subject"]
    if f.generation_receipt is None:
        f.personal_name, f.demographic, f.generation_receipt = complete_generation(
            GenerationRequest(name_parts={"given_name": True, "family_name": True},
                origin={"label": "Spire", "banks": {"sprite": 1}}, form="female"),
            personal_name=f.personal_name, demographic=f.demographic, receipt=None, ctx=ctx)

@d.register(task="advertise_story_info_channels", wants_caller_kind=Mews, wants_exact_kind=False)
def advertise(*, caller, ctx, **_): return [InfoAffordance(channel_id=c, label=c) for c in CHANNELS]

@d.register(task="get_story_info", wants_caller_kind=Mews, wants_exact_kind=False)
def info(*, caller, ctx, request, **_):
    out = []
    for c in request.requested_channels():
        if c in CHANNELS and (rows := CHANNELS[c](catcher(caller.graph))):
            out.append(ProjectedSection(section_id=c, title=c, kind=c, value=TableValue(
                columns=list(rows[0]), rows=[list(r.values()) for r in rows])))
    return out or None

@d.register(task="apply_update", wants_caller_kind=Mews, wants_exact_kind=False)
def post_orders(*, caller, ctx, **_):
    if isinstance(ctx.selected_payload, dict) and "orders" in ctx.selected_payload:
        catcher(caller.graph).assign(ctx.selected_payload["orders"])

def get_authorities(): return [d]
