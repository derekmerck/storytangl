# Concept Seeds

Prospective designs, not executable worlds or newly scheduled work. They share a
page until one needs a developed brief. Existing issues retain implementation
scope; an open issue does not establish that its consumer or architecture exists.

(wd-constraint-collapse)=
## Constraint-Collapse Mystery

**Stage:** concept seed. **Implementation:** none selected.
**Lineage:** [#210](https://github.com/derekmerck/storytangl/issues/210) and
[#396](https://github.com/derekmerck/storytangl/issues/396).

**Premise and invariant.** A murder has no predetermined solution. Investigation
eliminates possible histories; the player forecloses unacceptable accounts or
exposes inconsistent declared truths. They determine which accounts can still be
true, rather than discover one answer fixed all along.

**Presentation lineage and mechanic.** Inspired by *Umineko*'s red/blue truth
distinction, this original mystery makes the colors derive from the remaining
admissible histories. A proposition is **blue** while true in some but not all
remaining histories, **red** when every remaining history entails it, and
**excluded** when none does. An empty solution set is a **paradox**, not a state
where vacuous entailment makes every proposition red. The visible transformation
is how the reader experiences possibility contracting; it is not just decoration.
The statuses also need a readable expression for clients that do not show color.

Earlier journal passages may retain their emission-time colors/statuses while a
retrospective reading projects the current status of the same claims. That later
reading is another projection, not a rewrite of historical journal fragments.
This borrows a presentation distinction, not *Umineko*'s plot or its exact rules.

**StoryTangl connection.** Ordinary state, choices, history, and JOURNAL could carry
an explicitly finite authored possibility set. Constraint commitments and necessary
versus possible propositions would pressure a later solver-backed realization.
The optional archived Clingo evidence does **not** establish this game: #396 owns
generated observational analysis, not runtime choice authority. A solver-owned
deduction game needs its own bounded contract under #210.

**Unresolved question.** What makes investigation legitimately establish a
constraint rather than permit arbitrary player declarations? How does contradiction
remain legible without silently rewriting established events?
Which authored claims receive checkable status, and how do retrospective readings
keep their references while changing the presentation?

**First playable proof / unlock.** A tiny original mystery with multiple consistent
solutions, a meaningful exclusion path, and an intentionally modeled paradox. Start
with an inspectable finite set and normal runtime choices. This tests evidence,
commitment, and admissible fabula without making a new solver VM a prerequisite.

(wd-apartment-commune)=
## The Apartment Commune: tenant quests and foreclosed possibilities

**Stage:** open-ended cozy community-world concept with an archived, narrower
Clingo planning proof. No playable StoryTangl apartment world is claimed.
**Research lineage:** [formal solver POC](../notes/research/formal_solver_poc/index.md),
[formal narrative analysis #396](https://github.com/derekmerck/storytangl/issues/396),
and [theory-validation artifacts #210](https://github.com/derekmerck/storytangl/issues/210).

**Creative provenance: the original world idea.** A small,
[Kairosoft](https://kairosoft.net/steam/)-style residential building or commune:
the player makes rooms habitable, invites residents, learns their eccentricities,
and helps whichever people they choose. Residents have intersecting questlines,
relationships, resources, histories, arrivals, and departures. The desired
literary register owes something to [Fredrik Backman's *My Grandmother Asked Me
to Tell You She's Sorry*](https://www.simonandschuster.net/books/My-Grandmother-Asked-Me-to-Tell-You-Shes-Sorry/Fredrik-Backman/9781501115073):
a neighborhood of apparently odd or difficult people whose private lives and
connections become intelligible through accumulated encounters. These are
experience/genre precedents, not proposed adaptations of either source.

**Premise and experiential invariant.** There is **no single mandatory win
condition or final tenant arrangement**. Progress means discovering a person,
understanding their needs, helping or refusing them, and seeing how that choice
affects the other residents. You can pursue one relationship and ignore another,
improve the building, or simply live with an imperfect community. Each resident's
questline has its own attainable or foreclosable milestones; many stories overlap,
so housing, befriending, evicting, or neglecting one person changes what is
possible for others. The consequential question is not "have you beaten the
commune?" but **"who can you still help, and what did your earlier decisions
make impossible?"** The fictional payoff should remain humane and cozy even
where the underlying constraint system is unforgiving.

**Why Clingo entered the idea.** The solver was intended to analyze
*finishability of individual questlines from the current world state*,
not to choose a canonical ending, dictate a fixed schedule, or drive an
obligatory campaign victory. For each resident milestone or local goal, ask
whether **any admissible continuation** reaches it given current relationships,
available objects, space, time, committed choices, and triggered events.
Compare before and after a contemplated or completed action to locate
**nexuses**: choices where one or more previously reachable questlines become
unreachable, or where obtaining one outcome precludes another. Ideally the
analysis supplies a witness path or a concrete conflicting resource/dependency
explanation, with honest scope/horizon limits. This may inform authors,
playtesting, or carefully disclosed in-game hints; it is not automatically
a live engine authority that suppresses choices or reveals hidden story facts.

**Second research direction: iterative narrative/symbolic fitting.** The
same constraint analysis could support *construction* as well as testing.
An author starts with a scene, plot outline, or a handful of canonical
narrative anchors, makes a provisional symbolic account of its people,
resources, chronology, knowledge, causal requirements, and negotiable
assumptions, and asks how it could be **grafted into the existing world**.
A bounded solver can search for admissible connecting sequences or explain
why an intended sequence cannot occur. The author then revises both the
story representation **and the prose/plot material**, rechecks the new
model, and repeats until the supported constraints and authored experience
fit closely enough to play and read coherently.

This is a **MAP-like interpretation and refinement loop**, not a claim that
the archived ASP driver estimates probabilities or generates dialogue.
Hard constraints determine admissibility; narrative plausibility, minimal
contrivance, character fidelity, and preservation of authored anchors are
soft preferences that initially require human judgment. There may be several
equally plausible realizations and no unique or guaranteed convergence.
Do not silently rewrite an established event just to make a solver pass.
The intended long-term result is **content and causality bound to the same
world**, with stable links from authored passages to represented facts,
witness paths, and explicitly unrepresented material. A provisional symbolic
sketch may help authoring, but any eventual generated analysis contract must
come from the canonical StoryTangl world rather than become a competing,
hand-maintained runtime model.

For example, an author may have already written Gwen's reconciliation
with her partner after a disruptive eviction. The symbolic model can test
whether the partner is discoverable, the room can become available, and the
reunion remains reachable alongside other tenants' commitments. If not,
the author may repair a missing introduction or revise the scene's timing
and motivation, then render and reread the updated sequence. This is the
human-assisted **narrative reconstruction / constrained interpolation**
research candidate in [#210](https://github.com/derekmerck/storytangl/issues/210),
with [#396](https://github.com/derekmerck/storytangl/issues/396) supplying
only the observational, source-mapped feasibility-analysis side when its
contract is established. It is not a current end-to-end authoring feature.
The inverse, corpus-first approach is preserved separately as
{ref}`Causal Spine and Narrative Grafting <wd-causal-spine>`.

**The archived "Apartment Summit" slice.** The proof's deliberately artificial
global goal is to house **mother, Gwen, and Gwen's partner simultaneously** in
two rooms. Meeting Alice exposes the park, which introduces Tom and an ice-cream
shop; the shop has **one ice cream**, needed to befriend Tom and reach Gwen.
Preparing rooms and housing Gwen reveals the mother. Inviting the mother
triggers Gwen's eviction, which makes Gwen's partner discoverable, after which
the player can reunite the household. Eating the ice cream personally is a
**soft lock for this one modeled goal**, not a declaration that an open-ended
commune must become unwinnable. These intertwined introductions, resources,
and displacement effects are a small formal witness of questline interaction,
not the full game design or a real calendar-based tenant schedule.

**Archived artifacts and measured result.** The original research record
retains the hand-authored
[apartment scenario (`world.lp`)](../notes/research/formal_solver_poc/world.lp),
[generic ASP transitions (`engine.lp`)](../notes/research/formal_solver_poc/engine.lp),
and [query driver (`driver.py`)](../notes/research/formal_solver_poc/driver.py).
The archived Clingo run reports minimum goal horizon **15**, with **13 player
moves and three forced transitions** (some sharing a step); requiring
`eat_icecream` makes the goal unreachable at every checked horizon through
**20**. It also identifies mother and partner as cascade-bound discoveries,
and flags two introduced `known` facts not consumed by the modeled rules.
Those are **bounded results for the hand-written toy**, not a proof of
unbounded deadlock, live questline analysis, or equivalence to StoryTangl.
A different proof, [One Red Paperclip](https://github.com/derekmerck/storytangl/tree/main/worlds/red_paperclip),
later generated compatible ASP from an actual world and replayed a solver
plan through a normal `Ledger`, establishing a partial differential-validation
precedent.

**StoryTangl connection.** This is one author-facing use of
[Specialized Projections](../design/story/SEMANTIC_PROJECTIONS.md).
Residents can carry state, relationships, holdings,
and contributions; locations and the building supply available rooms and
situations; scoped actions and scheduled events produce ordinary journaled
consequences. Optional, **observational** formal analysis (#396) could
generate a solver-independent description of the supported transition subset,
then answer many **local** reachability questions against a snapshot and
identify foreclosure points. The actual StoryTangl transition remains the
semantic oracle. Querying a solver from the UI for every step, or making it
authoritative over the world's choices, would be a separate design decision.
This is also distinct from the
{ref}`Constraint-Collapse Mystery <wd-constraint-collapse>`, where narrowing
possible histories *is* the player's explicit game mechanic.

**Unresolved questions.** How are tenant milestones and acceptable alternate
ways of helping expressed without scripting every cross-character combination?
Which questlines are mutually exclusive by design, and which are accidentally
soft-locked by a scarce resource or automatic eviction? Can a solver report
the specific action or minimal dependency cut that foreclosed a questline,
rather than merely `UNSAT` within a horizon? How do optional side stories,
repeatable work, scheduling, and newly introduced residents constrain any
claim of completeness? Should players receive such diagnostics at all, or
should they remain an authoring and testing tool?

**First playable proof / unlock.** Build a tiny **open-ended** apartment world
with two or three residents, overlapping local goals, one scarce resource,
one relationship- or occupancy-triggered cascade, and a meaningful consequence
for someone not chosen. No compulsory summit or final verdict. Demonstrate
that an authored questline is reachable from one state and foreclosed by a
particular choice in another, while at least one other resident story remains
playable. For the supported, bounded subset, compare ASP witnesses with actual
`Ledger`/Service execution; report incompleteness rather than guessing over
opaque transitions. Preserve "Apartment Summit" as the historical POC, not the
commune's organizing objective.

(wd-causal-spine)=
## Causal Spine and Narrative Grafting

**Stage:** authoring/reconstruction research seed, not a playable world or
implemented corpus-conversion tool.
**Research lineage:** [#210, theory-validation artifacts](https://github.com/derekmerck/storytangl/issues/210)
(the bounded narrative-reconstruction and constrained-interpolation charter),
[#396, optional formal analysis](https://github.com/derekmerck/storytangl/issues/396),
and [#331, exemplar decomposition](https://github.com/derekmerck/storytangl/issues/331).
**Related direction:** {ref}`the Apartment Commune <wd-apartment-commune>`
uses reachability to understand intersecting resident quests; this reverses
the process by beginning with a *given linear story*.

**Premise and experiential invariant.** Begin with an existing original or
public-domain narrative, treated as **one witnessed causal thread**, not as a
whole branching graph. Extract the smallest defensible symbolic account of
its canonical events, ordering, character identities, knowledge, resources,
and explicit dependencies. Preserve the originating passages as provenance
for each modeled anchor. The author can now grow an interactive story around
that spine, knowing which additions leave the original outcomes intact and
which require a genuinely different history. **New stories grow from explicit
constraints on what must still be true, rather than from uncontrolled forks
of a linear script.**

**Graft classifications.** For each candidate insertion point and proposed
sequence, a scoped formal check asks whether an admissible continuation can
rejoin the canonical next anchor:

- **Outcome-preserving / locally inert:** the graft may change dialogue,
  relationships, or local state, but preserves a *declared projection* of
  canonical facts and still reaches the protected subsequent anchors. This
  is not necessarily emotionally or mechanically inert.
- **Consequential:** the graft modifies a fact relied on later by the spine,
  so the author must add or revise downstream consequences, alternative
  anchors, or endings. The solver can identify the first violated dependency
  or exhibit the resulting path, not write its literary aftermath.
- **Incompatible under current constraints:** no supported witness survives
  without changing a protected anchor, repairing an assumption, or expanding
  the admitted model. A horizon-bounded absence is only bounded evidence,
  not a universal impossibility claim.

An insertion that rejoins successfully on *one* path does not prove all
possible reader choices rejoin. Authors should explicitly test both
existential reachability and the stronger guarantee that relevant admitted
branches preserve their protected outcomes, with completeness claims limited
to the modeled scope.

**Bidirectional authoring loop.** Work may start from the prose (extract
anchors, model a possible insertion, solve, then revise the text), or from
a desired symbolic branch (find a consistent graft and author its realized
scenes). Iterate between narrative material and symbolic structure until
the proposed content has a playable, source-mapped causal witness. As in
the {ref}`Apartment Commune's MAP-like fitting proposal <wd-apartment-commune>`,
hard constraints establish admissibility; plausibility, voice, and dramatic
fitness remain human-judged preferences. Neither a unique inferred fabula
nor algorithmic convergence is presumed.

**StoryTangl connection.** A short annotated source supplies canonical anchors
and deliberate omissions. Candidate additions must ultimately lower to
ordinary StoryTangl graph, action, state, and JOURNAL paths. The
[Specialized Projections](../design/story/SEMANTIC_PROJECTIONS.md)
principle applies: a task-specific Clingo/ASP export is a legitimate
complementary representation, just as a bounded Twee codec or a future
speech-synthesis projection serves a different task. #396 proposes a
generated solver-independent analysis contract for its observational
consumer; neither a target-specific exporter nor an intermediate annotation
may become a second hand-maintained authority over the running world.
Replaying accepted and rejected traces through ordinary `Ledger`/Service
behavior supplies the differential check. Stable passage-to-anchor and
anchor-to-world provenance make diagnostics explain *which* source
commitment would be broken. Unmodeled prose remains explicitly opaque
instead of silently treated as unconstrained.

**Unresolved questions.** What counts as the protected observable projection:
events alone, their causes, knowledge at each point, or the intended final
state? How can a side story remain consequential to its own participants while
rejoining the spine? Where must branches reconcile, and where should authors
accept alternate histories? How much human annotation is necessary before
the cost of modeling exceeds the value of the solver's guidance?

**First playable proof / unlock.** Take one short original or public-domain
story with **4–8 manually annotated causal anchors**. Lower only its supported
subset, preserve source references, then propose two grafts: one with a
bounded witness that rejoins the original spine on protected facts, and one
that violates a specific later dependency and therefore needs a new
consequence thread or explicit rejection. Produce at least one realized
reading sample and one source-mapped diagnostic, checked against normal
StoryTangl traversal. This tests reproducible narrative expansion without
promising automatic corpus understanding, exhaustive path coverage, or a
general grafting engine.

(wd-council-voices)=
## The Council in Your Head: competing inner voices

**Stage:** concept seed; no new implementation selected.
**Existing work:** [#340, Guides / inner voices](https://github.com/derekmerck/storytangl/issues/340).

**Provenance and prior art.** The inspiration is the interacting skills and
internal monologues of [*Disco Elysium*](https://discoelysium.com/). In StoryTangl
this idea predates the proposed world: [`MU_AFFORDANCES.md`](../notes/MU_AFFORDANCES.md)
explicitly describes both a Disco-style voice and the *Stormbringer* worked
example. The drawn sword donates light, a whispered line, and an alternative
action, while suppressing commerce and sheathing until it has been used. That is
a proposed multi-channel composition, **not** proof that every illustrated
facet is shipped. The earlier [RoleGrant work (#141)](https://github.com/derekmerck/storytangl/issues/141),
[scoped concept projection (#255)](https://github.com/derekmerck/storytangl/issues/255),
[named text (#336)](https://github.com/derekmerck/storytangl/issues/336),
and [#340](https://github.com/derekmerck/storytangl/issues/340) are the
continuing implementation lineage. [Narrative Control](../design/story/NARRATIVE_CONTROL.md)
explains why a contribution may be prose, an authored beat, or a donated
affordance instead of always needing graph machinery.

**Premise and experiential invariant.** A protagonist's apparent inner
monologue is a council of partially independent perspectives: duty, curiosity,
grief, pride, fear, or a possessed object. These voices read the same situation
differently, retain recognizable registers, and sometimes offer, reinterpret,
or obstruct possible actions. The world does not centrally enumerate the voices
the protagonist happens to carry. **Who is present in the mind changes both
what the reader hears and what the character can choose.**

**Narrative pressure.** In a returning-home mystery, one voice remembers a
promise not to open a locked room, another notices a recently changed lock, and
a third wants to avoid the memory altogether. A cursed sword might insist that
a lock is something to cut. The voices need not all be correct, benevolent,
or obeyed. Distinguish advice, evidence, temptation, and actual coercion:
an interesting disagreement is not automatically permission to remove player
agency. Two contexts should let the same voices recur with changed relevance,
not merely deliver one-liners in a single exposition scene.

**Related but distinct check semantics (matrix A01).** *Disco Elysium*'s
one-shot red checks, retryable white checks, and delayed thoughts are a
separate progression/finishability experiment from its speaking skills.
If selected, test persistent failure history and a retry enabled only by
a specified world-state change. Competing voices alone do not establish
a reusable check mechanic.

**StoryTangl connection.** Scope and concept ownership nominate contributions;
the current namespace and ordinary phase dispatch determine what is relevant.
Prose contributions belong in attributed JOURNAL, and action offers or
restrictions must use the existing planning/affordance path. The same concept
can have both roles. These integrations, deterministic multi-voice composition,
source attribution, and disclosure-safe suppression remain the concrete
proof of #340; they are not a reason to invent a parallel voice runtime, new
emotion meters, or a universal passive skill-check system.

**Unresolved questions.** When two voices disagree, what is simply competing
speech, and what genuinely constrains a choice? How are overlapping contributions
ordered and attributed without silent overwrite? What does a hidden or unavailable
voice reveal, if anything? Can a voice's history and tone persist across situations
without the host scenes hard-coding its lines?

**First playable proof / unlock.** Two contrasting situations, two or three
recurring internal voices, and one external contributor (such as the sword).
A single beat receives *two attributed interjections*; one voice contributes
an ordinary available action and another applies a justified restriction. The
player's response has a durable callback on returning to a prior context.
Test the normal JOURNAL/Service/text-client path first. Keep all personality,
setting, and conflict policy world-owned until a second consumer justifies more.

(wd-long-way-there)=
## The Long Way There: emergent road-trip narrative

**Stage:** showcase concept seed; implementation not selected.

**Provenance and prior art.** This revisits the recurring road-story discussion
inspired by [*Keep Driving*](https://store.steampowered.com/app/2756920/)
and [*Dustland Delivery*](https://store.steampowered.com/app/2943280/Dustland_Delivery/).
StoryTangl's [Interactive Narrative Capability Matrix](../notes/research/interactive_narrative_capability_matrix.md)
already identifies both in **A10, Attrition-driven emergent narrative + sifting**:
encounters over depleting resources, cooldown-bearing items/skills, companion
modifiers, and a retrospectively sifted history. **A00, Entity-collection
management sim** names Dustland Delivery for its per-entity state and periodic
aggregate rules. Those entries are research hypotheses, not evidence that
sifting or a driving game already ships. Relevant ongoing threads are
[the showcase portfolio (#395)](https://github.com/derekmerck/storytangl/issues/395),
[gameplay compositions (#332)](https://github.com/derekmerck/storytangl/issues/332),
[sandbox/adventure (#236)](https://github.com/derekmerck/storytangl/issues/236),
and [scheduled concept contributions (#556)](https://github.com/derekmerck/storytangl/issues/556).

**Premise and experiential invariant.** A small, characterful journey by car or
delivery van across a graph of towns and roads. The protagonist has a destination,
a vehicle, limited supplies, and reasons to stop; passengers carry their own
destinations, needs, skills, and social histories. Road challenges, diversions,
odd jobs, repairs, and encounters change what is possible at subsequent stops.
**The story is not a chosen sequence of authored plot branches: it is what
happened to these people, with these obligations, on this route.** Give space
to quiet roadside conversation, incidental kindness, comedy, and melancholy,
not only attrition or optimized delivery.

**Narrative pressure and progression.** Traversing an edge costs time, fuel,
condition, or opportunity; an encounter can be a short turn-limited mini-game,
not a continuous vehicle physics simulator. A hitchhiker may help repair the
engine but consume food or demand a detour before Friday. Missing that
appointment changes later dialogue or closes a favor. Vehicle equipment,
skills, relationships, cargo, and reputations modify both encounter options
and the interpretation of arrivals. The same town should feel different on
a desperate return than it did on an optimistic outbound leg.

**StoryTangl connection.** The location/travel graph, sandbox time/resources,
re-enterable game challenges, inventory/progression, and concept-contributed
opportunities have existing independent precedents; their sustained journey
composition remains unproved. Passengers should carry portable contributions
instead of each road scene knowing every possible passenger. A world-owned
retrospective can initially select consequential receipts from the journal
rather than demanding a generic narrative-sifting framework. Distinguish
*mechanical momentum* (deadlines, depletion, commitments) from *perceptual
momentum* (moving scenery, audio, changing weather, pacing). Pygame is a
natural first visual consumer; [media/client breadth (#410)](https://github.com/derekmerck/storytangl/issues/410),
[staged identity (#409)](https://github.com/derekmerck/storytangl/issues/409),
and [audio parity (#571)](https://github.com/derekmerck/storytangl/issues/571)
provide presentation lineage, **not** a requirement that the engine adopt a
pygame-specific travel clock. Web and text clients should retain the same
causal story floor even if their journey presentation differs.

**Research-strengthening option (matrix A10).** The stricter story-sifting
test derives memorable moments *after the journey* from actual receipts:
resource nadirs, near-misses, and which passengers were present. A
pre-authored `memorable_event` flag at encounter time would falsify that
claim. The first world-owned road journal is a legitimate smaller story
proof, not evidence that automatic sifting already ships.

**Unresolved questions.** What constitutes a committed travel leg versus an
interrupting encounter? How do cooldowns, NPC availability, and obligations
survive travel, return journeys, and reload? Which events earn a place in the
trip's remembered narrative, without simply summarizing every ledger step?
Which elements of continuous movement are client-local presentation rather
than story-time authority?

**First playable proof / unlock.** Six road legs, three depleting resources,
one repeatable encounter family with cooldowns, two hitchhikers with distinct
costs/contributions and personal destinations, and a small progression choice.
Show two substantially different arrivals or returns based on actual journey
history. End with a short authored *road journal* that selects and interprets
several prior events. Prove the same transitions and consequences through
Service/text before adding a modest pygame traveling presentation; no new
vehicle runtime, full trade economy, or automatic story-sifting system is a
prerequisite.

(wd-second-chances)=
## Second Chances: knowledge across reset

**Stage:** unselected research seed, not an executable loop world.
**Provenance:** capability matrix A04; *Long Live the Queen*,
*Outer Wilds*, *Save the Date*, *Overboard!*, and *Elsinore*.

**Premise and invariant.** Each failed attempt teaches something durable,
while the physical world resets. The next run is a different story
because a player or protagonist carries knowledge that cannot be spent
like a consumable. **Knowledge persists; resources and locations reset.**

**StoryTangl connection / first proof.** Four lessons, a recurring
assassination, and three failed runs that each yield a knowledge token.
A later run becomes viable through the carried information. Test the
reset/persistence boundary and per-run reachability; merely using
ad-hoc outer-scope flags is not evidence of a reusable invariant.
[Cruelty Experiment](cruelty-experiment.md) separately studies
non-diegetic disclosure and recovery. No general loop engine is selected.

(wd-unobserved-day)=
## The Unobserved Day: autonomous incidents

**Stage:** unselected research seed, closely related to an existing demo.
**Provenance:** capability matrix A09; *Deadline*, *Overboard!*, *Elsinore*.
**Existing precursor:** [Night Shift](https://github.com/derekmerck/storytangl/tree/main/worlds/ed_queue_demo)
already executes deterministic future events for several patients and stations,
without player decisions for each arrival, service completion, or discharge.
The player explicitly advances the simulation through **Run next event** or
**Run until complete**; this is not background wall-clock execution. Events
mutate ordinary game state and contribute normal JOURNAL fragments.

**The smallest adjacent experiment (Night Shift extension).** Add read-only
observer focus (or demonstrably zero-time navigation), one well-defined
intervention such as delaying a queued service start, and resumed advancement.
Observing another station must neither advance time nor change the causal
event trace; an actual intervention must change later events, including at
stations not currently observed. Do not assume moving the ordinary VM cursor
is observation-only: traversal may itself run handlers or commit state.
A control run, an observation-only run, and an intervention run supply
three compact, comparable witnesses. Reuse the existing event calendar,
state transitions, and journal rather than introducing a second simulator.

**Distinct narrative experiment.** Four residents move through three
locations over twenty ticks. A critical incident and character-to-character
knowledge transfer occur even when the player is elsewhere; a subsequent
character acts on what *they* learned, not only on globally known state.
The player can intervene to change that later causal chain. Sandbox already
offers scheduled actor presence, but Night Shift does **not** demonstrate
per-character knowledge or its propagation. These are story-domain and
epistemic pressures beyond the ED queueing extension.

**Falsifiers and boundary.** For equal initial conditions, an absent player
and a merely observing player must produce the same underlying event trace.
One causal intervention should alter the appropriate downstream trace;
observation alone must not. In the stronger social case, knowledge and later
behavior must still propagate without the reader visiting the incident
location. If events only happen when their scene is entered, this is authored
scene sequencing rather than autonomous fabula. Neither experiment requires
real-time unattended execution or a new general actor scheduler.

## Two Readers, One Graph

**Stage:** developed mechanism/premise seed. **Implementation:**
[#346](https://github.com/derekmerck/storytangl/issues/346).

**Premise and invariant.** A head-to-head combat gamebook gives each opponent the
book describing the other's body receiving consequences. Two perspectives share
one fight, but each reader does not simply receive narration of their own success.
The focalization matters independently of the chosen transport.

**StoryTangl connection.** Existing contest/game, payload, and attributed-fragment
surfaces support a hot-seat experiment. Genuine reader lanes require separate
cursor/history/channel behavior and coordinated concealed input. Two roles or a
second narrator key do not establish multi-cursor support. #346 owns that proposed
integration and its open questions.

**Unresolved question.** What must be simultaneous, concealed, and attributable at
commitment, and what is simply a decision about who reads an emitted perspective?

**First playable proof / unlock.** Two small original fighters, a bounded move
matrix, one persistent restriction, and a hot-seat exchange with both observer-
oriented outcomes. A later two-lane witness must prove shared state and separate
delivery, not relabel the stand-in. This tests participant/channel boundaries and
literary POV. Source-book extraction in #346 remains a separate content/provenance
decision; this seed imports no book corpus.

(wd-automata-chop-shop)=
## Automata Chop-Shop

**Stage:** integration concept seed. **Implementation:**
[#333](https://github.com/derekmerck/storytangl/issues/333).

**Premise and invariant.** In a workshop and neighboring activity hubs, the player
constructs, certifies, trains, and deploys an automaton. It remains the same machine:
what makes it useful also changes what is legal, repairable, or possible.

**StoryTangl connection.** Assembly, credential vetting, progression/challenges,
transactions, and sandbox opportunities have independent rails. Their agreement
on one automaton is the unproven composition. Legacy parts and credential catalogs
are domain evidence, not a runtime architecture to resurrect.

**Unresolved question.** What capability/indication projection can serve vetting and
action eligibility without storing competing descriptions of the robot?

**Sibling.** [Faie Cities](faie-cities.md) is an earlier and darker take on the same shop, and each world is a lab
for the other. They share a pattern more than details: stories that arrive, resources assigned to tasks and kept
up, and a daily or weekly round of inspections, shop, upgrades, contests and policies.
{ref}`The comparison <wd-faie-chop-shop>` says more, and where they part.

**First playable proof / unlock.** One assembly, one legal and one remediable
configuration, one challenge/upgrade, and one sandbox opportunity changed by it.
Reload keeps the same components and machine. This provides a composition precedent
for Patient Zero without requiring a universal robot framework or paperdoll first.
A showcase expansion would add recurring people and pressures to the workshop,
rather than only more mechanics screens.


(wd-routine-maintenance)=
## Routine Maintenance: institutional farce and social physics

**Stage:** concept seed; no implementation selected.
**Provenance:** *Paranoia* {cite}`gelber_paranoia_1984` (incompatible
obligations and concealed loyalties), *Prom Week* / Comme il Faut
{cite}`mccoy_prom_2012,mccoy_comme_2011` (social exchanges and directed
motivations), *Papers, Please* {cite}`pope_papers_2013-1` (institutional rules
as expressive mechanics), Gogol's *Dead Souls*, *The Overcoat* and *The Nose*
{cite}`gogol_dead_1842,gogol_overcoat_1842,gogol_nose_1836`, Kafka
{cite}`kafka_trial_1925,kafka_castle_1926`, Goncharov's *Oblomov*
{cite}`goncharov_oblomov_1859`, and the Peter Principle {cite}`peter_peter_1969`.
An original setting, not an adaptation.
**Related:** [#665, social situations as a second slotted-episode consumer](https://github.com/derekmerck/storytangl/issues/665),
[Geopolitical Constellations](geopolitical-constellations.md),
[Salon Season](salon-season.md), {ref}`The Unobserved Day <wd-unobserved-day>`
and {ref}`Second Bell <wd-second-bell>`. This is a possible additional
consumer, not a replacement for #665's proposed comparison or a change to its scope.

**Premise and experiential invariant.** You are the benevolent Computer
responsible for a small, ostensibly efficient administrative institution.
A lightbulb needs replacing. You have nearly unlimited formal authority
but cannot change the bulb yourself. Your highly selected maintenance team
must do it for you. Their public obligations conflict with private interests,
their instructions conflict with one another, and some of their very
identities may violate regulations. They are required to expose each other's
transgressions while concealing their own. Something interesting is almost
inevitable. **The Computer genuinely wants the lightbulb changed; the comedy
is watching reasonable interventions make that objective progressively
harder to achieve.** Do not make the Computer secretly malicious or rely
on a succession of unrelated random disasters.

### Genre and form

This is an inversion of the usual *Paranoia* focalization. A citizen navigates
an absurd institution; an administrator tries to make an institution work
through citizens it cannot directly control. The latter is the primary
experiment; the former is a possible alternate reading of the same history.
The external task is deliberately trivial. The dramatic uncertainty concerns
allegiance, motivation, information, authority and the unintended consequences
of intervention, not the physics of maintenance.

Like *Papers, Please*, the work should lose something essential if either
its narrative or its mechanics is removed. Issuing a clearance, evaluating
a report, or rewarding a worker is not an interruption in the fiction:
it is how the player participates in the fiction's central conflict.
An elaborate physical simulation or a collection of scripted jokes would
miss the point. Concentrate interactive complexity where dramatic uncertainty
resides.

### Social nouns, verbs, and independent centers of agency

Start with a small cast of durable people, offices, assignments, credentials,
resources, rules and directed relationships. Each person has public duties,
private objectives, a few capabilities and locally held beliefs. Distinguish
what happened, what someone witnessed, what someone reported, and what
another party inferred. Trust, familiarity, dependence, complicity and
romantic attachment are not interchangeable.

Administrative verbs such as assign, authorize, promote, investigate,
reprimand and commend have both an intended institutional effect and a social
interpretation. Authorizing Jenkins to collect a restricted bulb removes
a logistical obstacle, but Smith may interpret the exceptional clearance
as evidence that Jenkins has compromised the Computer. Smith's subsequent
report can be sincerely believed, strategically misleading, or both.
The same transaction can elicit different responses from different people.

This is the lesson of *Dead Souls*: Chichikov offers the same absurd
transaction to successive landowners, but sentimentality, commercial anxiety,
gambling, bargaining and acquisitiveness turn it into a different social
puzzle every time. The transaction is simple; the people are the puzzle.
*The Overcoat* and *The Nose* suggest that an object or official rank can
transform social significance without changing intrinsic capability.
Kafka supplies the institution's independent absurd logic; *Oblomov*
suggests dysfunction internalized as individual inertia.

Multiple human players are not necessary for the structural experiment.
Several independent centers of agency, each with its own preferences and
information, are enough to test the premise. Tabletop improvisation and
the pleasure of dismantling another human's excuse are distinct expressive
qualities that a single-player version need not claim to reproduce.

### Organizational pathology as executable policy

The Computer's objective and its administrative model are distinct.
It observes proxies, selects interventions, and receives reports from
interested parties. Its interventions change the population it is trying
to understand. A small repertoire of locally intelligible but defective
policies can produce farce through composition:

| Inspiration | Defective inference or policy | Consequence |
|---|---|---|
| Peter Principle {cite}`peter_peter_1969` | Success in one role implies fitness for the next. | Promote the only competent technician out of maintenance. |
| Goodhart / Campbell {cite}`goodhart_problems_1975,campbell_assessing_1979` | Reward the measured proxy as if it were the objective. | Workers optimize reports rather than repairs. |
| Parkinson's Law (satirical extrapolation) {cite}`parkinson_parkinsons_1955` | Unoccupied personnel require new duties. | Reporting offices proliferate. |
| Streetlight effect | Treat easily observed facts as the most relevant evidence. | Hidden problems disappear from the dashboard. |
| Attribution error | Explain every failure as a personnel defect. | Punish workers for mutually incompatible instructions. |
| Escalation of commitment {cite}`staw_kneedeep_1976` | Prior investment justifies further investment. | Preserve a failing program at increasing cost. |
| Survivorship bias | Survivors prove the policy effective. | Repeat the assignments that eliminated everyone else. |

These are deliberately defective fictional policies inspired by the named
principles, not formal definitions or empirical models of them.

A technician repairs the bulb, is promoted to supervisor, and is replaced
by someone who cannot repair it. The resulting failures prompt mandatory
reports. The supervisor excels at reporting and is promoted again. Eventually
the department produces excellent reports in complete darkness. Each step
has an intelligible local cause; the chain, not a prewritten punchline,
is the joke.

### Misprovisioning as an expressive instrument

The accidental beloved casting in *Dragon's Dogma*
{cite}`capcom_dragons_2012,gregaman_dragons_2012` is a useful negative
precedent: routine interactions with a merchant could make that character
the dramatic love interest without the relationship having been earned.
The error is not flexible casting itself, but mistaking an available proxy
for the semantic requirements of the role. A romance might instead provision
opportunities for attachment to develop before committing the role.

Here the same pathology can be intentional. Jenkins and Smith happen to
work effectively together. The Computer infers romantic compatibility from
a transient correlation and issues a mandatory marriage license as a reward.
Smith objects that they are already married; the Computer removes the
redundant administrative relationship. Subsequent arguments are recorded
as further evidence of frequent communication and thus compatibility.

**Distinguish an engine that makes a semantic error from a fictional agent
that makes a semantic error.** The authoritative fabula records the actual
work history, the Computer's inference, the legal assignment, and the
participants' responses separately. Issuing a marriage license may establish
a legal relationship; it must not silently establish affection, consent or
romantic attachment. The defective inference belongs to the agent's policy,
not to the engine's role semantics. The inference and its observable
consequences should be reproducible. The system's errors can then generate
the evidence that appears to validate its errors.

### Progression and presentation

The immediate task can reduce to three conditions: someone possesses a
replacement bulb, has access to the fixture, and is willing to replace it.
The Computer can modify incentives and permissions, but willingness is
not equivalent to authorization. Feasibility, volition, response/outcome
and rendering remain distinct (as in #665).

Retain history between assignments: a vending machine repair, then a
birthday party for the Computer. Survivors remember betrayals, preferential
treatment and successful accusations. Rules introduced to solve the first
problem become constraints on the second. This is an inversion of
*Groundhog Day* {cite}`ramis_groundhog_1993`: instead of a protagonist
accumulating wisdom in a reset world, the institution accumulates dysfunction
around a protagonist with a straightforward purpose. Success can mean actually fixing the bulb,
not merely obtaining a favorable report; failure may be a functioning
bureaucracy with no functioning light.

Present reports, orders, testimony and occasional witnessed incidents
with explicit attribution. The Computer's administrative dashboard may
be wrong without the journal or runtime becoming incoherent. Provide
enough discoverable causal evidence that the player can formulate and
test a better policy; hidden information must not reduce play to arbitrary
guessing. An eventual policy-editing mode could let the player diagnose
and amend the defective rules, but no general policy editor is required
for the initial experiment.

**StoryTangl connection.** Existing graph entities, role provisioning,
predicates/effects, scoped affordances, attributed JOURNAL and replay are
candidate rails for an original, world-owned social model. #665 provides
the relevant proposed separation of binding, eligibility, preference,
response and realization; The Unobserved Day supplies the adjacent
autonomous-event experiment. Neither establishes a shipped general social
agent runtime. Start with explicit advancement and bounded local
behaviors, not real-time background execution, a universal psychology
engine, LLM agents, or multiplayer lanes. Keep intentional classification
errors in world policy, and use ordinary committed state and journal
effects rather than a competing simulation authority.

**Unresolved questions.** How small can the social vocabulary be before
behavior becomes repetitive? How can the Computer learn enough to act
without omnisciently reading private motives? Which contradictory rules
are deliberately authored, and which emerge from ordinary policy updates?
Can an intervention change later exchanges without requiring every
interaction to know the whole cast? How much of the humor is genuinely
generated by causal composition, and how much depends on authored
realization? Should a successful intervention be allowed to resolve the
predicament cleanly? (Yes for the initial proof; do not force farce by
invalidating legitimate success.)

**First playable proof / unlock.** One office, three or four recurring
workers, one fixture, one replacement bulb, two conflicting obligations,
a private affiliation, and a handful of administrative verbs. Begin with a
solvable baseline and introduce a limited social complication. Provide
explicitly advanced responses and at least two seeded traces: a successful
repair and a plausible intervention that creates a new obstacle through
changed trust, clearance, assignment or belief. Include one proxy-driven
misclassification (promotion or mandatory marriage), an attributable report,
and a downstream response to the new state. Compare actual task completion
with reported success. Replay the traces through normal runtime/Service and
a text client; preserve the distinction between fact and inference on reload.

**Falsifiers.** If every worker merely executes the Computer's orders, the
social-agency claim fails. If the same exchange yields the same response
regardless of relevant motives and history, the social-composition claim
fails. If the joke requires an arbitrary scripted disaster rather than a
traceable consequence, the policy-composition claim fails. If a legal role
assignment silently rewrites private attachment, the epistemic distinction
fails. If the player cannot discover enough to improve their decisions,
the resulting opacity is a design problem, not evidence of successful satire.

A second assignment, accumulating regulations, alternate citizen
focalization, automatic story sifting and reusable social abstractions
are follow-up experiments only. Record shared versus bespoke implementation
if this seed is selected, and let demonstrated reuse motivate extraction.
The first proof is a genre étude, not a new engine subsystem.


(wd-second-bell)=
## Second Bell

**Stage:** showcase seed. **Implementation direction:**
[#395](https://github.com/derekmerck/storytangl/issues/395).
**Existing proof:** [Hall Monitor](https://github.com/derekmerck/storytangl/tree/main/worlds/hall_monitor).

**Premise and invariant.** A school day of conflicting instructions, recurring
students, limited attention, and bureaucratic comedy distinguishes rules-correct,
rewarded, compassionate, and actually beneficial outcomes. A local ruling returns
later as a consequence for a recognizable person.

**StoryTangl connection.** Hall Monitor proves attributable delayed consequence
over credentials. A sibling could add bell pressure, changing announcements, and
competing obligations over the same facts. Mira's inhaler proof should remain a
narrow fixture, not become a fragile full-day script.

**Author-facing experiment (matrix A07).** Given accreting
credential/rule declarations, *enumerate a satisfiable case where two
rules conflict* and cite the source rules, **without first authoring
the conflicting case**. If the author must supply the witness, no
rule-conflict discovery has been shown. Hall Monitor currently proves
evaluation of a particular case and its delayed effect, not this
stronger static-analysis claim.

**Unresolved question.** How does the reader learn that institutional success and
helping someone can diverge, without a hidden morality score doing the explaining?

**First playable proof / unlock.** One bell-to-bell interval, two conflicting
demands, a ruling, and the student's return. Test whether existing credentials,
schedule, and authored aftermath carry the distinction. No generic ethics or
relationship subsystem is implied.

## Fogbound Manifest: a showcase sibling

**Stage:** showcase seed. **Implementation direction:**
[#395](https://github.com/derekmerck/storytangl/issues/395).
**Existing proof:** [the composition demo](https://github.com/derekmerck/storytangl/tree/main/worlds/composed_beat_demo),
already titled *Fogbound Manifest*.

**Premise and invariant.** Old Maro, fog, an inaccurate manifest, and disputed cargo
make trust, inspection, concealment, and delivery matter to one incident. Later
reconstruction changes the meaning of an earlier transaction.

**StoryTangl connection.** The current world proves gather/enrich/compose and a
reputation change. A larger mystery could combine inspection, a warehouse sandbox,
transactions, and delayed revelation. The composer proof does not establish that
this larger plot already plays.

**Unresolved question.** Which claims are supported, which are merely believed,
and what does each participant remember when the cargo changes hands?

**First playable proof / unlock.** One cargo, one disputed document, two
dispositions, and a return scene depending on trust and the actual disposition.
Keep the compact fixture intact. The sibling tests whether composed beats and
mechanics mutually constrain a mystery instead of decorating disconnected systems.
