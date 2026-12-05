# Open Links: Requirement-Bearing Edges and the Planning Matrix

*(formerly "The Affordance Model" — affordance is one direction of the primitive
defined here, not the whole of it; see the naming note at the end.)*

**Document Version:** 2.4
**Status:** CANONICAL — defines the **open link** as StoryTangl's planning
primitive and frames `Dependency`, `Affordance`, and `Fanout` against it via a
feature matrix. v2.2 filled in the #255 audit table (issues #255/#268); v2.3
records the concept-donation/source-binding distinction, the proposed `When` /
`Time` Story vocabulary, and explicit owner-directed sub-story mutation. Those
extensions are **design direction, not claims of implemented runtime behavior**.
v2.4 adds the reconciled assembly/gating/walking contract for #236/#255; runtime
convergence remains partial.
Several domain layers (menu fanout, sandbox interactions,
scheduled events) are *coordinates* in this matrix; some have drifted into
bespoke vocabularies and are noted as convergence debt rather than separate
concepts. The `OpenLink` base object near the end is a **mental model, not an
immediate refactor** — do not build it yet.
**Relevant layers:** `tangl.core` (Selector/Edge), `tangl.vm.provision`,
`tangl.story.episode`, `tangl.mechanics.sandbox`

```{storytangl-topic}
:topics: open_link
:facets: overview, design
:relation: defines
:related: provisioning, traversal, sandbox, journal
```

See also:
[Scoped episode donation checkpoint](../../api/story/SCOPED_DONATION_DESIGN.md)
for #702's reference ownership, source bookkeeping and scoped projection,
[glossary.md](../glossary.md) ("Open Links and Projection") for the shared
vocabulary table these terms anchor,
[PROVISIONING.md](PROVISIONING.md) for how open endpoints are bound,
[HUB_FANOUT.md](../story/HUB_FANOUT.md) and
[SANDBOX_FANOUT_DESIGN.md](../../notes/SANDBOX_FANOUT_DESIGN.md) for the
link generators,
[INTERACTION_VOCABULARY.md](../story/INTERACTION_VOCABULARY.md) for the
client-facing rendering of projected links, and
[MU_AFFORDANCES.md](../../notes/MU_AFFORDANCES.md) for relationship-bound
microconcepts that ride on bound providers, and
[NARRATIVE_CONTROL.md](../story/NARRATIVE_CONTROL.md) for when a variation
should be an affordance at all rather than prose or explicit structure.

---

## Compact doctrine

> Dependencies pull from the cursor. Affordances offer from scoped or
> provisionable concepts. Fanouts generate many receiver-owned open links.
> Planning attaches cheap existing affordances first, then satisfies remaining
> dependencies through materialized or latent provisioners, ranks candidates by
> scope distance and materialization cost, and only then projects bound
> traversable links into choices. **Source admission is binding; live
> availability and choice disclosure apply only after projection.**

The rest of this document expands that paragraph.

---

## Assembly, gating and walking: convergence contract

**Status:** reconciled design target for #236/#255; implementation is partial.
This governs the next migrations. Representation and call-completion checkpoints
remain explicit below.

### Three operations

| Operation | Responsibility |
| --- | --- |
| Assemble | Reconcile the graph with declarations over a requested neighbourhood. |
| Gate | Read whether an existing opportunity is still structurally justified and usable now. |
| Walk | Follow an edge, maintain control flow, and request arrival readiness and phases. |

One reconciliation core compares entailed construction keys with existing bindings,
materializes missing instances or links, retains continuing bindings, and retires
obsolete projections. Families supply declarations, construction-key inputs and
gate policy to this core. Dependency requests and scoped offers share its matching
and materialization machinery. Several discovery passes may expose further
requirements; retirement applies only to bindings covered by completed discovery.
Each migrated family replaces its own create/retain/retire loop with this core.

A declaration describes a contribution. Its owner makes it discoverable; a
provider supplies a required resource; a receiver is the attachment site; a
destination is where an Action goes. Each reference states its actual role.
Current resolver consumers interpret an Affordance's successor as a supplied
resource; generalization must reconcile that reader explicitly.

Reusable Action declarations belong at the `EntityTemplate` boundary. Only
receiver-local materializations are executable graph Actions. Scene calls, local
verbs and automatic actions use ordinary Action vocabulary and one assembly path.
A bound but unavailable Action remains a valid runtime edge. Catalog references
or explicitly owned embedded templates use existing constructor form. Their
precise storage/reference shape remains the slice-3 coding checkpoint.

### Three invariants

**Idempotence:** the same declarations, effective inputs and neighbourhood preserve
the semantic graph, continuing UIDs, provider choices and attachment order. This holds
after restore under the same authorities and inputs; changed inputs after a call
require reconciliation.

**Locality:** each condition uses the context prescribed by its declaration kind.
The receiving site, source and destination each keep their prescribed evaluation
role, independently of the offer's authoring owner or attachment history.

| Witness | Evaluation context |
| --- | --- |
| Source requirement | Actual receiver or qualifying ancestor |
| Offer gate / route guard | Receiver / source |
| Destination admission / entry readiness | Destination / entry |

**Separation:** assembly owns changes to derived opportunities, gating reads their
current justification and availability, and walking delegates construction to
assembly. Accepted UPDATE/FINALIZE effects change relationship inputs through
ordinary APIs; namespace reads and validity checks reflect those changes immediately,
and new derived links appear at the next assembly boundary.

The shared relationship vocabulary starts with scope membership, explicit custody
exposure and bound Roles. First-slice witnesses fix their common interpretation;
declarations state which relationships they require. An extension adds a concrete
consumer witness and uses the same reconciliation core. Mobile/custody donor
policies still need their own migration witnesses.

Structural participation and live availability are declared separately. Temporary
schedules, locks and willingness normally gate existing links; loss of legitimate
donor scope can end an attachment.

Selection rechecks justification and live gates, refusing stale Actions before
assembly removes them. Accepted selection that needs a latent destination separately
requests assembly/readiness before traversal. Creation as a story consequence uses
normal materialization and provenance.

### Three questions a scoped offer answers

Scoped offers stay ordinary retained Actions. Judging one asks three questions,
each in its own context:

1. **Does this offer still belong here?** The actual receiver, the sponsor's
   exposure there, and the binding that produced the Action. `source_ids` is past
   attachment, not present justification. Losing scope prevents selection at once,
   even while cleanup waits for a live call to return.
2. **May the reader take it now?** Sponsor, offer and Action guards in the
   receiver's context. One `assess_choice` per Action per menu draw serves
   disclosure, the reason and the blockers; a guard may count or draw, so it is
   not asked again to explain itself. Submission judges afresh.
3. **Can the destination admit the reader?** The Scene and entry Block in their
   own contexts. Preview may find a latent destination viable; selection assembles
   it for a real admission check. Refusal may leave dormant shape assembled with no
   arrival effects, call bookmark or journal output.

Rebuilding every offer on every draw would discard stale bindings for free but
churns handles and complicates return bookmarks and restore. One universal
`available()` shortens call sites but hides whose namespace applies and whether
the question may assemble. A shared per-draw assessment buys most of the
simplification without a new offer model.

An offer existing and an offer being available are different questions, and
neither is freshness. "Source is cursor" is the usual check that a submitted
choice was offered here; on a shared page that serves many subjects it is not
enough, because the same Action is offered on every visit. Freshness is a
Service handshake, not a VM judgment: every choice goes out stamped with the
`step` of the page that offered it, and a reply names that step as `as_of`. The
Service refuses an answer to any other page before the ledger runs. A reply
without `as_of` is taken as current. `as_of` is a step, not a token: a step
number can recur after rollback or in another ledger, and the handshake promises
no concurrency control or idempotency. Edges unique to one page do not need it,
since the cursor already fixes their step, but clients echo it on every choice.

A choice payload therefore plays two roles, and freshness is no longer one of
them. **Arguments** are authored or generated on the edge, inside its
construction key: in an explicit fan-out (a game's moves) each option is its own
edge, and stale ids stop resolving when the fan-out is rebuilt. **Input** is what
the reader supplies, checked against the edge's `accepts`. Both still arrive in
the merged `selected_payload`. A reader that needs only the arguments, such as
an invoked scene learning its cause, reads the edge's own payload.

Adjacent decisions stay separate: #757 owns offer freshness across visits; #741 owns which occurrence a reference resolves to
(the shared bard and two distinct dens together); #762 owns whether a bound actor
is on stage (absent can still be callable); #703 owns competition among otherwise
eligible offers, which needs the whole candidate set (Cedar City #100).

### Identity, freshness and retirement

A retain key distinguishes declaration occurrence, receiving site and effective
construction parameters. Equal keys retain the binding; changed keys replace it,
retiring the old binding under the lifetime rule below. Payload, cost or target
values baked into construction belong in the key; a binding with changed construction
inputs is stale until assembly replaces it. Gate inputs and live instance state
are read at their normal evaluation boundaries.

The first slice keeps declarations fixed and tests explicit replacement. In-place
refresh during assembly needs a consumer witness before it becomes an additional
behaviour. `source_ids` retains deduplicated attachment history. Event-occurrence
identity remains a separate consumer concern.

Loss of justification immediately prevents further selection. Physical removal
preserves objects required by active calls/bookmarks, including return information.
The lifetime checkpoint must name the live references that pin an object and when
existing Ledger/persistence machinery can release it. Historical fragment IDs and
live bookmarks have different lifetime requirements.

### Breadth, readiness and control flow

The same core accepts broad setup and narrow runtime neighbourhoods. EAGER setup
establishes the admitted configuration for this playthrough; runtime assembly works
over the requested neighbourhood. Frame planning provisions immediate destinations
and their containing scopes in their own contexts; selection uses the same readiness
path. Beyond that neighbourhood a structurally viable destination requires readiness,
not a verdict based on template locals. Gating remains read-only. After source and
payload checks, selection may assemble dormant shape; admission reads the established
namespace before a bookmark or traversal. Templates support structural requirement
matching, but never stand in for a destination namespace or simulate admission. A
resolver's candidate pools belong to its context: deriving a new context requires a new
resolver for that node. A refused destination can remain assembled without a bookmark,
traversal, arrival effects or journal output; there is no general rollback promise.
Tentative scarce claims require explicit ownership and release and are outside this
path; retained ordinary casting is not a tentative claim. Container crossing and
completion remain #726 and #560, respectively.

Frozen shape requires construction closure and refuses newly required expansion.
Availability stays live. Current setup requires EAGER for freezing; each donation
family establishes its supported modes through witnesses. Breadth and expansion
permission are inputs to the same mechanism.

A traversable declaration separates activation, target binding, call completion
and after-call disposition. PLANNING precedes PREREQS. A guard-closing automatic
self-loop uses POSTREQS (`last`) so its UPDATE effect can close its guard. A `first`
redirect runs at PREREQS, before UPDATE. Phase-resume starts at its declared entry
phase; re-entry requests reconciliation and the chosen state phases.

Current calls complete by exhaustion; a plain jump preserves open calls. #560 owns
explicit return, abandonment and run-ending completion, including the risk of later
unrelated exhaustion popping an abandoned frame. A dynamic return resolves active
call context. Completion policy and active-bookmark retirement remain checkpoints.

### Not implied

- Separate family reconciliation loops, a new `OpenLink` base, registry or serializer.
- Graph construction or cleanup during gating and read-only viability preview.
- Declaration-only executable Action prototypes or fake provider endpoints.
- Attachment history selecting adjacency, binding identity or evaluation context.
- An empty assembly request proving frozen construction closure.
- A plain jump or lexical scope exit abandoning a call or resetting a run; explicit
  return alone settling abandoned-frame lifetime.

### Witnesses and migration

Witness setup/first entry, ahead-planned movement, unresolved selected destination,
automatic transition, call/re-entry or phase-resume, and restore/continued play.
These are witnesses of the common invariants. Include two receivers, opposing
namespaces, changed relationship inputs, an active call during detachment, and
construction at a previously unprojected receiver after restore.

First implement shared Action assembly and migrate the complete location-interaction
family. Then migrate Wait and map travel, followed by fixture, asset, mob and
scheduled contributions in bounded PRs. Each deletes superseded machinery, retains
or explicitly revises useful capabilities, and checks idempotence and no-change cost.
Each witness must produce the intended opportunities as well as satisfy the
invariants. Mobile scope and destinations beyond one radius remain named follow-ups.
Calendar costs/capacity remain domain policies; #560 owns return execution, #456
event occurrences, and #692 comparison vocabulary.

---

## Thesis

StoryTangl's planning model is built on **requirement-bearing open links**. A
relationship may be represented *before both of its endpoints are known*. A
`Dependency` and an `Affordance` are the same object with opposite fixed
endpoints; `Fanout` is a cardinality/rule-generation mode that produces many such
links. Planning **binds** open endpoints using scoped providers and provisioners,
then **projection** turns bound relationships into choices, namespace facts,
journal fragments, effects, modifiers, or redirects.

The operational discipline: **dynamic interactive opportunities should not spawn
new parallel channels.** They lower into the existing pipeline — scoped provider
contribution → requirement matching → binding (one) or fanout generation (many) →
phase-specific projection into ordinary outputs.

The founding motivation, kept in view: a choose-your-own-adventure is an
imperative, hand-threaded recipe, but it can be re-expressed **functionally as a
field of affordances** — provider-fixed open links the world publishes, bound
against whoever fits. The functional form is easier to validate for
**reachability and finishability**, because those are properties of which open
endpoints can ever bind, not of which choices an author happened to write. Think
of this as *pandoc for interactive fiction*: one intermediate representation that
authoring forms compile into and analyses run against.

---

## What an edge is here (read this before "fixing" anything)

In a completed mathematical graph an edge is usually modeled as an ordered pair:

```text
Edge = pair<Node, Node>
```

StoryTangl's runtime graph does **not** use that model. An edge is a first-class
graph entity representing a relationship, with endpoint *references* that may be
unresolved during planning. An **open link** is therefore not an invalid or
half-broken edge. It is a relationship object carrying a `Requirement` for a
missing endpoint:

```text
Open link = fixed endpoint + Requirement(open endpoint) + policy/predicates/provenance
```

Provisioning binds that endpoint or reports failure. This is intentional:
StoryTangl represents **self-assembling narrative structure**, not only finished
topology. The graph is a partially folded object whose relationship sites carry
shape constraints; planning is the folding/binding process.

The protein / self-assembling-jigsaw intuition is exact:

```text
A Dependency is a binding site on the requester.
An Affordance is a binding site on the provider.
A Requirement describes the shape that can bind there.
Provisioning performs the binding.
```

> **Implementation warning.** Do not "normalize" open links into only fully-bound
> graph edges. Open links *are* the planning surface. They are intentionally graph
> entities with one unresolved endpoint. Replacing them with ad-hoc side tables,
> nullable special cases, or fully-bound placeholder nodes hides the requirement
> from the provisioner and breaks the self-assembling graph model. The open
> endpoint is not a bug to route around; it is the basic unit of work in the
> provisioner.

---

## Direction: same object, opposite fixed endpoints

`Dependency` and `Affordance` are directional duals — the duality is about
**which endpoint is fixed**, not "push vs pull" (that only describes the
cursor-centric plumbing; candidates are gathered at the cursor either way):

```text
Dependency:
    fixed endpoint = requester/source, usually cursor
    open endpoint  = provider satisfying the requirement
    "this node needs something shaped like X"           (addressed)

Affordance:
    fixed endpoint = provider/concept
    open endpoint  = compatible requester/source/context
    "this concept can participate in something shaped like Y"  (broadcast)
```

In code both are `Edge + HasRequirement[PT]` with the same `set_provider` /
`set_successor` machinery, so one resolver matches both. They are **duals at the
matching surface, not synonyms in implementation** — they differ in **obligation
and failure semantics**:

- A **hard `Dependency` is consumer-side pressure.** If its open (provider)
  endpoint cannot bind, the frontier blocks and provisioning is driven to *make* a
  provider exist. The need is an obligation.
- An **`Affordance` is provider-side availability.** If its open (context)
  endpoint finds no taker, nothing is offered and nothing fails. The offer is
  optional.

So you cannot freely swap one for the other and keep behavior. Where obligation is
genuinely symmetric, an edge can be authored in whichever stance reads naturally
(`X needs Y` / `Y affords X`) and both lower to the same matching — but
obligation/failure stays an explicit property of the link.

### Mapping to the current VM linkage (do not reverse the wiring)

"Fixed endpoint" above is a statement about **ownership/origination** — which side
the open link conceptually belongs to and offers from — *not* a prescription for
the graph's `predecessor`/`successor` slots. The current provisioner deliberately
keeps both forms cursor-centric:

> Contract (`Resolver._iter_local_affordance_providers`): the frontier/source is
> the affordance **`predecessor`**, and the pushed provider/resource is the
> affordance **`successor`**. Fanout creates `Affordance(predecessor_id=source.uid)`
> then `set_provider(provider)`.

So in code **both** `Dependency` and `Affordance` wire `predecessor = frontier`,
`successor = provider`; they resolve at the cursor either way. The difference the
current `Affordance` encodes is *EXISTING-bias and push semantics* (a preferred,
already-available local provider), not a reversed edge. The conceptual
"provider-fixed" framing describes who *owns/offers* the link (e.g. "the sword
affords DrawSword"); it does **not** mean an implementer should swap the graph
endpoints. Converging #255 should preserve the `predecessor=frontier /
successor=provider` linkage and the existing provisioner semantics — the matrix
below is about classifying ownership, direction, and provider state, not about
rewiring topology.

An `Affordance` can also record ordered `source_ids` and a separate
`source_requirement`. These UUIDs identify sites that have attached to a shared
offer; they do not add graph endpoints or make the affordance executable from
those sites. Rechecking an unchanged site preserves its position; an explicit
reattachment moves it to the end. Source matching takes the site or context
being evaluated, never an implicitly selected most-recent site. The record is
not live eligibility: a consumer must recheck scope and structural matching at
the actual receiver, then apply ordinary availability and lock policy there.
Local traversal remains a binary edge, such as a receiver-to-destination Action.
Merged #706, #707 and #709 establish characterization, reference ownership and
source-site bookkeeping. #710 connects EAGER mutable owned scenes to
scoped discovery and revalidated local Action projections. LAZY/JIT and frozen
projection and broader consumer convergence remain follow-on work.
Story may also address an ordinary Scene Role as `scene.roles.role`: the
Role edge remains the owner, while its currently bound Actor is a distinct
provider. This relationship-local scope does not follow the Actor into another
Role and does not make ownership a namespace or containment hierarchy.

---

## The planning matrix

This is the ontology. Every confusing case has a home as a row of coordinates,
so no new classes are needed:

| Axis | Values | Meaning |
|---|---|---|
| **Origin** | explicit / implicit | Authored static link vs rule-generated link |
| **Direction** | dependency / affordance | Fixed source requests provider vs fixed provider offers to source |
| **Provider state** | existing / latent | Materialized scoped entity vs template/token/provisionable offer |
| **Target kind** | concept / episode | Bound link resolves to a semantic provider vs a traversable node/action |
| **Source attachment** | unbound / bound (or provisionable) | A donated relationship persists independently of which receiver currently satisfies its source requirements |
| **Use state** | available / unavailable | A projected bound Action may exist, but predicates can still block its use |
| **Cardinality** | one / many | Single best binding vs fanout/all admissible bindings |
| **Arbitration** | scope distance / cost / specificity / priority | Ranking when multiple candidates satisfy the requirement |

### Origin (explicit/implicit ≈ static/dynamic)

```text
Static dependency:   this scene needs Actor(role="villain")
Static affordance:   sword affords DrawSword to compatible combat contexts
Dynamic dependency:  a menu rule generates one dependency per visible destination
Dynamic affordance:  every carried item with usable_here(ctx) generates an
                     affordance link to the cursor
Fanout:              a dynamic rule generates many open links, then binds/projects
                     each admissible target
```

So **`Fanout` is not a third peer** to dependency/affordance. It is a
*cardinality / rule-generation mode over open links* — receiver-owned enumeration
(menu) or provider-owned offering (dynamic affordances).

---

## Provider state is the architectural hinge: existing vs latent

When planning meets an open link, the open endpoint can be satisfied by either an
already-present entity or a provisionable plan — and this applies **symmetrically**
to both directions:

```text
existing / materialized:
    entity already in graph / scope / namespace

latent / provisionable:
    template, token singleton, update-clone, or other provisioner offer
    can create or expose it
```

```text
Dependency latent:  scene needs a villain; the provisioner can materialize one.
Affordance latent:  a global restart command or scheduled-event template can offer
                    itself here without being physically attached to every node.
Episode latent:     a projected choice points to a destination that can be
                    JIT-provisioned if selected.
```

The episode-latent case is crucial for traversable choices: a choice can be
*available in the menu* even if its destination is not fully materialized yet, as
long as the plan to materialize it is valid and cheap/acceptable. A bound link
therefore holds either a present reference (`provider_id`) or a deferred plan
(`provider_plan` / `provision_offer`); when materialization commits is
implementation detail. (See [PROVISIONING.md](PROVISIONING.md); the staleness /
refresh handling for latent menu targets is deferred in
[HUB_FANOUT.md](../story/HUB_FANOUT.md).)

---

## Target kind and projection: concept vs episode

The bound endpoint's kind is a real cut, **orthogonal** to direction:

```text
concept-binding:
    fills a role, setting, asset slot, mood, guide, modifier source, etc.
    Affects namespace / journal / effects but is not itself traversed.

episode-binding:
    resolves to a traversable node or edge. Projects as an Action / choice.
```

```text
sword affords "draw me":   provider = sword concept; projected destination may be
                           a self-loop / action / effect, not necessarily an episode
north exit affords travel: provider = neighboring location/episode; projected as a
                           traversable Action
villain role dependency:   provider = actor concept; no Action necessarily
scheduled festival event:  provider = event concept or episode; may project Journal
                           only, an Action, a redirect, or an availability modifier
```

This corrects the earlier mistake of "projection is decided by provider type."
Projection is handler dispatch:

```text
projection = function(link kind, bound endpoint kind, phase, predicates, context)
```

The caller kind and phase are the actual dispatch keys (e.g.
`@on_provision(wants_caller_kind=...)`). So **"affordance" does not mean
"choice"** — an affordance is just a provider-fixed open link; traversability is an
independent property of the bound endpoint. Outputs are ordinary: `Action` edges,
fragments, namespace values, filters, modifiers, redirects. No `ChoiceAffordance`
/ `ContentAffordance` / `ModifierAffordance` subclasses are warranted unless a
concrete second implementation forces one.

---


## Story concept bindings: who, where, what, and when

The **indirection is the feature**: a Scene declares its needs independently of
the particular concepts used to realize it. Existing Story examples are
`Role` → `Actor` and `Setting` → `Location`; an abstract prop → concrete
asset would be analogous if a real consumer requires that extra indirection.
The proposed temporal peer is **`When` → `Time`**: a Story-level requirement
edge and a provisionable temporal concept, using the existing
`Dependency`/`Requirement` resolver rather than a new scheduling subsystem.

A `When` may bind the implicit **`now`** supplied by the cursor and its scoped
time, provided that provider satisfies its requirements. Otherwise ordinary
provisioning policy may select/create another eligible temporal concept or
leave the requirement unsatisfied. `Time` names an *identifiable narrative
referent*, not necessarily a date or closed interval. “Someday,” “historically,”
“some future evening,” and “the evening of the wedding” can all be concrete
providers with different degrees of determination. Temporal descriptions and
relations are evaluated against an explicit scoped/cursor reference; **future
and past are relative to that anchor**, not permanent properties of a provider.
Binding a future occasion neither advances the clock nor fixes its calendar
coordinates.

A wedding scene may keep its authored `When(wedding)` while an existing
wedding occasion is refined (autumn evening; weekday deduced from a ten-day
offset), viewed in a flashback, or rebound to another `Time`. The same
narrative structure can likewise recast a `Role` or relocate a `Setting`.
Adding a consistent fact is not the same as a deliberate retcon that revises
a previously established fact; the initial Story type need not implement a
temporal constraint solver or belief-revision engine to preserve that
distinction. Stable occasions and their relationships belong to the fabula;
the cursor and journal govern discourse order.

This vocabulary is **optional**. Worlds that need only `period="evening"`
in a namespace, or a dataclass for an actor, can keep that lighter
representation. The reason to provision first-class concepts is identity,
witnesses, binding provenance, interrogation, and rebinding—not compulsory
conversion of every scalar into a graph entity. Sandbox `WorldTime` and
`ScheduleEntry` remain valid domain facilities; no universal Story clock or
host-clock default is implied. See [#255](https://github.com/derekmerck/storytangl/issues/255)
(concept convergence) and [#556](https://github.com/derekmerck/storytangl/issues/556)
(temporal/contextual consumer).

---

## Availability is after binding

Keep two questions separate:

> **Binding** answers "can this relationship be formed?"
> **Availability** answers "can this bound relationship be used now?"

```text
A door may bind as an exit, yet be unavailable because locked.
A sword may bind as a combat affordance, yet be unavailable because peace-bonded,
    silenced, cursed, or the player refuses violence.
A guide may bind as an interjection source, yet be unavailable because an atomic
    sequence suppresses inner voices.
```

Consequently, **planning should preserve unavailable-but-known *bound*
Actions** when a client wants disabled options, and filter them when a client
wants only executable actions. **Source admission**—a receiver satisfying a
donation's source/context requirements—belongs to binding, *before*
projection. **Live availability**, historical suppression, and client
disclosure are subsequent use-time decisions.

The existing #527 location/scope scheduled-event implementation is a
**deliberate compatibility case**, not the new source-binding contract:
it retains static receiver Actions regardless of schedule/presence matches
and gates them live. Mobile/fixture/asset/game projections presently use
their own ephemeral refresh paths. Do not silently migrate either family or
claim every donation consumer has converged; characterize provenance, lifecycle,
and restore before any change in behavior.

[#703](https://github.com/derekmerck/storytangl/issues/703) tracks an optional
allocation policy among admitted and available offers. Structural non-admission,
live availability refusal and capacity loss remain distinct; resolver provider
ranking does not define claim order. A read-only claim preview observes durable
commitments through provider availability and capacity, then allocates residual
capacity. Rendering or preview does not rewrite bindings, reserve resources or
spend; ordinary provisioning may still establish bindings during its supported
PLANNING boundary. A selected interaction revalidates before committing.

---


## Concept donation: persistent offer, contingent source, live use

A concept can **donate an affordance** with a sponsoring parent (Aria, a
location, an asset, or an evening), an open/optional receiving **source**, and
a destination episode or other projected result. The donation remains a graph
relationship even when no current receiver qualifies. Its sponsor is its
**origin/owner**, not automatically the traversable Action's
`predecessor_id`: in today's resolver both `Dependency` and `Affordance`
still use frontier-first `predecessor = receiver` wiring (see above).

Separate three lifecycles:

| Layer | What persists / changes | Failure / change meaning |
|---|---|---|
| **Donation** | Sponsor-owned offered relationship, possibly source-unbound | No eligible receiver does not destroy the offer |
| **Source binding / Action projection** | Receiver and witnessed contextual requirements; ordinary Action attached here only if satisfied | Missing actor, venue, `When`, or sponsorship scope means **no attached Action here**, not an unavailable one |
| **Live availability** | Predicates evaluated on an already-bound Action | `foo != bar` disables the attached Action without unbinding it |

For example, Aria can donate `Play Lullaby` requiring a
`Setting(#venue)` and `When(evening)`. Or an Evening concept can sponsor the
same interaction requiring `Role(#bard)`. The sponsor/attachment supplies an
**actual binding witness** where it entails a requirement; it does not
merely waive a Boolean presence test. The resulting bindings tell narration
*which* bard, venue, and occasion were selected. A predicate such as
`someone_has("#bard")` may be evaluable but cannot provide that witness.
Use-time conditions remain legitimate and separate.

Fan-in (one offered relationship finding qualifying scene entries) and
fan-out (many compatible receivers or links) are **cardinality/projection
patterns over the same open links**. An incoming scheduled interaction can
attach at an ordinary Scene/Block, not only a sandbox hub. The projected
edge is ordinary VM/Story structure; no scheduler-specific traversal class.

Re-entering a dynamic node should **reconcile the attached frontier** with
current scoped sponsors and requirement satisfiers: retain unchanged source
bindings where supported, detach no-longer-valid ones, bind newly eligible
ones, and reevaluate availability afterward. Aria might have left; the
`When(now)` provider might no longer satisfy “evening.” Blindly regenerating
all identities is unnecessary, while keeping a no-longer-qualified source
binding as merely unavailable loses the distinction between *no relationship*
and *a forbidden use*. Retention policy is per supported sponsor family;
#527 is not a blanket guarantee for all donations.

### Writes from a called sub-story: change the owner, then reconcile

A callee may invalidate the context that made its call possible. At the Inn,
Aria donates “Fire Aria”; the nested conversation commits an employment or
presence change; returning to the Inn must not resurrect her employment-
dependent offers. The write needs a `nonlocal`-like **explicit owner target**:

- Employment state belongs to the employer/relationship owner; physical
  presence belongs to its presence owner; clearing a specific `Role` binding
  means mutating that *edge*. These operations are not interchangeable.
- `ctx.get_ns(node)` is a **gathered read view**, not a write-through chain
  to whichever ancestor contributed a key. Existing effect sync-back to
  target `locals` is not a general inherited-binding mutation API. Do not
  infer writes to arbitrary enclosing scopes from namespace shadowing.
- `_predecessor` / `_p` refers to the current selected edge's predecessor,
  **not necessarily the originating caller of a nested sub-story**. The
  call bookmark can locate the origin; the concept/binding graph must
  identify the authoritative owner. A narrow explicit write target should
  reuse existing graph and effect APIs, not create a second state store.

The return policy is orthogonal. Today's `return_phase=PLANNING`
re-enters and re-provisions the caller, but `Frame` skips `VALIDATE` on
phase-entry returns: it does **not** prove the old caller is still an
admissible scene. A sandbox hub commonly assumes returnability and
refreshes; a scene whose required `When` or `Setting` no longer qualifies
may need a different policy. #560 should characterize caller admission on
re-entry **without changing legacy sandbox returns by fiat**.
A **resume** of an interrupted phase is different: it continues the
established context rather than silently recasting and re-provisioning it.
[#255](https://github.com/derekmerck/storytangl/issues/255) owns convergence of
source binding and explicit owner-directed mutation; #556 is a contextual
consumer; [#560](https://github.com/derekmerck/storytangl/issues/560) owns VM
return/disposition and any validation/admission seam.

A shared once episode uses destination history; incident-per-cause identity is
consumer policy, not a universal cast key. Follow-on consumers include
[#654](https://github.com/derekmerck/storytangl/issues/654) /
[#704](https://github.com/derekmerck/storytangl/issues/704) and
[#669](https://github.com/derekmerck/storytangl/issues/669) /
[#705](https://github.com/derekmerck/storytangl/issues/705). The future
“Fire Aria” mutation witness should first use existing effects and explicit
graph/binding APIs, rather than presume a new mutation API.

---

## The source need not be the cursor

The fixed source/context endpoint is *usually* `ctx.cursor`, but planning must not
hardcode "the cursor asks." Define a default source/context and allow non-cursor
sources in scope:

```text
cursor source:     current block needs actor/location/destination/action provider
container source:  scene/hub admits global commands or schedule interrupts
actor source:      NPC seeks a target or projects an affordance into the scene
asset source:      sword affords draw/use/hone/wield
guide source:      inner voice affords interjection or choice pressure
world source:      restart/save/help commands afford globally
```

### Worked example — the "start over" command

Restart is the clean discriminator. It is **not** a dependency of every node, and
**not** a fanout owned by every node. It is a **provider-owned latent affordance**:

```text
RestartCommand concept:
    fixed provider = RestartCommand
    open endpoint  = any source admitting global commands
    requirement    = source accepts global-command affordances
    provider state = latent (offers itself without being attached to every node)
    projection     = traversable / system Action
    availability   = not inside an atomic / no-interrupt sequence
```

Atomic sequences do not need to know how restart works. They only **decline a
class of affordances**. That is the elegance the model buys.

---

## Planning as binding open links

Affordances are gathered/attached **before** dependency satisfaction, but
projection comes **later**. The subtlety: *attach* does not mean *project* — it
means "register candidate open links available in this context," which dependency
resolution can then consume before invoking heavier provisioners.

```text
1. Gather scoped namespace.
2. Attach existing affordances from scoped/materialized concepts (candidates, not Actions).
3. Use those attached affordances as first-class candidate providers for dependencies.
4. Resolve remaining dependencies through normal provisioning.
5. Optionally search latent/provisionable affordance providers (policy-gated; do not flood menus).
6. Apply fanout rules / dynamic link generation.
7. Rank, bind, project — then evaluate availability.
```

This yields a principled cost hierarchy and ranking rule:

```text
cheapest:   already-bound static relationship
cheap:      existing scoped affordance matches dependency
moderate:   existing findable materialized provider
higher:     latent token/template provider
highest:    update-clone / generated episode / forced provision
```

> **Ranking rule:** prefer the closest already-materialized compatible affordance
> before provisioning a new provider — i.e. sort by scope distance, then
> materialization cost, then specificity, then policy/priority.

### Reference algorithm (illustrative, not a build target)

```python
def plan_frontier(ctx):
    cursor = ctx.cursor
    ns = ctx.get_ns(cursor)

    # 0. Explicit open links already attached to cursor/context.
    dependencies = list(open_dependencies_from(cursor, ns))
    fanout_rules = list(fanout_rules_from(cursor, ns))

    # 1. Provider-owned affordance links from scoped concepts.
    #    These do not project yet; they become candidate relationships.
    existing_affordances = []
    for concept in scoped_concepts(ns):
        existing_affordances.extend(
            affordance_links_offered_by(concept, source=cursor, ctx=ctx, ns=ns)
        )

    # 2. Attach/match affordances immediately compatible with cursor/context.
    attached_affordances = [
        aff for aff in existing_affordances
        if source_requirements_can_bind(aff, cursor, ctx, ns)
        and source_admits_affordance(cursor, aff, ctx, ns)
    ]

    # 3. Satisfy explicit dependencies, preferring already-attached affordances.
    for dep in dependencies:
        if dep.provider:
            validate_or_refresh(dep, ctx, ns)
            continue
        candidates = []
        candidates += affordances_satisfying(dep, attached_affordances)
        candidates += existing_materialized_providers(dep.requirement, ctx, ns)
        candidates += latent_provisionable_providers(dep.requirement, ctx, ns)
        bind_best(dep, rank(candidates,
                            by=["scope_distance", "materialization_cost", "specificity"]))

    # 4. Dynamic links from fanout rules (receiver-owned enumeration).
    for rule in fanout_rules:
        for req in generate_requirements(rule, cursor, ctx, ns):
            candidates = existing_materialized_providers(req, ctx, ns)
            candidates += latent_provisionable_providers(req, ctx, ns)
            bind_or_project_many(rule, req, rank(candidates))

    # 5. Latent/provisionable affordance providers, only if policy allows
    #    (more expensive; should not flood menus by default).
    for offer in latent_affordance_offers(cursor, ctx, ns):
        if source_admits_affordance(cursor, offer.affordance, ctx, ns):
            attach_or_project(offer)

    # 6. Project bound traversable links as Actions; conceptual links as ns/journal/effects.
    project_bound_links(ctx, ns)

    # 7. Use-time filters: availability, historical suppression, disclosure.
    apply_live_availability_and_disclosure_policy(ctx, ns)
```

---

## The conceptual base object (do NOT build yet)

The clean mental-model base is an `OpenLink`; this is *not* an immediate refactor.
The existing `Dependency`, `Affordance`, and `Fanout` may already cover enough
without a new base class. Recorded only to anchor the vocabulary:

```python
class OpenLink:
    fixed_endpoint_id: UUID
    open_requirement: Requirement
    direction: LinkDirection           # DEPENDENCY or AFFORDANCE
    explicitness: LinkExplicitness     # STATIC or DYNAMIC
    cardinality: Cardinality           # ONE or MANY
    provider_state_policy: ProviderStatePolicy  # EXISTING, LATENT, BOTH
    predicates: list[Predicate]
    availability: list[Predicate]
    projection_hint: ProjectionHint | None
```

---

## Convergence debt (legible, not yet paid)

Choice was implemented first-class, with `Dependency`/`Affordance` generalized
afterward. So some code carries machinery the open-link ontology would express as
a matrix coordinate:

- `Action` carries a bolted-on `destination` `Dependency` and preview path
  (`_destination_dependency`, `_preview_destination_viability` in
  `story/system_handlers.py`). Clean model: `Action ≅ Dependency[TraversableNode]`
  with a projection handler; a static choice is the existing-provider default.
- **MenuBlock** projects through real `Affordance` edges
  (`project_menu_affordances`), but **the sandbox** does not use `Affordance` /
  `Fanout` at all — it hand-builds `Action`s in ~10 bespoke `@on_provision`
  handlers with a parallel `source="sandbox_*"` vocabulary.
- Inside the sandbox, interaction-bearing handlers route through the shared
  `_project_sandbox_interaction`, while the built-in verb handlers (take/drop,
  open/close, switch on/off) hand-roll `Action(...)`. Two vocabularies, one shape.
- Scheduled events already flow through `_project_sandbox_interaction` (via
  `event.as_interaction()`), proving the unification is half-built — but the
  remaining scheduled-event families retain sandbox-specific projection. Shared
  Actor-owned Scene offers now use the same path for sandbox and ordinary Blocks.
- Location-sponsored interactions now lower to the shared scoped Action offer
  path. The fixture, asset, mob and scheduled-event families retain their
  existing projectors until their own migrations.

### Near-term direction and the audit-first guard

The initial audit cautioned against migrating sandbox/location interactions through
namespace alone. A location interaction might be (1) an explicit static dependency, (2) a
provider-owned affordance, (3) receiver-owned fanout, or (4) authoring sugar that
compiles into one of those. If an agent picks the wrong interpretation it will
tidy code while hardening the *wrong* ontology.

The audit table below records the mechanisms and these columns:

```text
Mechanism
Current code path
Fixed endpoint
Open endpoint / Requirement
Direction (dependency | affordance)
Explicitness (static | dynamic)
Provider state (existing | latent)
Destination kind (concept | episode)
Cardinality (one | many)
Availability predicates
Projection target
Current duplication / drift
Suggested convergence path
```

Only then converge opportunistically: route new and touched code through one
interaction-contribution/projector path (scheduled events, actor/mob, asset,
fixture, and wait/default interactions), and
mark the remaining bespoke action builders as convergence debt — **not** a sweeping
refactor.

The framing question for any new mechanic:

> **"Which row of the planning matrix is this?"** — not "what new interaction /
> event / action mechanism do we need?"

### The audit table (filled)

One row per dynamic-projection mechanism, verified against the code as of
v2.2. Columns are the guard's list above verbatim, plus three implementation
columns the guard deliberately omitted (`Source concept`, `Cleanup owner`,
`Existing tags / hints`), and with `Availability predicates` split into
**admission/binding predicates** (projection-time — "can this relationship be
formed?") and **live availability predicates** (use-time — including a retained
scheduled event's schedule gate), per "Availability is after binding" above.

This is classification, not a refactor plan. One logical table, split into two
physical halves for readability; same rows, same order.

**Part 1 — planning-matrix coordinates**

| Mechanism | Current code path | Source concept | Fixed endpoint | Open endpoint / Requirement | Direction (dependency \| affordance) | Explicitness (static \| dynamic) | Provider state (existing \| latent) | Destination kind (concept \| episode) | Cardinality (one \| many) |
|---|---|---|---|---|---|---|---|---|---|
| `Action` destination dependency | `_destination_dependency` / `_preview_destination_viability` (`story/system_handlers.py`); created by `fabula/materializer.py` (`Dependency(label="destination")`); resolved at selection (`vm/runtime/ledger.py`) | Authored choice with unresolved successor ref | The `Action` edge (requester) | Traversable destination node; `hard_requirement=True`, ref/path-shaped | dependency | static | existing or latent (episode-latent; JIT-provision on selection) | episode | one |
| Menu fanout | `Fanout` wired by materializer (`_wire_menu_fanout_for_block`); `Resolver.resolve_fanout` → dynamic `Affordance` edges; `project_menu_affordances` (`story/system_handlers.py`) | `MenuBlock.menu_items` selector rule | Menu block (receiver) | Each node matching the fanout requirement (e.g. `has_tags`) | receiver-owned fanout (dependency-stance enumeration) | dynamic | existing (latent menu targets deferred; see HUB_FANOUT.md) | episode | many |
| Sandbox location exits / movement | `declare_sandbox_exits` and `declare_sandbox_map_travel` → `reconcile_local_offers` → shared scoped Action reconciliation (`mechanics/sandbox/handlers.py`) | `SandboxLocation.links` authoring data | Location (sponsor) | Neighboring location by ref (`_resolve_location_ref`); message exits self-loop | affordance | dynamic | existing (unresolvable refs skipped, never provisioned) | episode | many |
| Sandbox sponsored interactions (fixture / asset / mob) | `_project_sandbox_interaction` via `_project_fixture_interactions`, `_project_asset_interactions`, mob loop in `project_sandbox_mob_actions` (same file) | `SandboxInteraction` authoring sugar on a scoped sponsor | Sponsoring concept (fixture / asset / mob) | Interaction target (`"current"` self-loop or resolved traversable ref) | affordance | dynamic | existing | episode | many |
| Sandbox built-in verbs (take/drop, open/close, switch, lock/unlock) | Hand-rolled `Action(...)` in `project_sandbox_asset_actions` (+ asset/container helpers, `_project_mob_asset_actions`), `project_sandbox_unlocks`, `project_sandbox_fixture_actions` | Trait/facet declarations (portable, switchable, container, lockable, openable) | Sponsoring asset / fixture / mob, via the location | None materially — self-loop on location; the verb is admitted by facet state | affordance | dynamic | existing | episode (self-loop; the work happens in effects) | many |
| Sandbox scheduled events | `_scheduled_event_contributions` → `project_sandbox_scheduled_events` → `event.as_interaction()` → `_project_sandbox_interaction` | `ScheduledEvent` on scope / location / fixture / mob / asset (incl. carried) | Sponsoring concept | Event target node; requirement = schedule + presence match | affordance | dynamic | existing sponsors | episode | many |
| Sandbox wait / time | `declare_sandbox_wait` and shared scoped Action reconciliation; time advance via `advance_sandbox_time_on_action` + tick pipeline | Scope/location wait policy (`wait_enabled` / `wait_text` / `wait_turn_delta`) | Location (scope policy) | None — self-loop | affordance | dynamic | existing | episode (self-loop; time cost in payload) | one |
| Game self-loop moves | `project_game_moves` from `provision_game_moves` (`mechanics/games/handlers.py`); re-projected after UPDATE in `process_game_move` | `HasGame` handler `get_provisioned_moves` | Game block (self) | None — self-loop per move; requirement = game READY | self-fanout (provider-fixed offer to itself) | dynamic | existing | episode (self-loop) | many |
| ~~Adventure movement hazards~~ (now exit `availability` + `blockers` in `script.yaml`; see the movement row) | — | — | — | — | — | — | — | — | — |
| Adventure magic words | Anchor loop in `project_adventure_world_actions` (same file) | `AdventureMagicAnchor` — latent command sponsored by location | Location | Anchor target location | affordance | dynamic | existing (the offer is discovery-gated, not provisioned) | episode | many |
| Adventure treasure deposit / scoring | Deposit loop in `project_adventure_world_actions` + `apply_adventure_world_action` (UPDATE, same file) | Deposit-site flag × carried treasure-trait assets | Location (deposit site) | None — self-loop; transfer + accounting happen in UPDATE | affordance | dynamic | existing | episode (self-loop) | many |
| Incremental / cycle moves | `project_sandbox_incremental_game_moves` (+ UPDATE handler, tick observer) (`mechanics/sandbox/incremental.py`) | Hosted `HasGame[IncrementalGame]` under sandbox scope | Location (host discovered via scope) | None — self-loop per move; requirement = host READY, non-terminal | affordance (host offers moves through the location) | dynamic | existing | episode (self-loop) | many |
| Story-info / `InfoAffordance` — **ADJACENT, not a convergence candidate** | Service dispatch folds `presentation_dispatch` + world/runtime authorities; routed via `/story/info` | Info channels discovered from the endpoint | Current cursor / ledger | n/a — exact flat channel selection, no graph edge | affordance-like disclosure surface | dynamic | existing | concept (`ProjectedState` sections; never traversed) | many |

**Part 2 — lifecycle, ownership, and drift** (same rows)

| Mechanism | Admission/binding predicates (projection-time) | Live availability predicates (use-time) | Projection target | Cleanup owner | Existing tags / hints | Current duplication / drift | Suggested convergence path |
|---|---|---|---|---|---|---|---|
| `Action` destination dependency | None — durable authored edge; resolution is triggered by selection | Viability preview drives `available` + blockers (`missing_successor`, `missing_dependency`, guard) | The authored `Action` itself (availability annotation, not a new edge) | n/a — durable; satisfied in place, never regenerated | No tags; the `Dependency` is labeled `destination` | Choice predates the open-link model: `Action ≅ Dependency[TraversableNode]` with a bolted-on preview path | None now; the clean model is documented above |
| Menu fanout | Fanout requirement match at resolve; `auto_provision`; not `frozen_shape` | None added (standard `Action` availability) | Ordinary `Action` per bound provider; empty explicit text, public `fallback_text`; destination suggestion realized at display (#558) | `MenuBlock.project_menu_actions` find/keep/retire (one projector for eager prelink and planning) — Action uid `instance_uid(menu, affordance)`; intermediate `Affordance`s reconciled per fanout by `Resolver._reconcile_fanout_affordances`, uid `instance_uid(fanout, provider)`, family found by the `fanout:<uid>` tag | `{dynamic, fanout, menu}` and the item-D `source=menu_fanout` lifecycle token | Only consumer of real `Fanout` machinery; provenance-poor next to sandbox | Reference path; text ownership shared with scheduled offers at Story's render chokepoint |
| Sandbox location exits / movement | Link authored; target ref resolves; no manual duplicate edge; `auto_provision`; not frozen | Exit `availability` (route guards, with authored `blockers`) plus `sandbox_fixture_open(through)` for through-exits | Ordinary movement `Action`; message exits as self-loops | Retained receiver-local offers, one per exit or claimed map region (`sandbox_exit` / `sandbox_map` offer families); unchanged declarations keep their Action, changed ones replace it, dropped ones withdraw | Tags `{dynamic, sandbox, movement}`; rich hints via `_sandbox_contribution_hints` (source=`sandbox_link`, contribution, scope, source_label, source_kind, direction, raw_direction, target, through) | The doc's convergence candidate, yet does **not** wear `fanout`; lifecycle provenance rides in `ui_hints` (a presentation channel) | Shared interaction-donor surface when touched; protect IF direction labels (projection difference) |
| Sandbox sponsored interactions (fixture / asset / mob) | Sponsor in scope and visible (darkness suppressions via projection state); target resolves; `once` ⇒ target not yet visited | `interaction.availability` predicates on the edge | Ordinary `Action`; `trigger_phase` from activation; `return_phase=PLANNING` when `return_to_location` | Per-kind `_clear_dynamic_sandbox_actions` (`fixture` / `asset` / `mob`) | `{dynamic, sandbox, interaction, interaction:<label>, <kind>}` + six-field hints (source, contribution, scope, source_label, source_kind, interaction) + target, possession, … | Parallel `source="sandbox_*"` vocabulary; no `Affordance`/`Fanout` use | Primary candidate for the single interaction-donating provider protocol |
| Sandbox built-in verbs (take/drop, open/close, switch, lock/unlock) | Facet/trait gates (portable, switchable, container, lockable, openable) + visibility/holder state | Helper predicates (`sandbox_fixture_can_unlock`, `sandbox_mob_can_receive_asset`, `sandbox_asset_container_can_receive`, …) | Self-loop `Action`s; mutation via effect exprs (`sandbox_take_asset`, `_s.unlock_fixture`, …) + `journal_text` | Per-kind `_clear_dynamic_sandbox_actions` (`asset`, `unlock`, `lock`, `fixture`, `mob`) | `{dynamic, sandbox, <kind>, <verb>…}` + full hints (verb, asset, target, key) | Two vocabularies in one module: sponsored interactions route through `_project_sandbox_interaction`, verbs hand-roll `Action(...)` | Characterize against `SandboxInteraction`; keep lowering into traits/facets; sandbox vocabulary stays out of VM/Core |
| Sandbox scheduled events | Location/scope declarations bind one durable ordinary `Action` per receiving location and sponsor/declaration identity; fixture, mob, and asset contributions remain provision-time | Schedule, required actors/location, authored interaction predicates, disclosure, and once-after-target-visit | Ordinary `Action` via `_project_sandbox_interaction` (contribution `event`) | Retained location/scope bindings prune only removed declarations; `_clear_dynamic_sandbox_actions(action_kind="event")` refreshes ephemeral sponsors | `{dynamic, sandbox, interaction, interaction:<label>, event}` + sponsor hints + event label | Static direct binding avoids catalog re-gather during eligibility | Keep current direct static binding narrow. EAGER/frozen pre-establishment and mobile-sponsor reconciliation are deferred slices. |
| Sandbox wait / time | `_nearest_wait_enabled` (location overrides scope); `auto_provision`; not frozen | None | One self-loop `Action`; `sandbox_time_cost` payload | `_clear_dynamic_sandbox_actions(action_kind="wait")` | `{dynamic, sandbox, wait}` + hints (source=`sandbox_wait`, source_kind=`scope`) | None beyond being one of the nine parallel clear callers | Fold into shared donor surface when touched |
| Game self-loop moves | `game.phase == READY`; accepted-entry UPDATE initializes a pending game, then re-projects after relevant mutation | None | Self-loop `Action` per move; handler-default wording from `get_move_label` (currently stored in `text`), unchanged label; payload `{"move": …}`; typed `accepts` | `project_game_moves` find/keep/retire — uid `instance_uid(host, move)`, cursor `edges_out` + `{dynamic, fanout, game}` | Tags only `{dynamic, fanout, game}`; **no** `ui_hints` | **Recorded, not fixed:** wears `fanout` without touching `Resolver.resolve_fanout`; the game-logic-derived fan-out shape is broader than resolver `Fanout` | Keep as self-fanout; minimal attribution post-table; do not route through provision fanout |
| ~~Adventure movement hazards~~ | Superseded: the hazard is a live route guard on the retained `up` exit, so it gates instead of rewriting | — | — | — | — | Resolved the two-family cleanup overlap | — |
| Adventure magic words | `requires_discovery` ⇒ word known (scope locals) | None | Command-like `Action` ("Say XYZZY") to the target location | `_clear_adventure_actions` (`{dynamic, sandbox, adventure}`) | `{dynamic, sandbox, adventure, magic_word}` + world-authority hints + word | World-rolled action builder (intentional world authority) | Latent command affordance; revisit when parser affordance bands need the same shape |
| Adventure treasure deposit / scoring | Deposit site ∧ treasure held ∧ not yet deposited | None | Self-loop deposit `Action`; UPDATE applies asset transfer + score in scope locals | `_clear_adventure_actions` (`{dynamic, sandbox, adventure}`) | `{dynamic, sandbox, adventure, deposit_treasure}` + world-authority hints + asset | Transaction + accounting bundled in world code (deliberate demo policy) | Leave as demo policy; data-drive "transfer ⇒ accounting effect" only if repeated |
| Incremental / cycle moves | Hosted game discovered via scope; READY ∧ non-terminal | None | Self-loop `Action` per move; zero-duration allocation vs end-cycle time cost; cycles resolve via tick observer | Own `_clear_incremental_actions` — `{dynamic, sandbox, incremental}` (a tenth sandbox-side kind with its own helper) | Tags + hand-built hints (source=`sandbox_incremental_game`, contribution=`resource_allocation`, source_label, source_kind=`game`, move, target) — bypasses `_sandbox_contribution_hints`, so no `scope` field | Fourth copy of the clear-helper stanza; near-duplicate hint vocabulary | Fold into per-kind clear + shared hints helper when touched |
| Story-info / `InfoAffordance` — **ADJACENT** | Handler registration; channels discovered through `/story/info` | Advisory `InfoState` availability/dirty channels (client cache hints, not authority) | `ProjectedState.channels` catalog + selected sections via `/story/info` | n/a — recomputed per request; no graph residue | Typed DTO fields (`channel_id`, label, shortcuts), not edge tags | None — deliberately separate surface: info disclosure authority ≠ choice mutation authority | **None** — adjacent projection surface, explicitly not a convergence candidate |

#### Cleanup ownership is a compound key (and where it bends)

Every projector family removes its own stale actions by the same convention:
scope to the source node's `edges_out`, then match a discriminator tag set.
The discriminators in play:

- `{dynamic, fanout, menu}` — `story/system_handlers.py`
- `{dynamic, fanout, game}` — `mechanics/games/handlers.py`
- `{dynamic, sandbox, <action_kind>}` — `mechanics/sandbox/handlers.py`,
  per-kind callers: `asset`, `unlock`, `lock`, `fixture`, `mob`, `location`,
  `event` (`movement` and `wait` are retained offers and are never swept)
- `{dynamic, sandbox, incremental}` — `mechanics/sandbox/incremental.py`, own
  helper
- `{dynamic, sandbox, adventure}` — world-owned
  (`adventure_sandbox_slice/domain.py`), own helper

The families intentionally share tags (every discriminator contains `dynamic`;
menu and game also share `fanout`), so the safety property is **not** set
disjointness — it is **mutual non-subsumption**: no family's discriminator is a
subset of another's, so no family's cleanup sweep automatically claims another
family's actions. Non-subsumed by construction, unguarded by contract — except
where noted. The pairwise non-subsumption of the engine-owned discriminators,
and the exactly-one-family property of generated actions (observed for every
engine-owned family), are pinned by an invariant test in
`engine/tests/mechanics/test_sandbox_architecture.py`; the table rows above are
the classification it executes.

#### Lifecycle metadata vs presentation hints in `ui_hints` (synthesis item D)

The "Existing tags / hints" column shows the sandbox families carry a rich field
set inside `ui_hints`. Those fields are not all the same *kind* of thing.
Classifying them against "who generated this edge / who owns its cleanup?"
(**lifecycle**) vs "how should a renderer display it?" (**presentation**):

| `ui_hints` field | Emitted by | Classification |
|---|---|---|
| `source` (`sandbox_fixture`, `sandbox_link`, …) | base (`_sandbox_contribution_hints`) | **Lifecycle** — names the projecting family; the cleanup-owner answer |
| `scope` | base | **Lifecycle** — which scope sponsors/owns the edge |
| `source_label` (`altar`, `guide`, …) | base (optional) | **Lifecycle** — which concept instance generated it (a renderer *may* echo it) |
| `interaction` / `verb` / `asset` / `key` / `target` / `through` / `mob` / `fixture` / `move` / `word` / `hazard_outcome` / `possession` | per-call extras | **Lifecycle** — identifies the source coordinate this edge was projected from |
| `contribution` (`movement`, `event`, `resource_allocation`, …) | base | **Conflated** — reads as the projection reason (lifecycle) yet Reviewer 3 marks it advisory display |
| `source_kind` (`fixture`, `mob`, `scope`, `world_authority`, …) | base (optional) | **Conflated** — advisory display per Reviewer 3, yet also encodes the sponsor's lifecycle kind |
| `direction` / `raw_direction` | link extras | **Presentation** — IF compass labels; a protected projection difference, display-only |

**The core tension:** the unambiguously-lifecycle fields `source` and `scope`
ride inside `ui_hints`, whose model docstring (`UIHints`,
`tangl.presentation.intent`) declares it *"Advisory renderer hints for choices"* — a
**presentation channel**. Cleanup ownership is lifecycle and should not hide in a
presentation channel. Menu and game projectors, by contrast, historically
carried *no* `ui_hints` at all; their only attribution was the discriminator tag
set (the compound-key cleanup contract above).

**Minimal pass (item D, this iteration):** rather than build the proper
separation, the menu and game projectors gain the single unambiguously-lifecycle
token — `source` — in the **same `ui_hints` channel** sandbox already uses, so
all three families are equally cleanup-explainable
(`{"source": "menu_fanout"}`, `{"source": "game_self_loop"}`). One token,
additive, ignorable by existing consumers; tags are untouched, so the
compound-key contract and its exactly-one-family invariant are unaffected. The
characterization tests in `test_projection_characterization.py` pin the new
shape.

**Deferred convergence debt (do *not* build here):** proper separation would
thread a dedicated lifecycle/provenance channel through `Action` +
`ChoiceFragment` + the wire DTO, distinct from `UIHints`. That is the
"general provenance/receipt shape for phase outputs" promotion candidate already
named in [`engine/src/tangl/mechanics/sandbox/SANDBOX_DESIGN.md`](../../api/mechanics/sandbox/SANDBOX_DESIGN.md)
("General Contribution Pattern"), gated on a second non-sandbox consumer — not
on this pass. The `source_kind` / `contribution` conflation and the game
`fanout`-tag drift are likewise *recorded, not fixed* here; each needs its own
approved migration that updates this table and the matching characterization
test together.

### Eager-world inheritances

The engine was built eager-first: every declaration applied once, at its own
site, at setup. That collapses the four identity relations of
[philosophy thesis 8](../story/philosophy.md) (definition, declaration,
instance, instance child) onto the declaration tree, and the code took
shortcuts that hold only there. The rows below name each shortcut once, so it
can be retired on its own. Each has a witness that applies one template twice
in one lazy world (one lair template, a lair near each town). A witness is a
strict xfail until its row is paid. Delete the row and the marker in the same
PR.

| Assumption | Sites | Witness | Replaced by |
| --- | --- | --- | --- |
| 4. Clear and recreate, not find and reuse | ~~fan-out affordances and menu actions~~ (find and reuse since #788: `instance_uid(fanout, provider)` and `instance_uid(menu, affordance)`); `_clear_dynamic_sandbox_actions` for asset, lock, fixture and mob; ~~movement and map travel~~ (retained offers since #236's map slice) (`mechanics/sandbox/handlers.py`); `_clear_incremental_actions` (`mechanics/sandbox/incremental.py`); ~~game moves~~ (find and reuse since the #741 game-move slice: `project_game_moves`, uid `instance_uid(host, move)`); underneath, `_next_provision_uid` mints sequence ids, not derived ones | `mechanics/test_projection_characterization.py::test_replanning_unchanged_inputs_keeps_instance_ids` (one case per family) | **Instance**: the retain key above (declaration occurrence, receiving site, construction inputs) becomes the uid, so re-planning unchanged inputs finds and keeps its edges. Flip the family's reprojection characterization test, which pins fresh uids today, in the same PR. |

#### Instance-relative identity (rows 1–3: witnesses pass, families not fully retired)

The three characterized witnesses for rows 1–3 pass under one rule. The
assumption families they sample are not fully retired: the residual sites are
listed at the end of this section.

- **Address.** A runtime node made from declaration `D` has id
  `instance_uid(S, D)` = `uuid5(S, D)`, where `S` is its site. For a declared
  node the site is the instance it lives in: the live instance of `D`'s
  declared parent, or the graph itself for a top-level declaration. EAGER and
  LAZY therefore give a declared node the same id relative to its graph.
- **Receivers (#798).** A template is an affordance for the provisioner:
  a scope says where it may come into existence, and a predicate says under
  which conditions. It has two gates for "where", in two spaces.
  `admission_scope` works in declaration space: it can range over things that
  do not exist yet, such as other templates, concepts, and anything off the
  episodic process. Today it is a path glob derived from the declaration, a
  bootstrap. An authored `receiver` works in the live graph, as an affordance
  does. It is `Selector` criteria over the requester and its ancestors
  (`receiver: {has_tags: [town]}`, one lair per town). The nearest match
  receives the instance, which lives at `instance_uid(receiver, D)` and
  records `receiver_id`. A template, or a member of one, is offered only
  where its instance already encloses the requester or a receiver is found,
  so an authored reference from elsewhere is a dangling destination at story
  start. A template with a receiver has no instance at its
  declared site, so the eager factory skips it, and EAGER prelink makes one
  for each receiver it reaches. Provisioning makes the instance inside the
  step that asks for it, so that step's delta holds it: rollback removes it
  and replay rebuilds it at the same id, with no ledger machinery.
- **Address first.** The address is computed before anything is built: build
  the chain to the site, look the address up, and construct only on a miss,
  with the final uid supplied from the outset (`Resolver._provide_at_site`,
  the structural chain, `_ensure_runtime_container_entry`, and the eager
  factory). The story materialize hook receives that uid. A found child costs
  no construction, no allocation and no materialized callback.
  Post-materialization runs only when something was created, not because the
  selected offer was a CREATE.
- **Scope.** `in_scope(item, scope)` (`core/graph.py`) is the visibility rule.
  Seen from `scope`, an item is hidden if it or one of its ancestors was made
  from the same declaration as a nearer instance around `scope`. Lookup
  resolves inside the nearest enclosing instance first, then outwards. A node
  that no enclosing declaration covers (Aria's conversation) is shared by every
  site. The scope is the requester's derived context cursor. A destination
  readied before the reader arrives is scoped to the action's block, not to the
  reader. `in_scope` only filters. Among candidates visible from outside both
  instances it ranks nothing, so a bare `lair` seen from a town is still
  ambiguous between applications. An instance with a receiver, seen from
  outside every instance of its declaration, is visible only where its
  receiver is the nearest one around the scope. The north town never sees the
  south town's lair, and a town nested in a receiving scene gets its own.
- **Persistence.** A declared child needs nothing new: `templ_id`, uid and
  membership are enough, and a reopened story finds children by the same
  arithmetic. A received instance also persists `receiver_id` (#798). Its
  visibility after reopening needs that committed id and the receiver
  criteria read from the graph factory's templates. Saved
  stories from before this change carry allocator ids and are not migrated. Run
  the Cedar and CWGB fresh-story suites before advancing their pins.

#### Generated edges: one address rule (#788)

Everything an instance generates lives at `instance_uid(owner, key)`, the same
arithmetic as declared children. The key is whatever defines the element: the
declaration for a declared child, the provider for a fan-out binding
(`instance_uid(fanout, provider)`), the binding for a menu choice
(`instance_uid(menu, affordance)`), the serialized move for a game move
(`game_move:<move>`), and the family-scoped occurrence label for a
receiver-local offer (`local_offer_uid(owner, family, label)` =
`instance_uid(owner, "<family>:<label>")`, so two families reusing a label at
one receiver never alias a declaration; an authored offer is keyed by its
template, whose uid is its content). A template offered with no request
context has the root site, `target_ctx == ""`, so it is a top-level
declaration at `instance_uid(graph, template)`; only `target_ctx is None`
(an inline fallback) names no site.

**Provider identity is not binding identity.** A binding's address says which
receiver relates to which provider; it says nothing about how many providers
exist. Two hubs fanning out over one shared Aria hold two bindings,
`instance_uid(fanout_a, aria)` and `instance_uid(fanout_b, aria)`, to the one
Aria, and retiring hub A's binding leaves Aria, her state, and hub B's binding
as they were. A per-receiver *application* (a lair near each town) is the
other case: two provider instances, each at its own declared address, each
bound once. Fan-out never instantiates a provider per receiver to get distinct
bindings; the binding address already distinguishes them.

**Re-planning is a no-op when nothing changed.** A staying binding's provider
is fixed by its address, so it is not relinked. Its terms are refreshed only
when the fan-out's requirement (less its resolution record) differs, and then
in place.

Compared on key, live terms, replacement, retirement and frozen policy, the
families differ only in what they enumerate and construct. With the key
derived, the shared operation reduces to: compute the wanted addresses, retire
held members of the family not among them, `graph.get` each address and build
only on a miss, then refresh terms. That is three lines per family, so no
helper was extracted. Retirement and frozen policy stay per family: scoped
offers withdraw (an open call can pin them); game moves refuse shape change on
a frozen story; fan-out and menu skip re-planning on a frozen story, and the
eager prelink runs the same menu projector once. Fan-out acceptance no longer
reuses providers by `templ_hash` or path: an at-site CREATE finds its child at
its address (`_provide_at_site`), and an EXISTING offer is the provider.

Not converged: `project_scoped_action_offers` still keys executable Actions by
the `offer_id` field and allocates their uids. Declaration addressing is
settled above; what remains is narrower: a key under which a pinned, retired
Action can coexist with its replacement at one receiver. That residual is
tracked under #788/#741, not as a reopening of #255's invocation contract.

**Four axes, kept apart.** *Admission*: can this template satisfy the
request (declaration space)? *Receiver and address*: how many instances, and
which identity? *Committed binding*: what facts were settled when it was
realized? *Access*: who can discover or use it now (ordinary availability on
the offering Action)? Physical containment, invocation context, identity
owner and current holder are not automatically the same.

| Case | Authored as | State |
| --- | --- | --- |
| One lair per town | `receiver: {has_tags: [town]}` | witnessed: independent dens, reuse, JSON, rollback and replay |
| One lair for the story, reached from many towns | no receiver; access by each town's guarded Action | witnessed: one den, shared state, guarded access, JSON, rollback |
| One per enclosing kingdom | receiver matching the enclosing scene; the nearest match wins | witnessed in small: a town nested in a receiving scene gets its own |
| One global lair, bound to the town that first discovers it | graph address; discovery is a settled binding, not identity | future: construction-input/binding case; a later request must not relocate it |
| Jane's red outfit | receiver supplied by the requirement | future (below) |

Receiver criteria are live policy: they are read from the graph factory's
templates on each lookup, so retagging a town changes which lair it sees.
Only `receiver_id` is committed, and a received instance whose template the
factory does not hold fails loudly. Preview and construction use the same
requester (`_scope`: the cursor, or an edge's source), so an offer is not
advertised that construction would refuse. Malformed `receiver` criteria are
compile errors.

**Deferred (authored applications beyond a receiver):**

- *Receiver is not containment.* `find_receiver` walks containment, and a
  received lair is not inside its town. From inside north's lair, a reference
  to a town-local provider is not resolved through the receiver. Whether
  receiver provenance should contribute to lookup, beyond addressing and
  admission, waits for a witness that needs it.

- *Recursive applications.* A template applied inside its own instance (a
  lair within a lair) puts one declaration twice in a candidate's ancestry.
  `in_scope` compares every occurrence with the requester's nearest one, so it
  would hide even the correct inner child. Which occurrence governs belongs to
  authored application semantics, and the implementation does not settle it.
- *Receivers supplied by the requirement.* A template's scope is necessary
  (where it may ever apply); the requirement that pulls it in is sufficient.
  Jane in book 1 needs a red outfit, a global outfit template satisfies it,
  and Jane receives it through the dependency, not through the outfit's
  scope. The same rule gives it `instance_uid(jane, outfit)`, with the
  dependency's source as the default receiver. It is not wired: creations
  away from a site (roles, assets, fan-out) still take allocator ids, which
  meets row 4 and #788. Declaration-space admission is the backstop when
  neither side exists yet.
- *Existence inputs from the predicate.* "One lair per dragon" would key the
  instance on what the template's predicate binds, not only on its receiver.
  No world needs it yet.
- *EAGER prelink is one pass.* Prelink makes each town's lair and mouth, but
  dependencies of nodes it creates are not prelinked in the same pass, so the
  den is still made in play. The claim is address equivalence, not full
  eager expansion.

**Residual single-instance sites, with no witness yet:**

- `_TemplateIndex.resolve_materialized_node`: an edge declared inside a
  template that is applied twice.
- `World._entry_nodes_for_templates`: entry selection.
- EAGER scene-owner resolution in `_run_topology_passes`.
- A lair placed off its declaration path, inside a town scene, still cannot
  provision its den, because the path walk starts at top level.

Notes from the audit:

- Since #798 the witnesses make both lairs by ordinary choices from a lair
  template that names its receiver, not by hand. Each witness has an unmarked
  one-lair control running the same harness.
- Each mechanism was checked by sabotage. Making `_parent_for_chain_plan` pick
  the receiving lair passes witness 1. Witness 2 passes only when all three
  path lookups (wiring, `FindProvisioner`, `_existing_target_provider`) are
  instance-aware; fixing any one alone is not enough. Behind the path lookup,
  `_find_runtime_entity` falls back to row 3's lookup by `templ_id`.
- Single-parent `HierarchicalGroup` membership is not itself a lazy defect
  since #736. A declaration is its place and an instance sits in one scope. The
  defect was using a declaration's parent to find an instance's parent, which
  is row 1.
- A lair placed inside a town scene, off its declaration path, cannot
  provision its den. The offer is admitted; the parent lookup from the top-level
  path fails, so this is row 1 and has no separate witness.
- `ScopedActionOffer.action_template` still embeds a runtime copy of a template
  (`story/scoped_offers.py`). That breaks the one-definition rule, not
  many-instance worlds, so it has no witness here.

---

## Future Extensions (seams, not commitments)

- **Content / commentary affordances.** A provider-fixed open link whose bound
  endpoint contributes journal material without traversal (concept-binding).
- **Challenge-modifier affordances.** A provider that influences a dice/check;
  projection writes a modifier into the resolution context.
- **Inner-guide providers (Disco-style).** Omni-present, player-scoped concepts that
  attach as provider-fixed open links in the player's scope; handlers decide the
  contribution (journal fragments, choice pressure, challenge modifiers, forced
  interruptions). Their discovery and contribution policy remain design work.

---

## Naming note

First drafted as `AFFORDANCE_MODEL.md`. After the open-link correction,
"affordance" is only the provider-fixed *direction* of the primitive, so a name
like `OPEN_LINKS_AND_PLANNING.md` / `OPEN_EDGES_AND_PLANNING.md` /
`REQUIREMENT_EDGES.md` is more accurate. Filename retained for now to keep the
issue #255 / CodeRabbit references stable; rename is a pending decision.

---

## Done-state for this model

- The open requirement-bearing link is the planning primitive
  (`fixed endpoint + Requirement(open endpoint) + policy`); an open endpoint is the
  basic unit of work in the provisioner, not an illegal state to normalize away.
- `Dependency` and `Affordance` are one object with opposite fixed endpoints
  (addressed vs broadcast); duals at the matching surface but distinct in
  obligation/failure. `Fanout` is a cardinality/rule-generation mode, not a third form.
- The planning matrix (origin, direction, provider state, target kind, use state,
  cardinality, arbitration) gives every mechanism a coordinate.
- Provider state existing-vs-latent is the architectural hinge; bound links hold a
  reference or a provision plan; episode-latent enables choices to menu before their
  destination materializes.
- Projection = `function(link kind, bound endpoint kind, phase, predicates, context)`;
  concept-vs-episode is orthogonal to direction; affordance ≠ choice.
- Donated relationships can persist with an open receiving source; source admission
  and witnessed concept dependencies control attachment/projection, while live
  availability, history, and disclosure are use-time filters.
- Proposed Story `When` → `Time` extends ordinary dependency/provisioning to
  context-relative temporal landmarks (`now` or another provided occasion),
  independent of absolute dates, clock advancement, and discourse order.
- Sub-stories must mutate the durable owner of an enclosing relationship through
  explicit scope/binding references rather than by writing an assembled
  namespace; re-entry re-provisions, but legacy PLANNING returns do not yet
  revalidate contextual admission.
- Planning attaches cheap existing affordances first, satisfies dependencies, then
  ranks by scope distance / materialization cost / specificity / policy.
- Convergence is audit-first: classify mechanisms in the matrix before migrating
  code, then converge opportunistically. Actor-owned Scene offers now use the
  shared Story path for sandbox locations. The audit table is filled as of v2.2; cleanup
  discriminator non-subsumption and exactly-one-family ownership are pinned by
  an invariant test.
