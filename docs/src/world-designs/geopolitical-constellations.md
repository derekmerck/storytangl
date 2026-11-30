# Geopolitical Constellations: a Balance of Power pastiche

**Stage:** selected world-design / implementation proposal; not yet an executable world.  
**Implementation:** [#654 — Crawford-inspired geopolitical incidents (first vertical)](https://github.com/derekmerck/storytangl/issues/654).  
**Purpose:** bounded world-and-mechanics demonstration; a semantic port of Crawford-style geopolitical interactions into StoryTangl.  
**Reference:** Chris Crawford, *Balance of Power* (1985) {cite}`crawford_balance_1985`, and *Balance of Power: International Politics as the Ultimate Global Game* (1986) {cite}`crawford_balance_1986`.  
**Research lineage:** [showcase portfolio #395](https://github.com/derekmerck/storytangl/issues/395), [scoped concept projection #255](https://github.com/derekmerck/storytangl/issues/255), [mechanics convergence #332](https://github.com/derekmerck/storytangl/issues/332), and the separately parked [Project Deikto #643](https://github.com/derekmerck/storytangl/issues/643).

## Premise and experiential invariant

Play one of two Cold War superpowers in a changing international system. Nations have resources, political alignments, governments, opposition, and geographic relationships. Foreign aid, support for insurgencies, destabilization, and diplomatic challenges have consequential effects beyond the immediate choice. The other superpower can object, escalate, concede, or take its own initiatives; weaker regimes can change; the next international opportunity emerges from the altered world.

**The characteristic Balance of Power experience is a chain of indirect consequences, not an authored sequence of international incidents.** An intervention affects political stability and relationships; those conditions influence the opponent's response, possible crisis, and subsequent interventions. A text/CLI transcript and semantic journal are sufficient to demonstrate this before a map client or polished narrative.

This is a **pastiche and semantic port**, not a reconstruction of the original executable. Crawford's processes and qualitative dependencies are the specification to translate; exact 16-bit arithmetic, the original country count, historical numerical parameters, scoring, GUI, and every simulation formula are not required. Record approximations and departures rather than claiming numerical fidelity.

The near-term question is whether a small amount of world-specific code, expressed in existing StoryTangl vocabulary, yields *recognizably similar causal behavior*. The broader 90%-of-the-narrative-with-10%-of-the-domain-code intuition is a research hypothesis, not a performance claim.

**Direction of travel.** This world is an incremental step toward a general *concept constellation with emergent choices* framework, in the line of Crawford's later Erasmatron and Storytron work {cite}`crawford_assumptions_1999,crawford_chris_2005`: actors bound into roles around a cause, with available verbs and other actors' reactions emerging from state rather than from authored branches. Balance of Power is the starting point because its vocabulary is precisely bounded (a handful of policies, one crisis procedure, three world processes) and fully documented. Choices made here should not foreclose that generalization, but the framework is extracted from this and later consumers, not designed ahead of them.

## Crawford-ese to StoryTangl-ese

| Crawford concept/process | Proposed StoryTangl representation | Ownership |
| --- | --- | --- |
| Superpower or minor country | Persistent Nation concept/actor, role eligibility, relationships, and country state | World data and policies |
| Government and insurgents | Governing-power and opposition-power occupants of Nation assembly slots | World concepts/roles |
| Aid, soldiers, weapons, money | Resource definitions and wallet quantities where they are truly fungible | Existing asset machinery; world units |
| Population, geography, proximity, strategic value | Nation/region state and semantic graph relationships | World data |
| Diplomatic relationship, treaty, alignment | Persistent relationships/commitments and associated state | World model |
| Intervention, destabilization, treaty/policy change | Scoped affordances and normal Actions/effects | Domain handlers on existing VM |
| Insurgency, coup, Finlandization | World-update rules and possible incident/opportunity triggers | Domain-specific behavior |
| Crisis, challenge, escalation, retreat | Re-entrant GeopoliticalIncident episode with participant bindings, hosting an escalation ladder (CrisisLevel 9 → 1; back down or escalate) | Incident: world/story; ladder: crisis-specific game logic first, a reusable `mechanics/games` kernel if extraction is earned |
| Outrage, Hurt, bluffing, anticipation | Opponent strategy and per-policy Hurt functions over world state | World rules module |
| Adventurousness, Pugnacity | Per-principal state carried across crises: boldness record, and the momentum a crisis winner gains that intimidates the loser next time | World rules module |
| Prestige | Projection over nations' regard for each principal, weighted by military strength; not a wallet balance | World rules module |
| Computer-controlled opposing superpower | Deterministic actor policy choosing from available Actions | World behavior; not a second game engine |
| Annual/periodic world updates | Explicit world-tick transitions | World scene and domain handlers |
| Map and reports | Presentation of the same state, choices, and journal receipts | Client projection |

This is the *shell + spikes* shape described in the [composite game loops note](../api/mechanics/games/COMPOSITE_GAME_LOOPS_DESIGN.md): the re-entrant world scene is the shell (policies, annual processes, prestige), and the crisis is the spike (a short contest whose outcome feeds back into the shell).

Crawford's core processes are insurgency, coups, Finlandization/coerced alignment, and diplomatic crises. We can start with a much smaller subset and add the others after the first interaction works. A natural disaster creating rival relief and intervention opportunities is an attractive **later StoryTangl extension**, not a claimed feature of Crawford's original implementation. Likewise, the priest-versus-fruit-companies moral dilemma discussed in brainstorming is a useful design inspiration, **not an established Balance of Power scenario**.

## Proposed concept vocabulary

**Nation** is a persistent geopolitical actor-like concept: identity, population, economy, territorial/proximity facts, alignment and treaty relationships, and perhaps a small number of scoped affordance providers. It can satisfy different Participant role requirements by capabilities, not solely by a nominal major/minor class. A small world-local pair is enough to separate how countries participate: `BoPCountry(Actor, HasAssets)` for every nation, and `BoPPrincipal(BoPCountry)` for a superpower, which is to this world what the `Player` node is to a single-protagonist story (a published, high-scope provider). Roles still gate on requirements (`has_kind: BoPPrincipal` for challenger and respondent); the classes say what a country *can* do, not which slot it is in.

**PoliticalPower** is a durable actor-like concept or token representing a governing regime or organized opposition, with its own resources, policy disposition, and history. A Nation can have **governing_power** and **opposition_power** assembly/role slots. A coup or revolution changes the slot occupancy, not the Nation's identity. The distinction between a regime and its individual leader is *possible* but unnecessary for this proof.

**Participant** is a role contract in an incident: challenger, respondent, contested state, beneficiary, sponsor, or other incident-specific participant. Its occupant need not have a fixed object shape; it must satisfy the applicable requirement. The first implementation can use current Role/Selector/dependency facilities. Avoid a new universal political type hierarchy.

**Resources:** money, arms, or force counts may use CountableAsset/AssetWallet/HasAssets when the semantics are fungible and transactional. Wallets can also hold discrete members (loose tokens or other nodes) alongside fungible quantities, so an individually identified resource (a named military mission, a specific weapons system, an embassy) can sit in a wallet without needing an assembly slot. Population, geographic control, approval, and legitimacy are ordinarily state variables, not inventory. Decide whether soldiers are a count, asset, or derived military-strength quantity according to the rule being translated. Government and opposition wallets should not silently become the same wallet, nor should government-held funds imply ownership of all national resources.

*Later refinement, not part of the simple framework:* each nation can hold three resource pools: **national** (stays with the Nation through any change of regime: the police are still the police), **incumbent-bound**, and **opposition-bound**. When the balance of power shifts, some fraction of the incumbent and opposition pools trade places, so a coup captures specific resources rather than the whole country. The first slices may treat national resources as a single state block; nothing in them should assume that a regime change moves every resource.

A **principal** (`BoPPrincipal`) can sponsor great-power policies, challenge, and escalate or back down in a crisis. A **minor** (a plain `BoPCountry`) is the contested party and participates through world processes (insurgency, coups, Finlandization, its government and opposition), not as a crisis decision-maker; it may later have limited actions of its own. Start with USA and USSR as two configured principals and a few minors. Avoid encoding 'exactly two superpowers' as an engine invariant.

Illustrative authoring shape (not current schema):

~~~yaml
nations:
  nicaragua:
    classification: minor
    government: sandinista_government
    opposition: contra_opposition
    relations:
      usa: { affinity: -3, proximity: near }
      ussr: { affinity: 3, alignment: supportive }
political_powers:
  sandinista_government:
    wallet: { funding: 8, arms: 5 }
  contra_opposition:
    wallet: { funding: 3, arms: 2 }
~~~

These illustrative values are fictional testing fixtures, not historical measurements.

## GeopoliticalIncident: the first concrete slotted episode

A GeopoliticalIncident is a **persistent, role-bound Episode** whose configuration contributes choices and mutates shared state through ordinary VM handlers. Start with this concrete class/configuration; only extract shared slotted-episode facets after another consumer reveals what is genuinely common.

For example:

~~~text
GeopoliticalIncident #42
  type: diplomatic_challenge
  challenger -> USA
  respondent -> USSR
  contested_state -> Nicaragua
  contested_policy -> SovietMilitaryAid #19
  local state: challenge_level, pending_response, lifecycle
~~~

The *contested state* binds to the Nation, not necessarily its current governing power. If government changes, the Nation and incident can persist; eligibility and available decisions are recomputed in the current scoped namespace.

Keep three semantics distinct:

1. **Existential requirements:** enough appropriate participants, cause/policy, and context exist to instantiate the incident.
2. **Action availability:** mutable guards decide which contributed options can be activated now. Unavailable actions or an unavailable participant do not necessarily destroy an episode.
3. **Consequences:** world-specific handlers apply resource transfers, relationship changes, escalation, concession, stability/strength updates, and journal effects.

An incident needs **stable instance identity, causal provenance, and a lifecycle**. A repeated visit to the world hub must not duplicate an incident; a later, genuinely new challenge involving the same nations is allowed. Identity must include a causal subject/occurrence or equivalent stable instance key, not merely type + participants.

**A policy is a concept, not an incident subclass.** It lives on the graph as a stateful asset-like token: a singleton policy *type* (one of Crawford's eight) supplies shared defaults, and each `Token` instance for a sponsor–target pair holds its own state. It is held in the sponsor's discrete wallet and can fill a role such as an incident's *driving policy*. Like a complicated stage prop, it accumulates state: its current level, when it was exercised, how closely it has been followed, the penalty for violating it, and its brittleness (how easily it is damaged). Crawford's policies are standing per-pair levels, so the tokens can be materialized at setup and *changed* at UPDATE rather than created there. Its event history should come from journal entries tagged with the policy (#191) rather than a second log on the token; the token keeps derived state such as adherence and damage.

A policy also has **scope**, on two axes:

- **Countries it applies to.** Aid to Nicaragua has a scope of one. A doctrine or treaty spans a set: the Monroe Doctrine covers the western hemisphere, an alliance covers its members. Express the scope as a requirement or Selector over `BoPCountry` (region tags, treaty membership), so a per-pair policy is just a scope of one and no separate doctrine type is needed.
- **Crisis episodes it relates to**, in two directions:
  - *Engenders:* the policy owns offers. The Monroe Doctrine offers a hemisphere challenge whenever the opponent engages a country inside its scope. This is the landed owner → offer path, with the policy's country scope feeding the offer's availability; it waits only on exposure of world-scoped owners (#702).
  - *Applies to:* the policy is eligible to fill a role in, or donate options into, crises it did not start. A treaty lets its holder join a crisis over a member as ally, or grants an extra response there. This is ordinary role eligibility (the role's requirement checks that the contested country is in the policy's scope) or a relationship grant into the incident's scope, with RoleGrant as precedent.

Both scopes are state on the token, so they can change: a treaty gains a member, a doctrine is narrowed after a defeat, and brittleness can shrink the scope rather than only the level. Scope can be a predicate over durable country facts (a definitional scope such as "the western hemisphere") or a membership group the policy owns (an enumerated scope such as treaty members); both sit behind one `applies_to` check, with the reverse lookup derived from it, so offer availability and role requirements never test scope separately.

**Carved out versus costlier.** "The Monroe Doctrine no longer applies to Cuba once Soviet bases are built there" can mean two different things:

- **Carved out:** the definitional scope still says hemisphere, but Cuba is now an enumerated exception. The doctrine's offers and eligibility are hidden for Cuba.
- **Costlier:** Cuba stays in scope, but invoking the doctrine there costs more: higher stakes, a weaker bluff, a worse Outrage balance. That is a cost term reading current state, not a scope change.

These are the hider and changer facet types of [COMPONENT_DESIGN](https://github.com/derekmerck/storytangl/blob/main/engine/src/tangl/mechanics/assembly/COMPONENT_DESIGN.md), matching this brief's split between possibility and desire, so no special "weakened" mode is needed. Which one applies is decided by the policy's history. Challenged and lost: carve-out. Never challenged: carve-out, plus a credibility cost wherever the doctrine still applies. Challenged and won: neither, and the doctrine strengthens. A doctrine also serves as *evidence* in a crisis: it feeds Hurt and Outrage by making a challenge legitimate, and a carved-out doctrine stops supplying that legitimacy for that country. In Crawford, all eight policy types (economic aid, weapons to the government or insurgents, intervention for either side, destabilization, treaties, diplomatic pressure) share one crisis procedure. Keep three things distinct for each policy:

1. **Policy definition:** eligible sponsor, target, magnitude, cost, and its *direct world effects* (arms reach the insurgents, aid changes the economy, a treaty creates an obligation, troops change military strength). These are what make the world move; without them the simulation degenerates into prestige optimization with cosmetic policy labels.
2. **Reaction model:** how another principal judges the policy: *Hurt* (signed harm or help to the contested nation, scaled by magnitude and the nation's vulnerability), interests, obligations, the intervention weighting, and so the likelihood of a challenge.
3. **Incident resolution:** whether the policy survives a challenge, and what escalation or concession costs each side.

All eight policies belong in the behavioral inventory; the first vertical needs only one.

A new incident specialization is warranted when its required roles, local state, behavior, or lifecycle differ meaningfully, not because a policy name changes. These vary independently: a diplomatic crisis and a long-running trade negotiation could bind the same three nations yet need different procedures (and a natural disaster with a beneficiary and two rival aid sponsors differs in roles as well). That independence is itself an argument for the eventual constellation generalization.

**The escalation ladder: likely kernel, not yet a prerequisite.** Inside an incident, the crisis is a two-sided ladder from CrisisLevel 9 down to 1 (nuclear war): on each step the side holding the ball backs down (losing prestige and adventurousness) or escalates. Crawford's decision rule (Outrage computed for *both* sides and summed into an Outrage Excess, plus a bluff term that shrinks as the crisis worsens) is a strategy supplied by the world rules. The incident owns bindings and cause; the ladder owns the escalation sequence and terminal conditions; the rules own the judgment.

Implement the ladder initially with the existing `Game`/`HasGame` integration where practical, with crisis-specific state and handler logic. Extract a reusable escalation/brinkmanship kernel after the alternating-decision semantics are settled and a second consumer appears. The open question: `GameHandler.receive_move()` resolves a player move together with a preselected opponent move in one round. A human-versus-computer crisis may fit that as "my stand-firm or back-down, then your reply", but a computer-initiated or fully readerless crisis may not.

Use the ordinary affordance system: incident type, bound roles, participating nations/powers, and world context may contribute or constrain actions. The incident is the scoped interaction receiver, *not* a private game state machine or another action bus. Preserve provider/source, acting authority, and mutation-target provenance where needed. Whether intro/choice/outro requires multiple Episode nodes is an implementation choice; **begin with one self-reentrant incident and ordinary JOURNAL projections** unless distinct graph identities prove useful.

## World scene: re-entrant coordinator

A world-scoped scene or menu is the repeatedly visited continuation point. It does not own the incident rules. Its responsibilities are:

1. Gather current world state and existing active incidents.
2. Reconcile their lifecycle and live availability without advancing simulation time.
3. Discover realizable new opportunities; provision missing incidents deterministically and without duplication.
4. Surface a required urgent incident, or offer available non-urgent incidents and ordinary policies.
5. Return from an interaction, project resulting state, and offer an explicit **advance world** action.

**Re-entry is observation/planning, not a world tick.** Inspecting the map, reviewing incidents, or returning from a choice must not trigger repeated annual updates or resources. In particular, world updates do not run in the scene's enter or exit handlers; those may journal, but only the advance action mutates world time.

Crawford's own turn order gives the scene two modes:

1. **Policy phase:** the player sets policies toward nations, each an ordinary action.
2. **Advance ("next turn"):** the only world-time mutation; its UPDATE runs the rest of the turn.
3. **Objections:** the opponent evaluates the player's policies and may question them, opening crises.
4. **World processes:** insurgency, coups, and Finlandization update each minor.
5. **News phase:** headlines report the opponent's actions and process outcomes; the player may question any of them, opening crises.
6. Return to the policy phase.

Incident escalation can take multiple local rounds within a single world interval, consistent with StoryTangl's game-round versus story-turn precedent.

**When policies take effect.** Policies chosen in the policy phase are *provisional commitments*: recorded and challengeable, with no world effects yet. The objection step settles each one (tolerated, survived a crisis, or countermanded by backing down), and only settled policies apply their direct effects in the world-process step, which is also the first point at which world-update rules observe them. Crawford's own sample turn has this shape: policies set, Next Turn, then the challenges. A single rule for when effects occur means backing down never has to reverse a journaled transfer, and revisiting a crisis cannot apply a policy twice. Open for Pass 0: whether a news-phase challenge that the opponent loses reverses an already-applied effect or only stops the policy carrying into the next turn.

Urgency is a scheduling predicate/priority, not an inherent incident subtype. A newly offered foreign-aid action may be discretionary; responding to an escalated challenge may be mandatory. An urgent incident without a legally resolvable response needs a defined automatic outcome or a clear validation failure, never an inescapable hub.

Initial opposing-superpower decisions may be resolved by a simple deterministic policy selecting from the *same offered Actions*. Human navigation of one side, AI navigation of the other, and fully readerless operation should share the rule and mutation path; no need to implement multiple live lanes here.

## First playable proof: deliberately small

**World fixture:** two principals (USA, USSR), 2–4 minors with varied alignments/proximity, one government and opposition slot per minor, a few resource counts, and a handful of relations. A map is optional. One text/Service client is enough.

**First incident:** the USA chooses to alter assistance or intervention toward a minor. The USSR can tolerate the policy or challenge it; a challenge opens an incident with at least *escalate* and *back down/concede* choices. Resolution updates one or more resources and diplomatic relationships and returns to the world scene.

**Causal continuation:** a world tick updates domestic political conditions (even with a deliberately coarse equation), and the changed state affects the next available policy or incident. A second slice can allow a coup/insurgent victory to rebind the governing_power slot without replacing the Nation.

Illustrative expected semantic trace:

~~~text
t0: USA, USSR, Nicaragua + political powers/materialized state
t1: world hub offers eligible intervention toward Nicaragua
t2: USA nominates aid/intervention -> provisional, challengeable commitment
t3: explicit advance; USSR policy selects challenge -> Incident #42 binds roles/cause
t4: USA/USSR alternate within Incident #42 -> escalate or back down
t5: crisis resolves -> policy survives or is countermanded; prestige/affinity change
t6: world processes -> surviving policies apply effects; government/opposition/stability update
t7: hub offers a changed frontier because earlier choices mattered
~~~

The trace, not authored dialogue or a polished map, is the initial acceptance witness.

## First implementation passes

**Pass 0 — audit and translation.** Inspect currently landed Episode, Role, dependency/provisioning, fanout, scoped namespace, asset-wallet, assembly, VM, journaling, and re-entrant game/sandbox contracts. Build a small Crawford-process-to-handler inventory, noting deliberate simplifications and any true missing capability; include the policy commitment/effect timing rule and how the alternating crisis maps onto the current game round contract. Don't mistake aspirational design notes for shipped APIs. Also record what actor-first discovery (#665, below) would need from the same binding path (enumerating candidate role fillers for an action rather than for a known situation) so the first consumer doesn't foreclose the second.

**Pass 1 — static fixture and one interaction** (scoped in *Bounded first plan* below). Seed principals/minors/powers and relationships; construct one incident explicitly; render choices through ordinary VM/Service; execute one challenge/concession and obtain a meaningful journal receipt. No automatic generation required yet.

**Pass 2 — re-entrant hub and generative discovery.** Return from an incident to the same world scene; distinguish re-entry from world advancement; discover/provision one new incident from state; make duplicate-instance suppression and urgency ordering deterministic.

**Pass 3 — autonomous opponent and consequences.** Select the second principal's response through an initial simple policy; perform explicit world ticks; verify one chain in which earlier resource/diplomatic mutations alter later opportunities. Support a fully readerless trace with the same handlers.

**Pass 4 — recognizable BoP behavior.** Add an additional world-update process (insurgency or coup) and test that government/opposition slots can change while the Nation persists. Refine equations, data coverage, and presentation only after the narrow mechanics work.

**Later and separately:** [Prom Week social situations as a second slotted-episode consumer (#665)](https://github.com/derekmerck/storytangl/issues/665); alien/historical data swap; national / incumbent / opposition resource pools; richer event types such as natural disasters; further behavioral substitution; extraction of common slotted-episode responsibilities; genuinely different-domain validation; multiplayer navigator lanes (use [#346](https://github.com/derekmerck/storytangl/issues/346) / the Lost Worlds proof rather than inventing this infrastructure here); sophisticated agent models; full map/polish. Project Deikto remains a possible future consumer, not a prerequisite.

Two crisis refinements to revisit once the plain escalate/back-down ladder works:

- **Incident escrow.** Each incident holds its own stake pot: it opens in proportion to the challenged policy's magnitude and the contested nation's prestige value, and each escalation step pays more in. The winner takes the pot; a side that backs down claws back a share that shrinks as CrisisLevel rises. This makes Crawford's "loss increases with the severity of the crisis" explicit, inspectable state. Keep it a holding the principals pay into, with "winner takes" an ordinary transfer, so prestige stays a projection over relations rather than becoming a balance.
- **Attention budget.** Each principal has a bounded pool of attention or soft power per world interval, refreshed on the world tick. Escrowed attention stays locked while its incident is open, so a crisis held open in one region weakens a principal's reach elsewhere. This couples concurrent crises through opportunity cost, which Crawford's independent, sequential crises lack. Consequences: the opponent's decision rule gains an opportunity-cost term alongside Outrage Excess (record this as a deliberate departure from Crawford); crisis ordering within a turn becomes an allocation problem; and incidents may stay open across turns with their escrow intact. A strategy of continually raising stakes until the opponent can't keep up, short of war, should then emerge from the rules rather than being scripted.

## Packaging: three swappable axes

Start as a demo world (`worlds/balance_of_power/` with a `domain.py`, like `colony_loop`), but keep three axes separate from the first PR, because each planned follow-up swaps exactly one of them:

| Axis | Lives in | Swap test |
| --- | --- | --- |
| **Kernel:** escalation ladder | Crisis-specific game logic at first; `mechanics/games` once extracted | Reusable with no Balance of Power knowledge |
| **Rules:** Outrage/Hurt, world processes, opponent strategy, prestige projection | World-local rules module that reads state only through the bound concepts, never the fixture directly | *Same rules, different world* |
| **World:** nations, powers, relations, prestige values | YAML fixture | *Different rules/events, same world* |

**Vanilla BoP and BoP-plus.** Policy history, brittleness, carve-outs, scope damage, incident escrow and the attention budget all depart from Crawford, mostly by making his model more substantive. None belongs in the baseline. The baseline should be recognizably Crawford, and a *BoP-plus* variant should sideload extra domain code (additional handlers and rules on the same concepts). The baseline keeps Crawford's 1980s events; BoP-plus also gets its own contemporary events content, since the brinkmanship is as dangerous now and only more familiar. That makes the plus layer a test of both axes at once, *different rules* and *different world*, over one codec and one set of concept types, and a good demo in its own right. The baseline must not foreclose it: policies are tokens with scope behind `applies_to`, their events are journaled with the policy's identity, and rules read state only through bound concepts. With that, BoP-plus adds handlers and state fields rather than reshaping the baseline. If a plus feature needs a baseline type or call site changed, record it as a design finding.

The third follow-up, *different rules and events in a different world*, is the genuinely-different-domain test. Promote code out of the world (into `mechanics/` or a sibling example package) when there is demonstrated reuse or the world-local placement becomes awkward. A data-only world swap that needs no code move is itself evidence that the separation already works. Do not start in a separate repository: the point is to surface engine friction, not to hide it behind a consumer boundary.

## Evidence and acceptance

The core witness for the first vertical is deliberately narrow:

1. **A policy is offered and selected:** the USA proposes military aid to an opposition faction in a minor.
2. **A response is generated from world state:** the USSR evaluates Hurt, relationships, and interests, then challenges or tolerates.
3. **A crisis can resolve:** the parties alternate escalate/back-down decisions until one backs down or a terminal state is reached.
4. **Consequences are committed:** the policy survives or is countermanded; resources and relationships change accordingly.
5. **Re-entry shows a different opportunity space:** the world scene reflects the consequences with no duplicated incidents, hidden ticks, or repeated mutations.

Coups, a full resource economy, a map, all eight policies, and a second world are not needed to recognize success.

Record focused automated tests and an inspectable supported-client/service transcript demonstrating:

- First fixture loads with durable distinct nations and political powers; expected resources and relations are visible.
- Participant requirements reject invalid candidates and bind the intended actors.
- A single incident is encountered, acted on, resolved, and journaled using the existing VM.
- Re-entry is idempotent: no extra incident, no implicit simulation tick, no repeated transfer.
- New incidents are provisioned *because state permits them*, with stable identities; recurring but distinct causes remain distinguishable.
- An urgent incident can interrupt discretionary selection without soft-locking the interaction.
- A deterministic opposing policy chooses from the same legal action set as a human navigator.
- At least one consequence changes subsequent affordance availability or incident generation; no hard-coded plot-branch sequence.
- A regime change rebinds political-power slots without losing nation identity (second slice).
- Seeded replay reproduces the same semantic consequences/incident identities; record world-specific residual and any framework friction.

**Failure is informative.** If this requires bespoke parallel scheduling, action dispatch, hidden state duplication, or per-incident graph reconstruction, document the friction before promoting an engine abstraction.

## Related structure: wallets, assemblies, and incidents

An observation to keep in view, not a reason to change the plan. A wallet, an assembly, and an incident are all ways of binding existing concepts into a configuration whose relationships carry meaning and sponsor behavior:

| Structure | Binding semantics | What the configuration affords |
| --- | --- | --- |
| Wallet | Holder possesses fungible quantities and discrete member nodes, with no slots, budget, or member-to-member relationships | Spend, transfer, acquire; move members in or out |
| Assembly | Components occupy constrained functional slots | Install, replace, activate capabilities |
| Incident | Participants occupy contextual roles in a situation | Challenge, escalate, concede, resolve |

Read top to bottom, each row adds structure to the one above: a wallet is roughly an assembly with no component slots, budget, or member relationships, and an incident adds temporal identity and resolution to slot-like role binding. The assembly already sits closest to a constellation: a structure of requirement slots whose occupants contribute affordances. The [component design note](../api/mechanics/assembly/COMPONENT_DESIGN.md) has most of the vocabulary. Its *context-bound facets* are this point stated for components: the same concept contributes different behavior depending on the binding through which it is encountered (a sword in a bag offers *drop*; in a weapon slot, *attack*; in a `disputed_property` role, *claim* or *return*). Its association substrate covers when and whether a binding is admitted, and it explicitly defers an N-party generalization, which is roughly the shape an incident needs.

This world already layers the structures: a Nation is an assembly (governing and opposition slots), an incident is a constellation over nations and a policy, and a policy's direct effects act on wallets: moving quantities, moving member nodes in or out, or adjusting state on member nodes. The causal cascade (incident settles policy → policy changes wallets → wallets change capabilities → capabilities change the next realizable incidents) runs through ordinary concepts and bindings, and one concept can sit in several of these structures at once without being duplicated.

Two cautions keep the analogy honest. The structures are not one class: a wallet's fungible quantities are not individually identified participants (its discrete members are, but they carry no slot or relationship to each other), and an assembly is mostly static while an incident has temporal identity, progression, and resolution. What may generalize is the shared machinery (role-constrained membership, scoped contribution, binding changes, affordance projection), not a superclass. So when GeopoliticalIncident needs slot or binding behavior, look at assembly first as the example to copy, and record where it fits and where it doesn't. Since [#662](https://github.com/derekmerck/storytangl/issues/662), assembly slots are themselves graph-owned discrete wallets whose membership neither reparents members nor implies exclusive custody ([ASSET_DESIGN](../api/story/concepts/asset/ASSET_DESIGN.md)), which is what role binding needs: one actor can fill roles in several open episodes at once. A role slot can probably *be* that primitive (eligibility via `can_assign`, cardinality via capacity, escrow or attention via slot budget). Build on the graph-backed `ComponentManager` path, not the standalone `SlottedContainer` backing that is slated to retire ([COMPONENT_DESIGN](../api/mechanics/assembly/COMPONENT_DESIGN.md)). *Slotted episode* (the working name, by analogy to slotted components; earlier drafts said ConceptConstellation) may turn out to name a capability that emerges from composing existing primitives rather than a new mechanic family.

## Declarative scenario authoring (relation to #702 and #703)

*Synced 2026-11-20 with #706–#712 and the revised [#703](https://github.com/derekmerck/storytangl/issues/703); engine status re-checked 2026-11-30 against #713–#759 (see* Engine status for BoP *below). The earlier version used terms #703 has since retired.*

[#702](https://github.com/derekmerck/storytangl/issues/702) promotes sandbox's scoped sponsor → receiver contribution path into ordinary Story/VM provisioning. #710–#712 landed its first slices: an owned Scene declares `offer: {source_requirement, once, availability}`, EAGER materialization binds one shared affordance from owner to scene, and provisioning projects an ordinary call Action at each receiver whose site or ancestor matches, discovering owners only from the receiver's namespace and bound roles/settings. An Actor, a Location, or (since #712) a bound scene Role can own an offer. #703 proposes the second pass: providers veto through their own availability policy, and an optional claim pass keeps each provider within its capacity.

**The principle: any concept in scope may donate shape; state decides what is active.** Which concept owns a scenario is an authoring choice, not a different mechanism. **An owner need not fill a slot:** it may fill one itself, through its holder, or not at all. BoP has three natural donor kinds:

- **Nation-owned:** a Cuban missile crisis that *must* involve Cuba, with options specific to Cuban personalities. Cuba fills the contested role.
- **Policy-owned:** a Monroe Doctrine that offers a crisis whenever the opponent engages a western-hemisphere nation. The doctrine's holder fills the challenger role.
- **The rule-set bank:** general crises that fill every role from what is in scope.

| Authored layer | Landed path or missing contract | BoP meaning |
| --- | --- | --- |
| Scenario + activation | Landed for fixed owners in scope (#710–#712) and generated hub-local offers (#721, #733). Missing: custody and world-scoped owners | Nation-, policy- or bank-owned crisis |
| Participants | Landed: authored scene Roles, optional via `hard_requirement=False`. Missing: roles filled at match time | Challenger, respondent, contested Nation, optional ally |
| Responses by attitude | Domain logic over ordinary Actions and availability | Pugnacity and Adventurousness choose a stance |
| Escalation episodes | Landed: ordinary Blocks with UPDATE/JOURNAL | Ladder rungs |

**Vocabulary** (revised #703): *owner* (where an offer is discovered), *receiver* (where it attaches), *provider* and *beneficiary* (who fills a role; who receives a grant), *availability policy* (a provider's own "can I serve now"), *capacity* (what a provider can hold during one planning pass, a count or a budget), *claim pass* (an optional, read-only ordered pass over capacity), *witness* (what matched, carried on a live binding). A "slotted episode" is an episode with roles and a "soft slot" an optional role; neither is a new type. A durable record of what was kept (which cause, who was present) belongs to the consumer and may outlive the binding (#255). The earlier terms "cast, then keep", "preempting claim" and "match record" are retired.

Four conditions keep the declarative form expressing the model rather than hiding it:

1. **Per-cause identity is consumer policy.** A shared offer's `once` reads destination history, which is right for one conversation and wrong for crises: a new challenge to a new policy is a new crisis. Neither `once` nor a claim preview supplies an instance key. The world keys each incident record by its cause and decides whether repeated causes may recur. Because policy tokens are standing, the cause is a policy *change* (the token plus the turn it was raised), not the token itself: the same aid policy can be challenged again at a new level.
2. **For BoP, attitude ranks; it rarely filters.** Crawford offers two responses at every rung (escalate or back down), and the computer's pick is a numeric judgment (Outrage Excess plus bluff). Attitudes weight the computer's side and only occasionally gate it. The human principal always sees every legal response.
3. **Rungs are shared; scenarios add overlays.** The ladder owns generic rung episodes; scenarios contribute prose to them. Deltas such as prestige and adventurousness losses come from the rules, not authored constants.
4. **How a response is taken is separate from whether it shuts out others.** A donation will carry its trigger, a choice by default (#702; not yet a `SceneOffer` field). The computer's reply needs no trigger at all while it is computed inside the human's round (see the plan below).

**Attention is availability over kept state, not a claim.** Revised #703 separates three things: a claim holds capacity during one planning pass; spending is a state change; attention held while an incident is open is neither. It is an availability policy that reads the consumer's open incident records. Urgency ordering among concurrent crises is the claim pass, and only matters once crises compete for a principal's attention or a contested nation.

Two hazards. The reaction check (every principal judging every new policy) is a genuine cross-product, but it belongs to the world tick's UPDATE, which stores its judgments; planning reads them as plain predicates. And donors are named by reference; nothing here should force Nations or policies to become hierarchical episode owners.

### Bounded first plan

One policy, one cause, one incident, its legal responses, the opponent's policy, consequences and an explicit world tick. It deliberately uses receiver-authored calls from the hub, as Pass 1 and Crossroads Receiver First do, so it needs no donation slice beyond what has landed.

**Participants and their dependency contracts**

| Participant | Type | Contract |
| --- | --- | --- |
| USA, USSR (principals) | `BoPPrincipal(BoPCountry)` | Bound to hub Roles (`Role` is `Dependency[Actor]`, hard). A fixed cast, so authored roles suffice. Sponsor, challenge, escalate, back down. |
| Nicaragua (contested) | `BoPCountry(Actor, HasAssets)` | Bound to a hub Role. Contested only; no crisis decisions. Government and opposition are local state in slice 1; Pass 4 rebinds them while the Nation persists. |
| US aid to Nicaragua (driving policy) | `Token` of an aid policy type, held in the USA's discrete wallet | Country scope of one (Nicaragua). Materialized at setup at level 0. The nominate Action's UPDATE raises its level and marks it provisional; the tick settles or countermands it. Fills the incident's driving-policy role; carries exercise turns, adherence, violation penalty and brittleness. |
| Crisis | One authored `Scene` called from the hub | The procedure, not the instance. Which cause it is resolving is read from the consumer's incident record. |
| Resources | Fungible amounts through `HasAssets` on each country | Counted quantities; prestige stays a projection over relations. |

**Available engine APIs**

- Story roles, Actions with `conditions`, `effects`, `return` and `once`; Scene `action_name`; `HasAvailability` predicates with blockers and disclosure.
- `on_update` handlers for the advance Action's world tick; `on_journal` for news; `on_gather_ns` for world readouts.
- `HasAssets` (fungible counts plus `DiscreteAssetWallet` membership); `Token` over a `Singleton` type for policies; `Player` as the precedent for a published, high-scope provider node. The progression mechanic's `HasWallet` is a thinner currency dict; the story-layer `HasAssets` is the fit here because policies are discrete members.
- `Game` / `HasGame` / `GameHandler.receive_move()`: one round is a player move plus a preselected opponent move. That fits a human-versus-computer crisis: the human escalates or backs down, and the computer's reply is computed in the same round.
- Constructor-form JSON restore and CLI/Service witnesses, as Crossroads uses; `Ledger.get_slice()` with a `Selector` for journal reads such as a policy's history (#191, via #290).
- Generated receiver-local offers: an `on_provision` handler reconciles labelled `ScopedActionOffer`s carrying an `Action` template (`add_local_action_offer`), and ordinary scoped reconciliation owns the executable Actions. Sandbox Wait and map travel use this (#721, #733). It is the landed way to put one "challenge this policy" offer per provisional policy on the hub.

**Required domain logic**

- *Policy:* the nominate Action raises a standing policy token's level and marks it provisional; only settled policies apply direct effects, in the world tick, which also records the exercise and updates adherence. A countermanded or backed-down policy takes damage scaled by its brittleness, and violating a settled one costs its penalty.
- *Reaction model:* at the tick, the USSR computes Hurt for each provisional US policy and challenges above a threshold, opening an incident record keyed by that policy change.
- *Ladder:* CrisisLevel, who holds the ball, and the two legal responses as Actions gated by level. Level 1 ends automatically; war is a defined terminal outcome, never an inescapable hub.
- *Opponent policy:* a deterministic reply rule (Outrage Excess plus a bluff term shrinking with CrisisLevel), applied inside the human's round.
- *Consequences:* backing down countermands or concedes; prestige and adventurousness move through relations; the record closes.
- *World tick:* objections → world processes (settled policies apply; one coarse stability update) → news. Only the advance Action's UPDATE ticks; re-entry never does. Advance is unavailable while an incident awaits the human.
- *Consumer policies:* the incident record keyed by cause (condition 1), and, deferred until two crises can coexist, attention as availability over open records.

**Engine status for BoP** (re-checked 2026-11-30, through Part 4b; none of the open items blocks this plan)

*Landed and usable now:*

| Capability | Landed in | Planned BoP use | Adopted? |
| --- | --- | --- | --- |
| Owned-scene offers from Actor, Location or bound-Role owners, reconciled at each matching receiver | #710–#712; Crossroads pair #711 | Nation-owned crises once nations are in the hub's scope | No. Crises are entered by plain jumps from codec-generated choices |
| One template-backed Action offer path shared by scene calls, sandbox location actions and Wait | #717, #721, #733 | Per-cause challenge offers generated at the hub (above) | No. The codec writes one conditioned question choice per cause instead |
| Frozen EAGER stories establish scoped offers at setup and refuse new bindings at runtime | #722 | Optional; the re-entrant hub can stay mutable | No (not needed) |
| Latent destinations assembled in their own scope before admission | #728 | A crisis scene prepared only when its offer is selected | No |
| Authored Block actions kept on world templates, not embedded in runtime Blocks | #735 (partial #734) | Smaller graphs per hop with ~60 nations | Yes, implicitly |
| Replay recorded at settled choice boundaries | #730 | Readerless traces and restore witnesses | Yes, for restore witnesses; readerless play is not built |
| `MenuBlock` fanout over tagged blocks | Story core | The stamped navigation form (#755) | Yes, in `navigation: stamped` |
| Assembly / gating / walking contract | #719 (design target) | Carve-out as a relationship-input change; costlier as a live gate | Not yet exercised |

Adopting the owned-scene and template-backed offers is the main open choice on the BoP side. It would replace the codec's question choices and plain-jump crises with the scoped-offer path BoP was meant to witness, and it would press on invocation context (below).

*World-local stand-ins in BoP.* Each is named in `domain.py` or in this brief, and each is to be deleted when its engine contract lands:

| BoP does now | Stands in for | Tracking |
| --- | --- | --- |
| A `Profiled` page writes its subject to its own locals on entry (navigation slice) | The visit's arrival edge and payload on the phase context, retaining the whole resolved subject | #754 |
| The crisis block reads the open incident from world state (`crisis_id`) | Invocation context: a donated scene seeing its caller and its cause | Asked on #719; scoped-donation follow-up under #255. No issue of its own |
| Moscow's crisis reply is computed inside the player's move | Chains of automatic steps within one turn | Asked on #719; related to #560 |
| War jumps to a terminal block; crises are entered by plain jumps so no call stays open | Call completion and run ending inside an open call | #732 |
| Map regions bound by `ui:plate:world:<region>` tags (Part 3c) | A Story-level map plate declaration | Promotion target only; nearest are #410 and #419 |
| A government is lean, grip and history on `BoPCountry` (Part 4) | PoliticalPower occupants of governing and opposition slots, rebound on a change of government | Promotion target only; the BoP+ direction |
| Policies are graph concepts with `level` and `pending` | Policy tokens in a sponsor's wallet, so doctrines can own crises | Custody exposure as donor scope, #236 and #255 |

*Engine questions BoP raised:*

| Question | Status | Tracking |
| --- | --- | --- |
| A submitted choice must leave the cursor ("do"); digressive moves take a provisioned "jump" that marks its target forced | Contract approved; PR open | #757, #758 |
| Steps that change state without advancing the story (browsing, settings) pay full persistence | Design concern only: drafts and stateful sessions | #756 |
| A stale choice id from an earlier visit to a generic page applies to the page's current subject | Recorded with the arrival contract; needs a per-update token or visit binding | #754 (comments) |

*Contract agreed, implementation pending:*

| Capability | Status | BoP use | Tracking |
| --- | --- | --- | --- |
| Custody exposure as donor scope | Named in #719's relationship vocabulary. Owner discovery still reads only namespace Nodes and `roles` / `settings` / `role_edges`; wallet members (`asset_sources`) are not scanned | Doctrine tokens in a principal's wallet owning crises | #236 / #255; BoP is a candidate witness |
| Trigger on a donated scene | #719 puts automatic actions on the ordinary Action path, and local offers carry full Action templates. `SceneOffer` still lowers to a call with only `once` and `return` | Computer-initiated crisis surfacing from a donor | #236 |
| Call completion and run ending inside an open call | Split from #560 | Nuclear war ends the run inside an incident called from the hub | #732 |

*Still open, not yet in any contract text:*

| Capability | Note | Tracking |
| --- | --- | --- |
| Several bindings from one declaration at one receiver | The projector keys Actions by offer id, so one offer yields one Action per receiver. Generated local offers (one per cause) cover BoP's hub menu; a donated bank crisis per cause needs either that pattern or explicit multiplicity | Asked on #719; unanswered |
| Parameters reaching the destination (invocation context) | A donated scene still can't see its caller's roles or which cause it serves | Scoped-donation follow-up; asked on #719 |
| Chains of automatic steps within one turn | Readerless and computer-versus-computer crises; must end through guards | Asked on #719; to characterize in Pass 0 |
| Claim pass and capacity | Read-only preview with a consumer claim order | #703, not started |
| Exposure of world-scoped and runtime-created owners | A rule-set bank has no natural owner in scope. A world `on_gather_ns` contributing Nodes would be found by today's scan, but that is not sanctioned | #255 |

*Consumer policy, not engine:* per-cause incident identity (confirmed by #719, "event-occurrence identity remains a separate consumer concern"), attention held across incidents, and policy history read back through `Ledger.get_slice()`.

**Status:** Part 1 shipped as [`worlds/balance_of_power`](https://github.com/derekmerck/storytangl/tree/main/worlds/balance_of_power); its README records the content/code split and the three stand-ins. Part 2 adds arms to insurgents, insurgency as a world process, and questioning the computer's moves: incident records now name challenger, respondent, contested nation, policy and proposed change, and one crisis scene serves either direction. A playable counter-side scenario is deliberately out of scope: it needs prose written from the other side of the desk, not a name swap. Part 3a makes the crisis readable: treaties and sphere of influence feed Crawford's outrage, the computer weighs its stake against the player's, Moscow speaks in the reply grammar from the BoP2 source, each rung shows prestige at risk and interest, and escalation risks accidental war and moves integrity, tension and nastiness, all on seeded dice. Part 3b adds Crawford's computer strategy (need × obligation, budgets, restraint, kept treaties), his four biased advisors with their portraits and 32 lines, and levels of play chosen at the oath. Part 3c curates the map without presenting it: a static plate drawn from Crawford's chain codes, with one id per country; each view emitted as rows of region id and semantic label for a client to style; and close-up choices tagged `ui:plate:world:<region>`. Binding a non-sandbox plate to its regions is otherwise not an engine contract yet: the `ui:plate:` tag convention stands in, and a Story-level map plate declaration is the promotion target. Part 4 lets governments fall, after Crawford's `DevelopC` and `DoFinliz`: a coup when destabilization outweighs a government's grip, a revolution when rebels far outgrow it, and Finlandization when a superpower's pressure outweighs the country's will to resist. Destabilization and pressure are lapsing policy types, so they needed no new codec code. Part 4 keeps the government as state of the `BoPCountry` actor (its lean, its grip as stability, and a history of changes) rather than as **PoliticalPower** occupants of governing and opposition slots: nothing yet gives a regime its own policy disposition, so a slot would hold an empty concept. Rebinding those slots is the promotion target once regimes carry their own history and disposition, the BoP+ direction. Nothing in Part 4 needed an engine contract. The navigation slice splits the hub, as Crawford did, into a hub per country and a hub per policy type, both leading to one page for one policy toward one country. Picking a level proposes this year's policy; only ending the year changes the world. The pages are three generic `Profiled` blocks, each bound to its subject on entry: from the entering choice's payload, or else from the namespace of the page it was entered from. The binding is written to the page's locals at UPDATE. That stands in for a visit-scoped arrival record on the phase context ([#754](https://github.com/derekmerck/storytangl/issues/754)), the promotion target. The codec can also stamp out the expanded form, a page per country, per policy and per pair. Neither form is better in general: the expanded graph names every setting, which suits graphing and analysis, while the three generic pages are the runtime form. Part 4b adds Crawford's military intervention, for a government or for its rebels, bringing seven of his eight policy types. Part 4c adds the eighth, military aid to governments, in his dollar levels and capped by the government's lean (`MilMax`), cut back when it cools (`MinorRej`), and traded with arms to insurgents in a revolution. It also gives each policy type the preposition its prose needs. Troops in his strengths are capped by treaty (`IntvGMax`), by border (`InsgIMax`) and by a per-superpower ceiling (`MaxPolcy`). Opposing troops in one country mean the superpowers are fighting. Troops a weakened treaty no longer carries come home (`MinorRej`), and a revolution swaps the troops' sides, raising the winner's treaty to carry them. The generic pages took the two new policy types with no navigation change. Minor-country wars and projected military power in Finlandization remain deferred.

**Done when:** a Service/CLI witness runs t0–t7 of the semantic trace above with the human as USA; a second challenge to a different policy opens a second incident record while the first stays closed; re-entering the hub without advancing changes nothing; JSON restore mid-crisis continues the same incident.

Aspirational catalog shape once those contracts land (illustrative, not landed syntax):

~~~yaml
nations:
  cuba:
    donates:
      cuban_missile_crisis:             # Cuba fills contested
        when: soviet_missiles_in(cuba)
policies:
  monroe_doctrine:
    donates:
      hemisphere_challenge:             # the doctrine's holder fills challenger
        when: opponent_engaged(contested) and contested.in_western_hemisphere
crises:                                 # the rule-set bank: fills no role itself
  insurgent_arms_challenge:
    when: hurt(challenger, contested) > challenge_threshold
    roles:
      respondent: policy.sponsor
      contested: policy.target          # the Nation, not its government
      challenger: {requires: is_superpower, not: respondent}
      ally: {treaty_with: challenger, hard_requirement: false}
ladder:                                 # rule-set owned, shared by all crises
  rungs: [diplomatic_protest, ..., nuclear_war]
  responses: [escalate, back_down]
~~~

## Gap audit against the book

*Re-read 2026-11-29 against Parts 1 and 2 of [`worlds/balance_of_power`](https://github.com/derekmerck/storytangl/tree/main/worlds/balance_of_power). Chapter numbers refer to the 1986 book {cite}`crawford_balance_1986`; its equations are printed as images that the text extraction drops, so the forms below are reconstructed from Crawford's prose.*

**Cost key.** **S** = a few small rules functions plus data, through seams that already exist. **M** = new per-country state and a world process of its own. **E** = waits on an engine contract.

### Reading the opponent (next: Part 3)

Crawford's crisis is a reading game: the player judges resolve from advisors, reply wording and stakes, after "doing your homework" on the world. Parts 1–2 give the player none of these signals. This cluster is the widest-reaching, because the same pattern (concepts nominating a view, a handler deciding how to show it) serves Salon Season, Prom Week and any later constellation.

| Mechanism (chapter) | Crawford | Ours | Cost |
| --- | --- | --- | --- |
| Outrage with anticipation (5) | Outrage multiplies Hurt by diplomatic affinity, sphere of influence, adventurousness, prestige value and treaty obligation. The computer computes it for both sides and sums them into Outrage Excess: it stands firm when it cares more than you do | Resolve is Hurt × adventurousness; no estimate of the player's stake | S, once sphere and obligation exist |
| Bluff, noise, bias (5) | A bluff term that shrinks with CrisisLevel; a random term averaging about 16; a fixed −36 so the player can sometimes bluff the computer | Bluff and dread, deterministic | S (seeded noise) |
| Reply wording (appendix; BoP2 `NewResrc.r` STR 712–735) | The tone of each reply leaks resolve. Replies are assembled from phrase slots: a slot marked `1` is graded on a five-step intensity scale ("does not wish … sees no reason … has no intention … refuses … categorically refuses"), and a slot marked `2` picks a synonym at random ("The USSR", "The Soviet government", "The Politburo") | One fixed text per rung | S: the same slot grammar as data, graded by the decision margin, with seeded synonym choice |
| Advisors (5, 7, appendix) | Advisors rate each side's interest in words ("low", "insignificant", "moderate"); at Expert level they are "next to useless" | None | S: advisor actors with `noise` and `bias`, nominating an assessment |
| Prestige at risk (appendix) | Shown, and "deliberately but slightly randomized" | Not shown | S |
| Accidental nuclear war (5, 7) | A chance at DefCon 3 and below, larger when superpower tension is high; standing firm raises tension | War only at rung 1 | S (seeded; one tension value) |
| Close-up and map displays (7, appendix) | Close-up per country (prestige value and your score there, sphere, treaties, relations, government wing, insurgency state) plus map views of insurgency, sphere, relations, coup and Finlandization likelihood | Hub summary of leaning, stability, insurgency and policy levels | S (readouts and content) |
| Levels of play (8) | Four levels; the book says only that Expert makes the advisors unreliable | None | S, as a choice of advisor cast |

### Consequences and reputation (Part 3, alongside)

| Mechanism | Crawford | Ours | Cost |
| --- | --- | --- | --- |
| Backing down (5) | The loser pays prestige in proportion to its Outrage, loses sphere of influence over the contested country and loses pugnacity | Loser pays alignment in proportion to the rung; computer adventurousness moves | S |
| Nastiness (4, 5) | A world mood raised by interventions and standing firm, lowered only by time; it raises the computer's boldness | None | S |
| Integrity (4) | 0–128. Rises when you stand firm for a client and recovers +5 a year; falls in proportion to the treaty obligation when a treaty partner's government falls | None | S, once treaties exist |
| Prestige (1, 5) | Mostly a projection over relations, but crises also move it directly ("eat the 20-point loss") | Pure projection | Design question: keep pure projection and let crisis outcomes move relations, or add a direct crisis term |

### Governments and world processes (Part 4: governments)

| Mechanism | Crawford | Ours | Cost |
| --- | --- | --- | --- |
| Insurgency (2) | Government power and insurgency power, each from soldiers and weapons in balance. Each side inflicts a quarter of its strength on the other each year. The power ratio sets the state: peace > 512 > terrorism > 32 > guerrilla war > 2 > civil war > 1 > rebel victory. Recruitment depends on population, a fixed Maturity value per country and the insurgency's success; weapons shipped to rebels count double | One insurgency scalar against stability | M |
| Victory (2) | Government Wing flips sign and shifts toward an intervening benefactor; popularity resets with extremism; relations reset from political compatibility plus past aid × 8 | None | S once insurgency is M. This is where the government rebinds while the Nation persists |
| Coups (3) | Consumer, investment and military pressures allocate GNP; popularity = last year + consumer improvement + a small extremism bonus − 3 (expected growth). A coup fires when popularity falls below the destabilization level. Wing flips, popularity refreshes, the army weakens, and relations move with the ideological shift | None (stability stands in for popularity) | M. Crawford withheld his budget convergence algorithm, so use a simplified allocation |
| Finlandization (4) | Military excess over the insurgency; power each superpower can project (contiguity, bases in a neighbour, or 5,000 marines); expected support from the other superpower = obligation × integrity; probability from defensive strength, adventurousness, pugnacity, nastiness and diplomatic pressure | None | M. Needs adjacency data and troop counts |

### The policy verbs

Crawford has eight policy types. Parts 1–2 have two: economic aid and arms to insurgents. The rest are data plus a Hurt rule each, once the process they feed exists:

- **Military aid to the government:** feeds government power. S.
- **Intervention for the government or the rebels:** troops, the largest Hurt. S, with insurgency M.
- **Destabilization:** feeds the coup threshold. S, with coups M.
- **Treaties:** six levels, with obligations no relations 0, diplomatic 16, trade 32, military bases 64, conventional defense 96, nuclear defense 128. S. Unblocks integrity and outrage.
- **Diplomatic pressure:** feeds Finlandization. S, with Finlandization M.

Hurt follows three rules: magnitude, the country's vulnerability, and the verb's intrinsic weight. Helping the rival's friend also counts as hurt. S.

### Cut by Crawford, available to BoP+

Chapter 6 lists what he left out:

- **Trade:** he researched trade between all 3,844 pairs of the game's nations, entered it from a sheet of graph paper, and tore it out in October 1984 when it cost 7,688 bytes of RAM. He also judged it "a second-order tactic".
- **Multipolarity:** a 62 × 62 affinity matrix, also cut for RAM. He restored it in the second edition and found it "made the game more complicated without substantially altering the gameplay".
- **Minor-country wars:** treaties dragging superpowers in, his examples being 1914 and Korea.
- **Arms control, human rights and positive initiatives.**

Memory is no longer the constraint. Trade fits existing structure as a relationship between two countries with a fungible flow. Minor-country wars are a natural many-party crisis for the slotted-episode work.

### Second source: the 1990 Edition and its port

*Compared 2026-11-29: the 1988 Lightspeed Pascal source (`bop2.zip`) against Ben Larson's MIT-licensed Free Pascal [port of v2.08](https://github.com/bentlartson/bop1990). The port keeps Crawford's logic, adds the Windows edition's wording, and restructures the event loops as event handlers.*

**Corrections to the audit above.** The 1990 Edition put back several things the 1985 book describes as cut:

- **Trade** returns as a ninth verb. It is a cheap relations lever that cannot be questioned (`Cri := FALSE`): +8 affinity per level above 3 each year. It is not the GNP-flow model Crawford had abandoned.
- **Multipolarity and minor-country wars** are the fourth level of play, "Multipolar".
- **Playing as the USSR** is a menu item (`ChangeSides`).

**Clearer implementations to adopt**, cost S unless noted:

| Mechanism | 1990 implementation | For this world |
| --- | --- | --- |
| Computer strategy (`CompuAI`) | For each country and verb: a **need** from the country's state (aid for unpopular friends, military aid for governments under insurgent or Finlandization pressure, destabilization of unpopular unfriendly ones), scaled by **obligation** (affinity + treaty − rival's affinity, negative values amplified by nastiness), capped by **budget** (economic aid by GNP, military aid and interventions by weapons and troops), then **stepped down while it would provoke too much** (`WHILE GImpt > random DO NewVal - 1`) | Replaces Part 2's two-rule Soviet move. One need rule per policy type as data, plus the shared restraint loop. S–M |
| Annual relations (`events.pas`) | One linear formula over all of a superpower's policies toward a country: economic aid weighted by need, military aid and intervention for the government scaled by the military pressure it is under, treaties by integrity, trade by level, the hostile verbs as fixed penalties | The per-type `effects` map gains a context multiplier, for example `scaled_by: military_pressure` |
| Minor consent (`MinorRej`) | Each year a minor caps the treaty, troops, economic aid and military aid it will accept from each superpower, from its affinity, that superpower's pugnacity and its integrity. Refusals are news | An availability rule on raising a policy. It is also where **integrity** finally has an effect |
| News importance | A per-verb weight × the size of the change × √(prestige of both countries); the newspaper is ordered by it | Order and cap the briefing |
| Levels of play | Beginner, Intermediate, Expert, Multipolar each gate the available verbs and displays, raise starting nastiness and pugnacity, widen the per-game randomization of the starting world, and at Multipolar count minors' own policies | A difficulty is a catalog entry of data switches. Advisor noise (3b) is one of them |
| Advisors | Biased `GImpt` per advisor, 32 graded lines, four portraits | Part 3b, above |
| Crisis flow | The port turns Crawford's polling loop into `InitCrisis` plus Question / Back down / Next handlers | Confirms the block-and-action model; nothing to change |
| Map | The port converts QuickDraw regions to polygons with point-in-polygon hit testing | Confirms the chain-code-to-SVG approach |

**New gaps**, not in the book:

- **Policies cost something.** Ours are free. Crawford caps economic aid by GNP and military aid and interventions by weapons and troops, so a superpower cannot do everything everywhere. This is the budget the attention idea above generalizes. S–M.
- **Each game starts differently.** Starting values are randomized per game, more widely at higher levels. On seeded dice this is S.
- **Minors act (Multipolar).** Strong minor governments arm friends and their enemies' rebels, weighted by shared enemies. M.
- **Background data.** Literacy, calories, infant mortality, civil and political rights, and counts of riots, assassinations and executions. It is display-only flavor for the close-up and map views: content, no rules.
- **History graphs.** Per-country time series (strength ratio, each side's aid and interventions, up to 23 by level). Needs yearly snapshots in world state; S plus client work.
- **Undo last turn.** The port has it. Replay at settled choice boundaries (#730) may already cover it.

### Levers he dropped: new verbs for BoP+

Chapter 8 records how the verb set narrowed. He calls verbs "all-important in game design". His May 1984 list had fourteen:

- arms to insurgents, shelter to insurgents;
- economic aid, military aid, weapons sales;
- trade embargo;
- intervention, mutual defense treaty, summit meetings, military demonstrations;
- declaring war, blockade;
- diplomatic relations, level of rhetoric.

His July proposal had ten:

- military spending, consumer spending, trade access of another country;
- arms to insurgents, economic aid, military aid;
- intervention, mutual defense treaty;
- declaring war, declaring diplomatic warmth.

The final eight are economic aid, military aid, arms to insurgents, intervention for either side, destabilization, treaties and diplomatic pressure. Dropped with them were the variables credibility, moral leadership, resolve and confidence (only trustworthiness survived, as Integrity), plus insurgent popular support and government oppressiveness.

For BoP+ these are new levers rather than deeper versions of the surviving eight. Each fits an existing seam:

| Dropped lever | Shape here | Cost |
| --- | --- | --- |
| Summit meeting | A two-principal episode that lowers tension and nastiness: a slotted episode with no contested minor, and the "positive initiatives" Crawford also left out | S, mostly content |
| Military demonstration | Intimidation outside a crisis, feeding Finlandization pressure and the rival's reading of your resolve | S, with Finlandization M |
| Blockade, and other crisis moves | Crawford's own critique is that his crises have "an assembly-line blandness": escalate or back down, nothing like the Cuban blockade. Nation-owned crises (a Cuban missile crisis with Cuba-specific moves) are donated options on the crisis, the scoped-offer path this brief already plans | S per move, once crises are donated |
| Rhetoric, diplomatic warmth | Public statements that move outrage and credibility without moving resources. BoP+'s "inured to propaganda" theme lives here, together with agenda-driven advisors | S |
| Shelter for insurgents | Sanctuary in a neighbour, feeding insurgent recruitment and projectable power | S, with insurgency and Finlandization M |
| Weapons sales | A fungible transfer between wallets, earning revenue rather than spending aid | S |
| Trade embargo, trade access | A trade flow between two countries feeding GNP growth: a relationship with a fungible quantity on it | M (needs the coup model's GNP) |
| Military and consumer spending | The player's own budget, the same three-way pressure model Crawford gives minors | M |
| Declaring war | Minor-country wars that drag their patrons in through treaties: a many-party crisis | M |
| Credibility, resolve, oppressiveness, popular support | Further reputation and government variables on the same concepts | S each |

**Finding.** About two thirds of the gaps are S: data plus a few rules functions through the facade, the codec and the existing UPDATE handlers. The M items are the three government processes, each a self-contained world process over new per-country state. No gap needs a new engine contract beyond those already listed above. The one cross-cutting need is **reproducible randomness** (Crawford's noise terms and accidental war): seed it from the incident, rung and actor so that replay and JSON restore stay deterministic.

**Revised order.** Part 3 is reading the opponent: anticipation, graded replies, advisors and difficulty, prestige at risk, accidental war, treaties, integrity and nastiness. Part 4 is governments: insurgency, victory, coups and the remaining verbs. Finlandization and readerless play follow.

**Part 3b recovers Crawford's own advisors.** The 1990 Edition source, MIT licensed and with its four 64 × 64 advisor portraits as PNGs in the [bop1990 port](https://github.com/bentlartson/bop1990), already implements advisors with agendas. Each advisor recomputes the importance function (`GImpt`) with a bias that amplifies one factor of the outrage product and discounts another:

| Bias | Amplifies | Discounts |
| --- | --- | --- |
| 1 | diplomatic affinity | treaty obligation |
| 2 | treaty obligation | sphere of influence |
| 3 | sphere of influence | nerve |
| 4 | nerve | diplomatic affinity |

Each advisor then speaks one of 32 graded lines (`STR#` 550), from "They will ream us on this one!" to "Nuke 'em!". So 3b is mostly data: four advisor actors bound to Situation Room roles, each with a portrait and a `bias`, nominating a line through the existing dialog machinery. The interest-word noise from 3a (`interest_noise`, Crawford's per-level spread) is the difficulty. BoP+ can give the same mechanism contemporary personas and track records. 3b also replaces Part 2's two-rule Soviet move with Crawford's computer strategy (`CompuAI`, described under *Second source* below). For each country and policy type the computer proposes a need from the country's state, scaled by its obligation and capped by a budget, then steps the proposal down while it would provoke the player too much. The advisors and the opponent reason over the same importance calculation, one honestly and the others through their biases, so they belong in one slice.

**Part 3 also adds the world map**, because the "homework" displays (insurgency, sphere of influence, relations, coup and Finlandization likelihood) are map views in Crawford. Chapter 8 describes how he made the map by hand. He traced it onto graph paper, rescaled it by hand, and read each border into a tape recorder as an origin and a string of grid steps ("Nigeria. Origin at X = 138, Y = 227…"). He then typed those in as compact chain codes such as `NE2N3E`, which routines turned into country outlines. A chain code is essentially an SVG path of relative moves, so:

- **The chain codes survive.** Crawford's [*Balance of Power: The 1990 Edition* source](https://www.erasmatazz.com/library/source-code/bop2.zip) (1988, Pascal) builds every country in `Init.p` from a `TouchDown(x, y)` origin and `Compass('…')` strings. A digit *d* adds *d* − 1 steps of the following letter, and each letter adds one, so `3E` is three steps east. A 60-line converter reproduces all 80 countries (102 outlines, including his enlarged insets of Central America and of Israel and Jordan) as SVG; only Jordan's ring misses closing by a step. Store the result as content: one `{origin, steps}` entry per country in a `map.yaml`. Data extracted from Crawford's source (these outlines, the reply phrase slots, starting country values) is committed as world content with attribution: each extracted file names its origin in a header comment, and the world README credits the source and links the download. The codec lowers it to SVG paths, with shading by any per-country value for the map views. This is a few lines of codec, no binary asset, and a witness that his own data format was never the problem, only the 1984 RAM.
- **Otherwise**, use the map bitmap printed in the book for looks, as a shipped image named in the world README, and keep the map views as text.

BoP+ needs a contemporary map anyway, with today's borders and countries, and should take it from a modern vector source simplified to SVG. It should not be hand-digitized again.

## Follow-on consumer: Prom Week social situations

The second-domain experiment is tracked separately in [#665](https://github.com/derekmerck/storytangl/issues/665) (deferred, not part of #654's first playable proof); it is also a concrete candidate for the still-parked [Project Deikto #643](https://github.com/derekmerck/storytangl/issues/643).

**Hypothesis:** `GeopoliticalIncident` and a Prom Week-inspired `SocialSituation` are domain interpretations of the *same slotted-episode mechanism*, just as vehicles and outfits are domain consumers of assembly, or Credentials and Hall Pass are consumers of a re-entrant game. Both bind existing concepts to constrained, contextual roles; maintain situational identity and optional lifecycle; project ordinary affordances; execute ordinary state/effect operations; and leave inspectable journaled consequences. A political crisis may remain active for multiple decisions; a social exchange might be created and settled in one. That is a lifecycle difference, not necessarily a different composition primitive.

Two deliberately different discovery directions should converge on the same bound configuration:

- **Situation-first (BoP):** a contested intervention exists; bind challenger, respondent, affected state, and policy to a crisis.
- **Actor-first (Prom Week):** a student considers an action; search for an eligible exchange, partner(s), and a third-party subject where relevant.

Keep *possibility*, *desire*, and *response* separate. Domain rules supply diplomatic Outrage/Hurt and strategic bluffing versus social volition, influence, acceptance, and history-dependent reactions. Neither generic episode nor the VM owns these decision functions. A social exchange involving three actors (spreading a rumour about someone to someone else) is a useful binding/third-party consequence witness. Do not require a second social runtime or class per social game.

**The player stands differently.** In BoP the player *is* one principal and the opponent chooses from the same action surface. Prom Week's player is a puppeteer: they pick an initiator, an exchange, and a responder from options ranked by the initiator's volition, and the responder's acceptance is computed, not chosen. Both stances should project through the same affordances; what differs is whose volition ranks the menu and who is allowed to pick from it.

**Specific reuse claims to test.** These are falsifiable and make the comparison sharper than "count shared code":

- *Role binding* is the wallet-backed slot described under *Related structure* above, not a new binding mechanism.
- *Volition* is CiF's sum of weighted influence rules (game-specific rules plus the cross-game *microtheories*) over every initiator × exchange × responder triple. Test whether that is COMPONENT_DESIGN's additive changer fold over trait, status, and microtheory contributions. Ranking every triple happens during planning and must stay pure and repeatable.
- *Outcome selection* (the most specific satisfied effect fires) should be the existing open-link specificity arbitration, not a social-specific tiebreak.
- *Trigger rules* are the counterpart of BoP's world-process step. CiF runs them after every exchange (the original `TriggerGame.xml` / `StoryTriggerGame.xml` encode them as pseudo-games, for example: being mean to someone's friend more than once makes them angry at you). They produce most third-party and history-dependent consequences, along with *statuses* (temporary states such as "angry at" with a duration). They belong in the ordinary UPDATE/world-tick handlers, not inside each exchange.
- *Social history* is a journal query. CiF's social facts database (SFDB) predicates carry history windows, counts of distinct occurrences, and category labels (negative, flirt, and so on). That is journal → slice → Selector retrieval ([#191](https://github.com/derekmerck/storytangl/issues/191)) with labels as journal tags, not a per-character history list. Prom Week is a strong forcing consumer for that retrieval surface.
- *Social Influence Points* are a player-side attention budget; compare them with the attention-budget refinement above rather than designing a second one.

**Drama as targeted construction:** BoP's adversarial prestige/risk structure supplies tension inherently, while Prom Week's social goals can be mutually compatible and need situational complications to make choices consequential. Start with a coherent, attainable social configuration and deliberately introduce a rival, conflicting loyalty, secret, or costly obligation until a dramatic classifier recognizes a dilemma. Make "dilemma" testable: for example, two available exchanges that each advance the goal but have mutually exclusive effects, or an exchange that advances the goal while damaging a relationship the goal depends on. The story-sifting literature (below) is prior work on exactly this kind of declarative pattern over event history, and it lands on the same journal retrieval surface. This is the same *valid packet → controlled degradation toward a desired classification* strategy used by the Credentials mechanic. The ordinary predicates/effects both classify a configuration and evaluate what happens when an actor acts; it is not random rejection sampling, nor a requirement to fully materialize unobserved psychological state. Previously established facts and journal commitments must still constrain what may be introduced. Provide discoverable evidence of hidden obstacles, not arbitrary inscrutable failures.

**Sequence and falsification:**

1. Finish the narrow BoP incident first. Then build one 3–4-actor social world, with `Ask Out` (two roles) and `Spread Rumours` (three roles) inspired by the original CiF social games, one ported trigger rule, one microtheory, one goal complicated into meaningful competing options, ordinary re-entrant execution, historical consequences, and a seeded semantic trace. Compare *actual* shared slot/role/affordance/episode code versus residual world rules. If it requires another execution pipeline, report the mismatch.
2. After that, mechanically import the **CiF authored rule corpus** into a source-linked, largely lossless representation. Keep the distinctions among *microtheories*, *influence rules*, *social games*, and *dialogue instantiations*; preserve weights, roles, polarity, history windows, effects, and provenance. Audit representability and differential behavior before judging dramatic quality. Reed's published inventory {cite}`reed_changeful_2017` reports 145 microtheories, 3,044 influence rules, and 834 dialogue instantiations (not 834 microtheories). Check the archived working tree against that published inventory before interpreting counts. **Licensing:** the original repository declares no license, which means all rights reserved by default. Keep the translation *tooling* in-repo and fetch the corpus into gitignored `tmp/` on demand, or obtain the authors' permission before committing translated content. Ensemble's license is non-standard; check it before borrowing its example content.
3. Compare normalized CiF rules with Crawford's geopolitical reaction rules for identical computational forms, shared causal motifs (loyalty, conflict, reputation, retaliation, competing obligations), genuinely domain-specific constructs, missing operators, and overgeneralization. Polti's dramatic situations {cite}`polti_thirty-six_1916` are a *classification heuristic* for recurring role configurations, not a mandate to implement 36 situation classes. Compression is only meaningful when it preserves differences that change outcomes. This step is a research program in its own right and may deserve its own issue once steps 1–2 report.

**Source trail** (full reading map and corpus inspection plan in [#665](https://github.com/derekmerck/storytangl/issues/665)):

- McCoy et al. (2011), *Comme il Faut: A System for Authoring Playable Social Models* {cite}`mccoy_comme_2011` — CiF's recombinable social rules, with the journal treatment in McCoy et al. (2014) {cite}`mccoy_social_2014`; McCoy et al. (2013), *Prom Week: Designing Past the Game/Story Dilemma* {cite}`mccoy_prom_2013` — actual gameplay, playtesting, and scope of authorship.
- Aaron A. Reed (2012), *Prom Week Authoring* {cite}`reed_prom_2012`, and (2017) *Changeful Tales*, §6.1 {cite}`reed_changeful_2017` — instantiations, authoring limitations, published corpus inventory; Emily Short (2012), GDC play impressions {cite}`short_games_2012` — player agency and opaque-state critique.
- *Prom Week* {cite}`mccoy_prom_2012`, [original repository](https://github.com/ExpressiveIntelligence/PromWeek): [CiF implementation](https://github.com/ExpressiveIntelligence/PromWeek/tree/master/trunk/CiF/src/CiF), [social-game and microtheory XML](https://github.com/ExpressiveIntelligence/PromWeek/tree/master/trunk/CiFStates/Games), [cast and initial social state](https://github.com/ExpressiveIntelligence/PromWeek/blob/master/trunk/CiFStates/PromWeekCharacters.xml), and [authored stories](https://github.com/ExpressiveIntelligence/PromWeek/tree/master/trunk/CiFStates/Stories). [Ensemble](https://github.com/ensemble-engine/ensemble) {cite}`samuel_ensemble_2015` is a successor for studying the mechanism, **not** a published port of this full authored corpus. The original repository also carries a level-trace analyzer worth using for step 2's behavioral differential.
- Story sifting, for the dramatic classifier: James Ryan (2018), *Curating Simulated Storyworlds* {cite}`ryan_curating_2018`, with *Talk of the Town* {cite}`ryan_characters_2016` and *Bad News* {cite}`samuel_bad_2016` from the same lab; Max Kreminski et al., *Felt: A Simple Story Sifter* {cite}`kreminski_felt_2019` and *Winnow: A Domain-Specific Language for Incremental Story Sifting* {cite}`kreminski_winnow_2021`; Kreminski et al. (2020), *Why Are We Like This?: The AI Architecture of a Co-Creative Storytelling Game* {cite}`kreminski_why_2020`.
- Richard Evans and Emily Short (2014), *Versu: A Simulationist Storytelling System* {cite}`evans_versusimulationist_2014`: social practices as the contrasting actor-first architecture.

## Scope boundaries and open choices

- **No first-round multiplayer** or simultaneous-action arbitration. Lost Worlds is the independent first-class multi-lane test; this world can adopt those navigator facilities later.
- **No up-front slotted-episode framework.** Start from GeopoliticalIncident and extract shared facets by polymorphism and composition when justified.
- **No full-fledged political hierarchy.** Nations and a government/opposition split are sufficient; recursive leaders, parties, dynasties, and contested sovereignty can be introduced without changing the premise.
- **No requirement for physical-model or historical precision.** Crawford's process logic and recognizable outcomes matter; calibrated numbers can be revisited.
- **No requirement for rich client/media.** Same semantic output should project through text first; a map is a view of already-semantic geography.
- **Avoid confusing national stock with government ownership, or provisioning with availability, or planning with world-time mutation.**

Unresolved design decisions worth resolving in code, not with a speculative framework: whether political powers should be actor concepts or tokens; which resource quantities belong in wallets versus state; the minimal durable cause/identity key for incidents; where urgency is computed; and which existing hooks implement multi-source affordance contributions most cleanly.

## Pointers and ownership

- [World Designs catalog](index.rst) and [mechanics family design](../design/story/MECHANICS_FAMILIES.md): demo posture and proof standards.
- [Open-link / affordance model](../design/planning/AFFORDANCE_MODEL.md), [hub fanout](../design/story/HUB_FANOUT.md), [interaction vocabulary](../design/story/INTERACTION_VOCABULARY.md): composition rails; some convergence remains proposed.
- [#255](https://github.com/derekmerck/storytangl/issues/255) / [#332](https://github.com/derekmerck/storytangl/issues/332): scoped sponsorship and mechanics reuse, not permissions to build a parallel subsystem.
- [#643](https://github.com/derekmerck/storytangl/issues/643): related, separately parked social-drama research. This geopolitical proof does not automatically unpark it.
- Chris Crawford, *Balance of Power* {cite}`crawford_balance_1985` and its companion book {cite}`crawford_balance_1986`, especially chapters on insurgency, coups, Finlandization, and crises. Primary model reference; this pastiche explicitly permits interpretation and simplification.

This brief captures design intent and a first bounded proof. The linked implementation issue is the authority for live task progress, and the eventual world's README should state what actually ships.
