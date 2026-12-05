# Sandbox Mechanics Design

```{storytangl-topic}
:topics: sandbox
:facets: overview, design
:relation: defines
:related: open_link, traversal, journal, games
```

**Status:** IMPLEMENTED FIRST-SPIKE; scheduled-event binding/disclosure and
destination-owned render-time choice text (#558) and type-first reference lookup
(#514) implemented +
ASPIRATIONAL DESIGN NOTE
**Scope:** `tangl.mechanics.sandbox`
**Prior art:** `docs/src/notes/SANDBOX_FANOUT_DESIGN.md`,
`scratch/mechanics/sandbox/*`

---

## Core Thesis

A StoryTangl sandbox is not a separate interaction model. It is a
chapter-like scope of scene-locations that dynamically projects ordinary
StoryTangl choices from location links, present entities, carried inventory,
actors, world time, schedules, and local rules.

Stated plainly: **sandbox is a domain client of ordinary Story/VM machinery.**
In the open-link vocabulary (`docs/src/design/planning/AFFORDANCE_MODEL.md`),
each sandbox projector is a *dynamic action projection* coordinate in the
planning matrix, riding the standard pipeline: binding/admission → projection →
live availability → submission → backend validation → mutation → journal output
(use-time availability is filtered after projection, never folded into
binding).

The generated choices are normal `Action` edges. They use normal target
availability, effects, call/return, journal fragments, choice diagnostics,
ledger history, and replay.

The current implementation covers the first-spike path: sandbox scopes,
locations, generated movement/message exits, held asset affordances, lockable
fixture affordances, visibility/darkness projection, scheduled wait/events,
basic mob projection, and a compact Adventure-style compiler fixture. Parser
matching, hybrid lazy materialization, and full legacy IF extraction remain
research or follow-up work. Discrete holder membership now references graph-owned
wallets and members; shared runtime fixtures are graph nodes nominated by UID.

Parser UI is optional. It does not create actions. It only maps user text to
the closest current choice, diagnostic choice, or no match.

### Cursor Projections

The sandbox location axis is one projection of the StoryTangl cursor, not a
new cursor model.

A single runtime cursor can be understood as projecting onto several story
manifolds at once:

- a morphology or story-arc overlay: courtship, loss, recovery, betrayal,
  Propp-like function, or other high-level template position;
- the actual traversed story graph: this concrete scene, action, edge, or
  dynamic hub;
- the current syuzhet chain: the ordered disclosure path that has carried the
  reader to the present moment;
- the sandbox geography: the current place in a linked field of adjacent
  opportunity menus.

Most of this is still implicit in v38, but it is useful vocabulary for later
work on story scale-space and higher-level templates. The same cursor may be
"in" a romance beat, "at" a tavern scene, "after" an overheard conversation in
the syuzhet, and "north of" a locked grate in the sandbox projection.

Sandbox simply makes one of those projections explicit. It treats the active
node as a location-like hub and projects movement choices to adjacent hubs:
north, east, south, west, in, out, up, down, or any other authored link. Those
links do not need intrinsic plot semantics. They are transitions from one menu
of opportunities to a neighboring menu of opportunities, while the normal graph
and story overlays continue to supply narrative meaning.

This also points toward a useful separation between truth, disclosure, and
rendering. The story graph and world state can hold what is true; the syuzhet
projection can hold what has been disclosed to this reader; the journal renderer
can decide what the current narrator is allowed to say now. A future generative
beat can walk backward through story truth, backward through reader disclosure,
up through character-arc or morphology space, and outward through sandbox
geography before choosing what to reduce to prose. How intentionality, telos,
and authorial direction constrain that choice remains a later design question,
but the cursor-projection vocabulary gives us a place to ask it.

The broader philosophy note names this as a superposition of possible stories:
the observed journal collapses part of the design space, while still-unobserved
soft truth can be re-solved around later choices. Sandbox geography is one
useful projection for that future solver because it makes nearby opportunities,
recent paths, blocked routes, and offscreen actors explicit.

### Humane Sandbox Design

Sandbox is a spatial, temporal, and social overlay on ordinary StoryTangl
choices. Its purpose is not to make the player exhaustively search a complete
map for the one active event. Its purpose is to let the story render current
opportunity as place, presence, time, inventory, weather, rules, and local
constraint.

The common failure mode is a "hunt for the event" simulator: the player clicks
through mostly empty rooms, times, or menus until a hidden predicate finally
fires. That can feel like agency, but it is often only friction. A StoryTangl
sandbox should instead shape the explorable field around the current narrative
frontier. It may prune irrelevant routes, close or elide locations where
nothing meaningful can happen, move actors toward useful intersections,
surface hints, or materialize interesting content on demand. Empty traversal is
valid only when emptiness is doing work: tension, misdirection, loneliness,
search pressure, atmosphere, or strategic uncertainty.

There is a complementary game-design exception. Random hunting can be
excellent when it is explicit, legible, and strategic: scarce turns, known or
learnable encounter tables, resource pressure, risk/reward loadouts,
probabilistic drops, speedrun routing, or optimization puzzles. In that case
the search is not accidental UI burden; it is the game. The design rule is:
exploration friction is valuable only when it is modeled, legible, and
strategically or narratively meaningful.

Repeated sandbox traversal should therefore be collapsible into
macro-affordances when the uncertainty is mechanical but the moment-by-moment
ritual is no longer interesting. "Search this room until you find something
useful," "farm this location until sunset," or "run triage for the next hour"
can consume the same resources, apply the same risks, and emit a summarized
journal/accounting result. This preserves the authoritative ledger while
respecting the reader's time.

Ritual and outcome authority are separate concerns. The backend should own the
truth of resolution: costs, risks, rolls, state changes, and journal facts. A
client may still stage ceremony around that truth: dice animation, card draw,
travel montage, progress clock, or farming digest. Ritual is useful when it
supports comprehension, suspense, agency, texture, or delight. It becomes
hostile when it is artificial friction whose removal is treated as a premium
benefit. StoryTangl should make ethical summarization easy and should not
normalize paywalling relief from intentionally induced tedium.

---

## Relationship To Existing Architecture

The current v38 architecture already has most of the sandbox substrate:

- `MenuBlock` is the dynamic hub shape.
- `Fanout` discovers providers.
- Planning-time handlers project dynamic `Action` edges.
- `ChoiceFragment` carries availability, blockers, accepted payload shape, and
  UI hints.
- `Action`/`TraversableEdge` can carry edge-local availability and effects,
  which gives generated choices their own activation conditions and mutations.
- `TraversableEdge.return_phase` supports jump-and-return interactions.
- Target-node availability expresses entry gating.
- VM container entry projection lets a sandbox hub, questline, or board-like
  scope re-enter through a remembered or conditional child without creating a
  sandbox cursor.
- Namespace gathering exposes caller, ancestor, role, setting, graph, and world
  locals to predicates and render.

The sandbox package should add reusable rules and schedule/time vocabulary, not
a second VM.

### Re-entrant Hubs And Board-like Scopes

Sandbox hubs are ordinary traversable containers that happen to project
location-centered affordances. When a hub needs to resume somewhere other than
its default source, it should use the VM's `resolve_entry(ctx)` / `enter(ctx)`
contract rather than a sandbox-specific traversal path. A town hub can resume a
tavern questline, a castle escape, or a local board-game phase by changing the
container's continuation target; the VM still follows one cursor through one
ordinary descent edge at a time.

Board-game and track interactions fit this same model. The board or track can
be a constrained sandbox-like scope whose active entry is the current phase or
space. Token positions, score, supplies, dice state, and turn counters remain
scope-local state or assets, not VM cursors. `HasGame` may wrap that scope when
the rules want a game facade, but the underlying traversal remains normal VM
container entry projection.

Dynamic sandbox affordances remain ephemeral except location- and scope-sponsored
scheduled-event bindings. Those declarations establish one durable ordinary
Action per receiving location and sponsor/declaration identity; schedule, actor,
predicate, disclosure, and once eligibility remain live availability questions.
Each retained binding carries the sponsoring node plus a declaration fingerprint
through ordinary constructor-form data. Provisioning refreshes its current list
position and rebinds it when its bound successor is missing. A repeat provision
reuses a still-live bound successor rather than resolving the declaration's target
again; new or missing bindings resolve normally. This is binding-local reuse, not
a graph-wide reference cache or topology invalidation policy. Use-time availability
uses ordinary ``Action.once`` for the successor visit check and does not re-gather
the event catalog.

Reference lookup (#514 type-first scan) retains path → identifier → scoped-identifier
precedence and stable nearest-target ordering. Its ordinary Selector predicate
checks Python ``isinstance(candidate, kind)`` before expensive ``has_path`` work;
``has_kind`` is not equivalent because tokens can delegate it to their referent.
Every lookup still sees current graph membership and hierarchy. There is no index,
cached target pool or literal-tail filter: dotted labels and custom path/matching
policies remain authoritative, including glob and platform case behavior.

Mobs, fixtures, assets, provider events, and game moves still refresh their
generated actions on each visit. This keeps the retained binding narrow without
turning general sandbox projection into a cache.

EAGER story construction establishes all scope/location scheduled offers through
``on_story_ready``, after topology and entry selection but before initial
traversal. It does not sample schedule, actor presence, authored availability, or
disclosure to decide which paths exist. Non-entry hubs are included, automatic
provisioning opt-outs are respected, and frozen graphs receive the same known
bindings. A frozen graph with an unresolved static offer fails construction:
there would be no runtime opportunity to create its missing path. No arrival
effect, time payment, journal entry, or visit history is produced by this work.

The binding handler runs at LOCAL/LAST, after world-owned APPLICATION/AUTHOR
story-ready setup handlers have finished adding or rewriting declarations. This
ordering is explicit rather than depending on caller-kind specificity or
registration order; frozen stories cannot repair missed declarations later.

The construction flag is not moved or temporarily cleared. A new start receives
fresh bindings against its own graph, not a sealed graph reused from a previous
start. Setup that recruits additional concepts during the first live arrival
still needs a distinct playthrough-completeness contract before it can be sealed.
LAZY construction establishes offers for the realized seed locations without
forcing their targets eager. Later materialized locations establish their own
scope/location offers through ``on_story_materialized`` after story topology
wiring. Startup also fires that hook (with ``init_mode`` set) before ready; the
handler leaves those locations to the ready pass, so each binds once against
settled declarations. Ancestor sponsors are already attached on the normal template build
chain, so their contributions are visible at this boundary without a graph-wide
rescan. Both paths respect automatic provisioning opt-outs.

If a retained offer's target is absent but has an eligible template, the Action
carries an ordinary ``destination`` Dependency. Schedule, actor, and authored
gates do not decide whether that path exists. Choice preview does not realize
the target; selection uses normal lazy destination resolution. An unresolved
binding is reused on subsequent visits; removing or replacing the declaration
also removes its owned destination dependency. An offer whose target was
realized by another route binds that live target on
the receiver's next provision, preserving both Action and Dependency ids; this
also lets ordinary ``once`` correctly suppress the visited target.
Constructor-form restore and
delta replay retain the recorded receiver, sponsor, Action, and Dependency ids.
This does not introduce a separate target loader, a graph-wide reference cache,
or a new guarantee about re-executing abandoned choices after rollback.
Mobile sponsor lifetime reconciliation remains a follow-up under #527.

Scheduled events retain explicit declaration `text` separately from their public
label (or target when unlabeled). `as_interaction` does not fill `text` with that
fallback. Projection stores explicit text on `Action.text` and the public label
on `Action.fallback_text`, never on the generated Action's identity label and
never as rendered destination wording. Story's shared choice renderer asks an
already-realized destination for authored `locals.action_text`, `action_name`,
or `locals.menu_text` only when explicit text is absent, then uses the public
fallback. The destination's bare label cannot mask a scheduled event's fallback.

Destination suggestions are evaluated at display time in a fresh derived
destination context, not the hub's namespace or captured helper closures.
Explicit event wording keeps its source context. Standard naming introductions
are rejected in both display contexts; no knowledge, arrival, time or visit state
changes. Lazy absent targets keep the static fallback without materialization;
realized missing bindings are diagnostic. Retained IDs and declaration sources
survive constructor/JSON restore; no new serializer, phase, transaction or
projection refresh is required for names to change. MenuBlock fanout shares the
same Story policy. See `worlds/destination_choice_demo` for an executable example.

### Architectural Legitimacy Guardrail

The small size of the first sandbox implementation is a useful pressure-test of
StoryTangl's lower layers, but it should remain suspicious until audited. A
compact sandbox package is healthy only if it is adding adventure-game meaning,
not smuggling in traversal, provisioning, dispatch, ledger, graph, or journal
semantics that belong below it.

The legitimacy line is:

- rooms/locations compile to ordinary story nodes;
- exits and local interactions compile to ordinary `Action` edges;
- assets remain story asset tokens and holders;
- mobs remain actor-like graph concepts;
- visibility and scheduling run through normal phase hooks;
- output remains journal fragments;
- parser-like input, when added, selects among projected choices.

Sandbox must not grow a `SandboxLedger`, `SandboxFrame`, `SandboxDispatch`,
`SandboxFragment`, `SandboxResolver`, or private phase loop. Lower layers must
not import sandbox. If a pattern becomes useful outside sandbox, promote the
generic part intentionally; do not let sandbox become the engine's privileged
room/item/action path by accident.

### General Contribution Pattern

Affordance projection is a general StoryTangl pattern, not a sandbox-only
mechanism.

At the VM/story boundary, containers already push scoped facts into namespace
and authorities, while nodes, edges, fragments, and handlers pull on those facts
through dependencies, predicates, render context, and phase hooks. A scene that
publishes roles, settings, stage props, or assets is already turning parent
context into child affordances.

Sandbox specializes that broader push/pull pattern for location-centered
exploration:

- location links become movement choices;
- present assets become take/read choices;
- carried assets become drop/use/light choices;
- fixtures become place-bound interactions;
- schedules and presence become time/location-sensitive events;
- visibility rules become projection filters over journal and local choices.

The important runtime truth is the contribution surface, not the authoring
category. Entity categories such as location, asset, fixture, actor, companion,
weather, or debug overlay remain useful authoring vocabulary. At runtime, the
question is: what does this scoped concept contribute, suppress, or expose for
the current phase? The open-link model names this cross-domain pattern the
**scoped contribution** — a concept visible in the current scope contributes a
phase-appropriate artifact (action, info affordance, journal fragment,
modifier, redirect); see `docs/src/design/planning/AFFORDANCE_MODEL.md`.

For now sandbox keeps this as local mechanics code. Promotion candidates, once
a second non-sandbox consumer appears:

- a general provenance/receipt shape for phase outputs — sandbox today rides its
  provenance in `ui_hints` (a presentation channel); see the lifecycle-vs-
  presentation classification of those fields under "The audit table (filled)"
  in `docs/src/design/planning/AFFORDANCE_MODEL.md` (synthesis item D);
- story-level projection filters over journal and choices;
- a broader scoped contribution provider that can return actions, journal
  fragments, suppressions, or schedules.

Do not promote location-specific vocabulary such as exits, fixtures, darkness,
or player inventory into VM. Those are sandbox/story-mechanics specializations
of the broader contribution pattern.

---

## What Sandbox Adds

### Sandbox Scope

A sandbox scope is a bounded group of related scene-locations. It behaves like a
chapter: locations inside it share namespace, time, schedules, and projection
rules.

`SandboxScope` is now the first explicit version of that idea. It is a
chapter-like ancestor that donates sandbox rules to child locations through the
same ancestor namespace/hierarchy pattern that scenes already use for child
blocks.

Scoped mobs are graph-owned `SandboxMob` children of their managing scope.
`scoped_mobs()` reads the live child membership; no second roster is stored.
Nested scope discovery walks outer to inner scopes. A mob's current or scheduled
physical location is separate state and does not reparent it. Constructor-form
JSON restores the same graph member through the scope, including in-place mob
state and schedule changes.

Current scope donations:

- shared `world_turn`
- wait defaults
- selectable scheduled events
- scheduled presence
- shared Actor-owned Scene offers through bound Roles

### Sandbox Location

A sandbox location is a visitable scene-location hub. It is cursor-addressable
like a `Block` and place-like for movement and presence.

For now, `SandboxLocation` is a thin `MenuBlock` facade with:

- `links`: direction to target-location reference
- optional `SandboxExit` values for per-link text overrides
- `sandbox_scope`: optional shared scope label
- held assets through the story-level `HasAssets` facet
- location namespace such as `current_location`

Movement is not modeled as exit availability. Linked targets use normal entry
availability. If a linked location is currently unavailable, the generated
movement choice is unavailable for the same reason any ordinary StoryTangl
choice is unavailable.

Link keys are author/import vocabulary, not graph semantics. The sandbox
projector normalizes common aliases (`n`, `s`, `e`, `w`, `u`, `d`, `in`, `out`)
into canonical `ui_hints["direction"]` values, preserves the original key as
`ui_hints["raw_direction"]`, and still accepts the compact
`{"n": "forest"}` table form. A structured `SandboxExit(target="building",
text="Enter the building")` can override display text without changing the
underlying edge model.

Structured exits can also express two common compressed-IF cases without a new
engine primitive:

```yaml
slit_streambed:
  exits:
    down: { kind: message, journal: "You don't fit through a two-inch slit!" }
outside_grate:
  exits:
    down: { through: grate, to: below_grate }
```

A message exit is a self-loop action with selected-action journal text. A
`through` exit is a normal movement action whose edge availability checks that
the named local fixture is open.

The base sandbox does not infer reverse links. Colossal Cave-style maps often
contain one-way passages, loops, blocked returns, and asymmetric text. A future
`GridSandbox` specialization can intentionally provide symmetric adjacency
defaults for RPG-map or tile-map travel.

### Projection Rules

Sandbox projection rules run during planning and create ordinary dynamic
`Action` edges.

Initial rule families:

- linked-location movement
- scope/global commands such as look, wait, inventory, score
- scheduled events
- present actor/object actions
- inventory-carried actions
- inventory plus local target combinations
- openable/lockable local fixtures

Sandbox choices can distinguish "offer this action" from "this action is
currently activatable" without new sandbox state. For example, a locked door
or nearby key can project `Unlock door` while the door is locked. The action's
edge-local availability can require `sandbox_has_key("key")`, and its
edge-local effects can unlock the target context before it journals. If the
key is missing, the choice remains a normal unavailable `ChoiceFragment`; if
the key is present, the action can be a self-loop with a one-shot
`journal_text` such as "The key turns with a click. The door unlocks."

The current runtime convention is intentionally narrow:

- action availability is evaluated against the source/predecessor scope;
- action effects apply to the target/successor scope after cursor movement;
- re-entrant actions work because source and target are the same location.

That covers "unlock the door here and journal here" and "enter the next scene
with `attacked_from_above = True`." It does not yet provide a source-side
departure effect for "leave the door behind you unlocked." If that need becomes
common, add an explicit departure-effect surface rather than overloading the
arrival-relative `effects` list.

For simple source-side state, selected-edge effect namespaces expose endpoint
objects as `_predecessor` / `_p` and `_successor` / `_s`. This is enough for
an arrival-relative action to intentionally update the place it came from:

```python
_p.locals["door_locked"] = False
```

Do not treat this as a predecessor namespace overlay. Component-injected helper
functions from the predecessor scope are future work if we find real repeated
need for them.

The first package spike implements linked-location movement, wait, selectable
scheduled events, local lockable unlock choices, and a
minimal asset-presence projection. It also introduces `SandboxScope` for
scope-level wait/event/presence donation, a lightweight `player_assets` holder,
and stable `SandboxMob` nodes for simple present actors.

The asset projection follows the same rule as movement projection: the current
hub donates choices from locally declared tables/state. Location-held assets can
project `Take X` and `Read X`; player-held assets can project `Drop X`; carried
assets can satisfy generated action availability such as `Unlock grate`.
Take/drop effects use the story asset transaction manager, not ad hoc locals.
This is enough for the toy Adventure subset's keys, lamp, leaflet, and
treasures. Container support is intentionally first-slice only:
`ContainerFacet` can hold discrete assets, enforce count/trait acceptance,
gate access on open state, and reject nested containers. Richer object
ontologies, supporters, quantities, actor inventory, and parser/client matching
remain later slices.

Local fixture projection is similarly narrow. `SandboxFixture` is a graph-owned
node composed from typed facets. Multiple locations can nominate the same fixture
without duplicating it or changing its parent. This is the shortest correct shape for the
current slice because it avoids monolithic fixture variants such as
openable-only, lockable-only, and openable+lockable while still supporting the
second use case of containers. Implemented facet uses are:

- `OpenableFacet` owns open/closed state and open/close text for the grate and
  for openable fixture/container surfaces.
- `LockableFacet` owns locked/unlocked state, key policy, and lock/unlock text
  for the grate and any other concrete lockable fixture.
- `ContainerFacet` owns first-slice container policy for fixture containers and
  portable container assets.

Implemented projection is still modest: locked fixtures project `Unlock X`;
openable fixtures project `Open X` or `Close X`; `through` exits can require
that fixture to be open; container facets project simple put/take-from choices
through the asset transaction manager. Aspirational object work still includes
richer object ontologies, supporters, quantities, actor inventory, and nested
containers.

Container projection follows the same rule. A fixture can carry a
`ContainerFacet`, in which case the fixture acts as the holder and the facet
acts as policy. The fixture's own lock/open state controls whether contents are
reachable. Portable container assets carry their own `ContainerFacet`; their
sub-inventory is exposed only while the facet is open. Both paths call
`AssetTransactionManager`, so "put in" and "take from" are transfer preflight
problems, not bespoke inventory mutation. For now nested containers are
rejected by policy until recursive exposure and nested-container behavior are
specified.

Mob projection is the first answer to offscreen actors. `SandboxMob` is a
graph-backed actor-like concept with a stable fallback sandbox `location`,
optional `Schedule`, mutable `state`, optional present/nearby text, a small
affordance list, and the story-level `HasAssets` facet. The current projector
derives the mob's effective location from the current `WorldTime`: if a matching
schedule entry names a location, that location wins; otherwise the mob remains
at its fallback `location`. If the effective location matches the current
sandbox location, the mob can add present journal text, self-loop choices, and
simple player/mob asset transfer choices. Authored mob choices can mutate mob
state through normal `Effect` execution, while asset transfers use the ordinary
`AssetTransactionManager`. Scheduled mobs also satisfy actor-presence gates for
scheduled events. This proves the "pirate has a runtime home" shape without
adding movement AI, pathfinding, fleeing, combat, trade negotiation, or lazy
dialog scene generation yet.

### Mobile Companions And Capability-Conditioned Fanout

A companion is not a new sandbox primitive. It is a graph-owned concept whose
current scope follows or otherwise intersects the player's location and whose
facets contribute capabilities, interactions, modifiers, presence, and prose.
A robot companion may also own an assembly, so changing one installed component
can change what the companion contributes everywhere it travels.

The declarative authoring pattern is a match among three sources:

- the active location, fixture, event, or encounter declares a problem or
  opportunity and the capability it requires;
- in-scope providers -- the player, carried assets, present actors, and mobile
  companions -- contribute capabilities and candidate interactions;
- story state, time, location, presence, and schedules gate which matches are
  currently eligible.

The matching result projects an ordinary artifact: a choice, unavailable choice
with blockers, redirect, challenge, modifier, or journal fragment. A companion
that "automatically solves" a problem therefore uses an explicit resolution
policy on the matched contribution. It may offer an intervention, preempt an
encounter through a triggered action, or resolve a declared obstacle and emit a
receipt. The obstacle should not contain a robot-specific conditional, and the
companion should not know the labels of every obstacle it can solve.

This is the same open-link/fanout model already used by sandbox hubs. A problem
declares a requirement; scoped concepts advertise possible providers; normal
binding, admission, projection, validation, UPDATE, and journal handling carry
the interaction. If the first implementation needs a sandbox-local adapter, it
should prove this exchange vocabulary rather than introduce a general rules
engine or a second facet-dispatch mechanism.

The robot chopshop becomes much more useful under this interpretation. Assembly
and progression do not end at the workshop: the player takes the modified robot
through the sandbox, and its current components, upgrades, damage, permissions,
and learned capabilities alter the fanout of opportunities at each location.
The sandbox is where those accumulated mechanical facts acquire narrative
consequences.

### Reifying Classic Ambient Encounters

Classic *Adventure* often represents dwarves or the pirate as room-conditioned
probabilities that an event occurs. StoryTangl can preserve that behavior while
giving the apparent actor a real runtime identity:

- the dwarf or pirate is a graph-backed mobile actor with state, inventory,
  presence text, interactions, and a default schedule or roaming policy;
- the schedule determines where the actor may be encountered, while normal
  predicates gate story-specific behavior;
- hub fanout exposes only the interactions contributed by actors currently in
  scope;
- adding a conversation, theft response, relationship state, or alternate
  route extends the actor declaration rather than rewriting every room table.

The current `Schedule` is deterministic. Faithfully emulating an ambient random
encounter requires a small replay-safe stochastic scheduling or roaming policy
whose draws become authoritative history; probability should remain a schedule
policy, not the actor's identity. A deterministic authored itinerary is already
enough to prove presence and fanout, and can be augmented later without changing
the actor or interaction contracts.

The Adventure demonstration should use this as a semantic-compression test:
first express the original pirate-like behavior with one real scheduled mob,
then add a few lines of interaction vocabulary, and finally introduce a mobile
capability-bearing companion that changes how an existing obstacle or encounter
fans out. Success means those additions require declarations and reusable
handlers, not a growing world-specific `if`/`elif` projector.

### Sponsored Traversal And Concept-Owned Content

Sandbox has exposed a broader StoryTangl pattern: traversable content does not
have to be organized only by acts, chapters, and scenes. Those remain the
canonical plot spine, but any concept that participates in scope can sponsor
ordinary traversal when it is present, active, carried, or otherwise relevant.

The authoring owner and runtime sponsor can be different:

- plot-owned content is offered by the current scene or story spine;
- place-owned content is offered when a location is active;
- actor-owned content is offered when the actor is present;
- asset-owned content is offered when the asset is present, carried, worn, or
  otherwise in scope;
- fixture-owned content is offered when the fixture is reachable;
- scope/system-owned content is offered by the enclosing sandbox scope or
  world authority.

This is a way to organize authored material, not a second runtime path. A mob
can carry "talk to Aria about the monster" because that beat belongs to Aria's
arc; a location can carry "listen at the locked door" because that beat belongs
to the place; a plot spine can carry "continue the investigation" because that
beat belongs to the current narrative sequence. All of them should project the
same kind of thing: a normal `Action` choice with ordinary availability,
effects, journal output, traversal, and optional call/return behavior.

This gives us three distinct axes:

- **Structural scope**: where an authored template lives for organization,
  naming, and materialization policy.
- **Runtime sponsor**: which concept is allowed to project the affordance into
  the current choice surface.
- **Activation conditions**: whether the projected affordance is currently
  usable, visible, once-only, safe to offer, or gated by state.

Keeping those axes separate avoids the global-event-table trap. "Chat with
Aria about the monster" does not need to be a global event with conditions
that mention every possible location. It can be structurally owned by Aria,
sponsored when Aria is present, and activated only when the story has met the
monster and the current scope is safe enough to pause for conversation.

The same idea applies to locations and assets. A barn dance location can
sponsor a welcome beat no matter which entrance the player used. A carried
instrument can sponsor "play a song" in any scope that permits music. A locked
door can sponsor "unlock the door" while using ordinary edge availability to
explain that the player lacks the key.

The sandbox-specific pieces implemented so far are early instances of this
pattern:

- sandbox locations sponsor movement exits and local fixtures;
- sandbox scopes sponsor wait, schedules, and player inventory;
- present mobs sponsor description, simple self-loop actions, and asset
  transfers;
- present mobs and active locations sponsor `SandboxInteraction` declarations
  that lower to ordinary actions, optional call/return edges, and self-loop
  effect/journal actions;
- assets and fixtures sponsor take/drop/read/open/close/unlock/container
  actions through typed facets and the asset transaction manager, and can also
  sponsor explicit `SandboxInteraction` declarations.

The likely promotion path is a general StoryTangl helper for sponsored
traversal or concept-owned affordances once at least mobs, locations, assets,
and fixtures are using the same shape. Until then sandbox should keep the
implementation local and prove that the projection compiles down to ordinary
StoryTangl actions.

### Strategy: Sponsored Interactions

Naming note: `SandboxInteraction` — the "sponsored interaction" — is **sandbox
authoring vocabulary**: authoring sugar that lowers to an ordinary `Action`
edge. The cross-domain pattern it instantiates is the **scoped contribution**
(see `docs/src/design/planning/AFFORDANCE_MODEL.md`); the pattern is not owned
by sandbox, and the term `SandboxInteraction` should not leak into VM/Core or
other domains.

Build this as a sequence of small slices over the current sandbox work rather
than by creating a dialogue or encounter subsystem.

1. **Stabilize present mobs and active locations as sponsors.** `SandboxMob`
   already has schedule and presence projection, mutable state, and `HasAssets`;
   `SandboxLocation` is the active hub. Location contributions lower through
   the shared scoped Action path; mobs retain their existing interaction family.

2. **Project sponsored interactions as ordinary actions.** When a mob is
   present, its projector lowers each active interaction into an `Action` edge.
   Location declarations instead use the shared scoped Action reconciler. Jump-and-return uses the existing
   `return_phase=PLANNING` pattern. Once-only interactions use the existing
   visit-history suppression already used by scheduled events.

   The core shape is not sandbox-specific. An interaction answers three VM
   questions: where does this edge go, when does it fire, and should it return?
   The `where` answer is a resolvable target reference; the `when` answer is
   ordinary action selection or `activation`/`trigger_phase` (`first`/PREREQS,
   `last`/POSTREQS); the `return` answer is `return_phase` on the edge.
   Authoring syntaxes may expose this as `target`, `target_with_return`,
   arrows such as `-->` / `-->&`, or sandbox's `return_to_location`, but those
   are compiler conveniences over the same edge fields. Current sandbox
   `return_to_location` should be unified with the general story compiler's
   call/return action syntax when that exposure gap is addressed.

3. **Keep conditions in the existing availability/effect vocabulary.** First
   pass conditions should be simple state predicates or runtime operations
   evaluated in the normal sandbox namespace. Avoid mob-specific condition
   engines. Conditions such as "safe to talk", "met the monster", or
   "relationship trust high enough" should decide whether an ordinary action is
   offered or activatable.

4. **Extend to assets and fixtures.** Carried or present assets and reachable
   fixtures can sponsor the same interaction declarations. This is where
   instruments, books, doors, altars, and other object-bound storylets become
   first-class without new traversal machinery.

5. **Delay lazy materialization.** The first implementation should target
   existing traversable nodes. Later, an interaction can name a template that is
   materialized only when invoked, using the existing template/provisioning path
   rather than a sandbox-specific scene factory. This keeps stable sandbox
   simulation and lazy encounter content compatible without blending them.

6. **Promote only after duplication appears.** If the same sponsor interaction
   logic is cleanly shared by mobs, locations, fixtures, and assets, extract
   the generic pieces into story-level vocabulary. Until then, sandbox remains
   the pressure test and the runtime contract remains ordinary actions,
   journal fragments, effects, and ledger history.

Acceptance tests for the next slice should prove the architectural shape:

- a present mob offers an interaction that traverses to a target and returns;
- an absent scheduled mob does not offer that interaction;
- a once-only interaction is suppressed after its target has been visited;
- a location-owned interaction is offered only at that location;
- present/carried assets and reachable fixtures offer sponsored interactions;
- the projected actions are ordinary `Action` edges with journal fragments, not
  a parallel interaction ledger.

### Visibility Projection

Darkness is not primarily a movement constraint. It is a projection rule over
what the location can truthfully reveal.

Adventure-style darkness affects:

- location journal detail;
- visible local assets and fixture affordances;
- which carried tools remain actionable;
- later parser noun resolution, diagnostics, and movement risk.

The first implementation keeps that shape narrow. A `SandboxScope` or
`SandboxLocation` can carry `SandboxVisibilityRule`s. The default darkness rule
is active when the current location is not lit and the player has no lit light
source:

```text
not sandbox_location_lit
not sandbox_has_lit_light_source()
```

When active, it produces a `SandboxProjectionState` that can suppress the
location description, suppress local asset actions, suppress local fixture
actions, and substitute a journal fragment such as "It is now pitch dark."

This is intentionally a projection filter, not a new action model. The location
still journals through normal fragments, and the generated actions are still
ordinary `Action` edges. Carried light-source assets continue to project
turn-on/turn-off self-loop choices while darkness is active, so "lamp restores
room detail" is modeled as asset state changing the projection state on the
next render.

Wait uses a receiver-local scoped Action declaration. Sandbox resolves location
over nearest-scope enablement, wording and duration; Story retains the ordinary
self-loop Action while those construction inputs match and replaces or retires
it when they change. Its plain constructor-form time-cost mapping survives JSON
restoration, and selected-action UPDATE advances the sandbox clock normally.
Existing auto-provision and frozen-shape restrictions continue to apply. Generated
local declarations can use the labeled local-offer entry point without introducing
a separate Action projector. Journal composition keeps Wait after movement
choices even while other sandbox families rebuild their Actions; it does not
change graph membership or the relative order of the other choices.

Selectable and triggered scheduled events are temporal gates over the same
sponsored interaction surface used by locations, mobs, assets, and fixtures.
Projection creates a stable candidate path for each known contribution before
its current `WorldTime`, location, or actor-presence gate matches. The candidate
carries a fail-closed fingerprint of its declarative contribution and sponsor;
ordinary action availability re-evaluates that live contribution and its gate at
render, selection, and trigger time. The interaction fields then carry the
ordinary `target`, `activation`, `return_to_location`, `availability`, `effects`,
and selected-action journal text.

Availability does not decide disclosure. An unavailable candidate is an
ordinary unavailable Story choice: the world may use
`unavailable_choice_disclosure: hide` in its locals to omit it, or leave the
ordinary Story default to disclose it with blockers. Sandbox adds no second
disclosure rule, and a hidden candidate remains rejected on direct submission.

`activation` is the authored timing hint copied from story actions: unset means
a normal visible choice, `first` maps to a PREREQS redirect before the current
node journals, and `last` maps to a POSTREQS continue after the current node
journals. `return_to_location` is orthogonal to activation; it is projected as a
normal `Action` with `return_phase=PLANNING`, so when the target scene finishes,
the frame returns to the originating location and reprojects dynamic choices
before journaling that location. A `once` event is not projected after its
target appears in the ledger's cursor history (`has_visited`), which is the
authority on where the reader has been; a node's `_visited` locals are not. The
same history answers an authored `once` edge and `visited(ref)` in a condition,
and it survives a restored or replayed ledger. This covers scope-level "first time in
this sandbox" beats without a sandbox ledger or custom flag system: donate the
same once-only event to every child location, target a shared orientation block,
trigger it on entry, and let target visit history suppress future projections.

Scheduled events can be attached at several sponsorship levels. Scope events
are donated to child sandbox locations. Location events are available while
that location is active. Mob events are available only while the mob is present.
Asset events are available while the asset is present or carried, and fixture
events are available while the fixture is reachable. All of these may still
carry ordinary availability predicates such as "only if raining", "only if safe
to talk", or "only if the sword is in player assets".

Actor-owned Scenes can offer conversations through bound Roles to a
`SandboxLocation` using the same shared Story offer path as ordinary Blocks.
This does not replace the sandbox scheduled-event families.

An event target resolves as a stable graph path before identifier and local
scope fallbacks. An unresolved target remains inert, but the projector warns so
an event that otherwise matched its schedule is not silently lost.

### World Time And Schedule

Time and schedule are the main genuinely new vocabulary.

The old scratch sandbox work centered on world turn, world time, mobile actors,
forced events, and selectable events. In v38 those become:

- `world_turn` in locals
- derived `WorldTime`, including one-based unbounded `run_day` alongside the
  repeating weekday `day`
- `SandboxClockPolicy` for scope-local normalized clock policy
- `SandboxTimeCost` on generated actions for action-duration requests
- explicit `advance_world_turn(...)` for the dumb clock increment
- sandbox tick as a domain-local UPDATE refinement
- schedule matching against time, location, and optional presence
- scheduled-event candidates with live time/location/presence gates
- forced scheduled events as ordinary triggered actions
- selectable scheduled events as ordinary generated choices

The runtime clock is normalized. Authors and importers may describe travel as
"15 minutes", a dating-sim activity as "one evening", or a lamp as "six hours of
oil", but the sandbox runtime should receive only integer counters:
`clock_tick`, action duration, integration quantum, current charge, maximum
charge, and normalized consumption rate. The compiler or world authority lowers
world units into that grid. Journal and story-info projection render normalized
counters back into story terms.

This is an intentional boundary:

```text
author units -> compiler/world authority -> normalized runtime counters
normalized runtime counters -> journal/story-info -> reader units
```

Runtime should not solve dimensional analysis. Unit fidelity can be a mechanic
for worlds that want it, but it should be expressed by choosing a finer
normalized grid or richer compiler policy, not by teaching the VM or sandbox
runtime about watts, minutes, oil volume, or battery chemistry. A tick handler
may observe world-unit metadata, but it should only commit normalized runtime
state.

`SandboxScope` publishes this derived value as `world_time` to every descendant
namespace, so ordinary scene/block, location, and projected-interaction predicates
can use the same calendar view as schedules. A standalone `SandboxLocation` publishes
its own derived value through its existing local handler. `ScheduleEntry.run_day`
matches one exact run day, while inclusive `run_day_from` / `run_day_through` bounds
express windows such as "from day 5 onward." These are derived constraints over the
single scoped `world_turn`, not a second clock. A target outside that scope receives
no implicit sandbox clock context; crossing that boundary requires an explicit contract.

The current selected-event order is:

```text
selected edge VALIDATE
PLANNING
target PREREQS redirects
selected edge UPDATE effects
node UPDATE effects
JOURNAL
FINALIZE / POSTREQS
```

`advance_world_turn(...)` remains dumb. Scheduled-event candidates do not
advance sandbox time on entry and are excluded from the generic UPDATE charge.
Their stable contribution fingerprint is revalidated before traversal rather
than becoming a firing record, event catalog entry, generated label, or list
position. Movement, waits, information, and local actions retain their
UPDATE-time charge and run `do_sandbox_tick` once per normalized tick. A
returning scheduled event instead closes an explicit
`scene.locals['exit_time_cost']` once its call exhausts: its final block still
journals and tests internal choices at the original period, then
`complete_call` advances the sponsoring location's scope clock and folds
observable tick fragments into completion journaling before origin PLANNING.
An explicit `sandbox_time_cost` on the original call action is the equivalent
override; absent cost is zero and a conflicting action/scene declaration fails
loudly. The entry schedule is never rechecked while inside or closing the call.
An arriving block may declare its own `locals['entry_time_cost']`. It pays that
cost during late UPDATE, after ordinary authored UPDATE effects and before
JOURNAL, using the innermost open sandbox call's original location when both
share a clock scope. A `SandboxLocation` instead hosts its own entry tick.
An ordinary costed block with no same-clock call origin fails loudly: sandbox
does not inject clocks into unrelated targets. The value is never inherited
from a scene or container; absent and explicit-zero costs are free. Scene exit
and block entry costs are independent and intentionally additive. Non-returning
scenes have no implicit completion boundary and do not receive an exit charge.
The first tick consumer is charged-asset depletion. Future consumers such as
hazards,
deadlines, mobile actors, service completions, or queueing metrics should attach
to the same tick chain so simulation remains a domain-local refinement of
UPDATE rather than a parallel runtime.

The first implementation treats ordinary sandbox actions as atomic and loops
per normalized tick for clarity. Interruptible waits/searches and event-driven
queueing can be layered later. Worlds that need mid-action interruption must
choose a clock grid fine enough for those interruptions; otherwise elapsed time
can be reconciled at the action boundary.

#### Tick-Compatible Mechanics Are Hosted Observers

The sandbox tick chain is deliberately smaller than a simulation framework.
Sandbox owns:

- scoped time state;
- action-duration normalization;
- when selected actions advance time;
- the invitation for scoped systems to observe each normalized tick;
- receipt-like tick events that can later be projected into journal fragments or
  story-info.

It does not own the semantics of every system that happens to care about time.
`ChargeFacet` is the first implementation because a lamp makes the Adventure
slice concrete, but it is a parasite on the sandbox clock, not part of the
sandbox definition. The charge mechanic owns counters, consumption triggers,
warning thresholds, and exhaustion effects. Sandbox merely tells it that time
advanced.

The same separation should apply to other mechanics:

- an incremental/resource-allocation game owns workers, tasks, upkeep, builds,
  production, and cycle resolution;
- a mob scheduler owns presence, movement, pathing policy, and local
  projections;
- a queueing simulator owns arrivals, service stations, resource seize/release,
  service completions, and metrics;
- a hazard/deadline system owns expiry conditions and consequences.

Each of those systems should be runnable without sandbox by calling its own
handler directly. When hosted inside a sandbox, a thin adapter may register it
with `on_sandbox_tick` so it observes the same normalized clock as lamps,
schedules, and other scoped world systems.

The first non-charge example is the optional incremental-game adapter. An
`IncrementalGameHandler` now exposes cycle resolution as a public operation, so
authors can still run the resource loop manually. When a `HasGame` block hosting
an `IncrementalGame` is placed under a `SandboxScope`, the adapter can project
available allocation moves into the active location as ordinary self-loop
sandbox actions. Allocation moves are zero-duration by default; `end_cycle`
requests one normalized tick. The sandbox tick observer then calls the
incremental handler to resolve upkeep, production, victory/loss state, and
journalable cycle notes. Sandbox does not know what "food", "workers",
"forage", or "upkeep" mean.

Selected controls restore through the game-owned ``move_cls`` /
``resolve_selected_move`` boundary (#551). An Action-targeted VALIDATE handler
resolves the original offer's hosted game and checks completion/legality before
traversal, UPDATE, or time payment. The adapter normalizes its UUID/cost values
after JSON restoration and rejects submitted host/cost substitutions. It does
not initialize PENDING state during validation or alter the existing tick and
zero-duration allocation semantics. See ``GAME_MECHANICS_DESIGN.md`` for the
supported completion hook and downstream migration contract.

This gives the desired dependency direction:

```text
sandbox tick -> invite observers
charge observer -> consume charge
incremental observer -> resolve production/upkeep
mob observer -> reconcile presence/pathing
queue observer -> reconcile arrivals/completions
```

If a hosted observer becomes useful across multiple non-sandbox domains, promote
that observer's generic vocabulary to its own mechanics package and keep only
the sandbox adapter here. The sandbox package should remain the dynamic-hub and
scoped-time host, not the permanent home for every tick-compatible subsystem.

##### Future Work: Timed Process / Counter Vocabulary

`ChargeFacet` and queueing service completions are probably two projections of a
smaller shared mechanic: a normalized counter or timed process with a progress
policy and a completion event.

They should not be unified by making triage service time pretend to be lamp oil.
`ChargeFacet` is useful story vocabulary for batteries, lamp fuel, oxygen,
ammunition drip, cooldowns, fatigue, and other resources that deplete or refill.
Queue service time is better modeled as work in progress that schedules or
emits a completion. The reusable layer underneath both is closer to:

```text
normalized counter + consumption/progress predicate + warning/completion policy
```

Examples:

- lamp charge decreases while lit and emits exhaustion when it reaches zero;
- queue service completes after a normalized duration and emits
  `service_complete`;
- a deadline expires at a normalized turn and emits a failure or warning;
- a build, research, recovery, or cooldown timer progresses while its enabling
  conditions hold and emits a completion affordance/event.

The queueing proof currently uses the event-calendar path because DES wants
next-event advancement: when service starts, it schedules completion at
`now + service_turns`. The lamp proof currently uses the sandbox tick path
because visible/offscreen depletion is easiest to reason about one normalized
tick at a time. A future `TimedProcessFacet`, `CountdownFacet`, or similarly
named mechanics-level type could expose both adapters:

- sandbox tick adapter: observe each normalized tick and mutate the counter;
- simulation calendar adapter: schedule the next completion directly;
- journal/story-info adapter: project warnings, exhaustion, completion, and
  remaining-time summaries.

That promotion should happen only after one more non-lamp and non-queue use case
proves the common shape. Until then, keep `ChargeFacet` domain-specific and keep
queue service completion in the simulation package.

#### Effect-Phase Content Injection

Tick observers may produce journalable facts during UPDATE, before the JOURNAL
phase has gathered normal node content. These facts must not be stored in
location or scope `locals`: `locals` is persistent story state, while
effect-phase journal material is ephemeral and belongs only to the current
`follow_edge` pass.

The VM provides `PhaseCtx.injected_journal_fragments` as a receipt-like content
side channel:

```text
UPDATE
  -> selected-edge effects
  -> node/domain effects
  -> observers append concrete journal fragments to ctx.injected_journal_fragments
JOURNAL
  -> drain injected fragments
  -> gather normal node content
  -> enrich/order/filter candidates
  -> compose normal journal fragments
```

Sandbox charge warnings, charge exhaustion notes, and incremental-cycle notes
use this path. Future mob movement notices, queue arrivals, hazards, and
selected effect narration should use the same context field instead of
inventing persistent stash keys.

Injected fragments preserve the concept that donated the content. A lamp charge
warning uses the lamp token as `source_id` and `origin_id`, and an
incremental-cycle note uses the hosted game node as `source_id` and
`origin_id`; they are not re-labeled as the active location merely because the
location is the current cursor. Compositors may replace or synthesize fragments
under a new source when they intentionally compose new prose, such as replacing
suppressed location description with a darkness fragment.

### Projected State As Disclosure

Status (#581 optional compact-row follow-up): worlds may register the opt-in contributors from
`compact_status` on their own ordinary authority. They offer exact `ui-status`
throughout the existing `SandboxScope` namespace, not only while the cursor is a
`SandboxLocation`. A called multi-block scene under that shared scope therefore
retains disclosed clock and carried assets without a new remembered origin.
Nearest `ui_status` locals may replace the whole ordered list with ordinary
projected-section data; an explicit empty/null list removes entries. The default
set is scene/location title, existing period/run-day and carried-item state.
`period_icons` uses canonical string period keys (for example `{"4": "moon"}`),
which survive constructor-form JSON restoration unchanged. The lookup uses
`str(world_time.period)`, never a displayed period label; no integer-key alias
or serializer coercion is provided.
Period wording/icons are world suggestions, not a client four-daypart/calendar
assumption. No inventory or clock is synthesized outside the mechanic's scope.
Queries and local inspection do not provision, mutate the graph, append journal
output or advance time. General multi-channel browsing remains separate.

Exact channel advertisement, not sandbox type, clock/inventory or branding, opts
into the pygame row. Advertised empty/null content keeps its geometry; withdrawing
the channel removes it. The pygame README gives the concrete world-dispatch
registration recipe; merely importing these helpers does not register them.
Default sections suggest title at `placement="start"`, items at `"middle"` with
`icon_only=True`, and day then period at `"end"`. A realizable period token may
be icon-only; unknown icons retain full readable labels/state.
Compact asset source accepts typed optional `icon: str | None`. Compilation
places it on the ordinary `AssetType.icon` vocabulary; singleton inheritance and
token delegation carry it into the section's existing `hints.icon`. No item-name
guessing, extra serializer, inventory engine or icon-file resolution is added.
The lamp/key/bag witness uses genuinely distinct glyphs; unsupported tokens are
still legal suggestions. Existing holder-map persistence limits are unchanged.

Sandbox projected state is an optional client convenience, not an authority
surface. The backend owns world truth, action availability, hidden schedules,
and mutation. A client receives only the facts the current reader/player is
allowed to know.

Sandbox attaches through the presentation contributor registry. Service remains
generic and folds sandbox handlers with world and runtime-local authorities for
ordinary channel requests covering location, time, inventory, local presence,
exits, and map state. The handlers emit ordinary `ProjectedState` sections using
the existing `kv_list`, `item_list`, and `table` value types. They do not add
sandbox widgets or require a SugarCube-like interface. A web client may render
those sections as a room header, inventory panel, time chip, map modal, or roster;
a CLI may print them as status lines; an ebook compiler may ignore them or fold
them into generated prose.

Current disclosed sections are intentionally conservative:

- current sandbox location;
- derived world time, with arbitrary period labels such as morning, afternoon,
  evening, and night;
- player inventory;
- visible local assets;
- visible fixtures and their open/locked state;
- present visible mobs;
- visible authored exits.

Explicit story-info channel requests use the Service `get_story_info` operation
and the presentation contribution task. The sandbox handler is explicit-only;
Service provides its own small session fallback without duplicating default
sections. Status-like channels
(`location`, `world_time`, `inventory`, `presence`, `exits`, `fixtures`, and
`local_assets`) return the matching portable section. The `kind="map"` provider
emits ordinary `ProjectedState` sections (`sandbox_map_summary`,
`sandbox_map_nodes`, and `sandbox_map_edges`) rather than a sandbox-only widget
type; clients may also request narrower map sections such as `map_nodes` or
`map_edges`. The map is still disclosed state: current and known locations,
visible/known exits, and known blocked or locked state. It must not expose
secret geography, hidden mobs, raw pathfinding truth, or future schedule state.

A location that owns a `map` publishes two further channels, `map_plate` and
`map_regions`, carrying the plate's name, its image asset, and named hitboxes
in fractions of the plate. These are explicitly requested and never folded into
`map`: that channel is the reader-facing gazetteer, and a text client asking to
see the map wants place names rather than a coordinate table it cannot draw.

The split is the same disclosure/affordance line drawn everywhere else. Plate
geometry is reference state — it changes when the art changes, not when the
reader moves — so it can be fetched once and cached, and it names no
destinations. Which places are reachable right now stays on the choice list,
where availability already lives. A client joins the two by region name, using
the `ui:plate:<plate>:<region>` tags that generated travel choices inherit from
the location they point at. Neither side references the other, so a location can
claim regions on several plates at different scales.

A claim creates a possible map route even when the destination is currently
unavailable. Destination predicates stay on the destination and use its normal
admission namespace; authored route guards remain on the Action and use the
source namespace. Ordinary choice disclosure decides whether a gated route is
shown disabled or hidden, and selection revalidates the live destination gate.

The region *names* are world truth and survive any reskin. The *rectangles* are
currently world-owned too, which assumes every art pack's plate shares one
composition — so an independently composed pack cannot yet be dropped in without
editing world data. Geometry belongs beside the plate it measures; until that
moves, treat this half of the contract as provisional (#419).

The plate image itself travels as ordinary media with `media_role: map_im`,
outside the background roles, so a client with no map view renders the numbered
choice list and never mistakes a plate for scenery.

Visibility rules filter projected state the same way they filter journal and
local affordances. Darkness may leave current location, time, and inventory
visible while suppressing local assets, fixtures, mobs, and exits. This keeps
projected state aligned with narrative disclosure rather than raw simulation
truth. It must not expose hidden mobs, raw future schedules, secret exits,
undisclosed puzzle dependencies, or anything the backend would not otherwise
let the player perceive.

### Parser As Client Adapter

Parser IF looks like a different interaction model because the menu is hidden.
Architecturally it is still choice selection.

The parser maps input to a current choice:

```text
player text -> current Action edge or no match
```

Some generated choices can be diagnostic:

```text
"use sword on door" -> cannot_use_item_on_target -> journal response -> return
```

That response feels like parser failure, but it is still normal StoryTangl
traversal.

### Research Direction: Parser Input As Affordance-Field Rasterization

Traditional parser IF is input-order. It starts with the player command and
casts it into the world, asking which object/action it intersects. This is
roughly ray tracing: the command is the ray, grammar provides the ray model,
and world state is queried after syntax has been inferred.

Sandbox can invert that direction into an object-order pipeline. The current
world state first projects meaningful affordances into an interaction buffer:
movement actions, object actions, inventory actions, hidden parser-only
actions, unavailable-but-recognizable actions, diagnostic responses, and global
commands. Each projected affordance contributes command signatures and match
metadata. The player command then samples this affordance field.

Resolution becomes a compositing problem:

- choose the strongest affordance fragment;
- report ambiguity when fragments overlap;
- report unavailability when the best match has unsatisfied requirements;
- report unknown input when nothing covers the command.

This reframes parser IF as a renderer over state-generated affordances rather
than an interpreter that owns semantic meaning. The world decides what can be
meant; the parser chooses among projected meanings.

This is not part of the first sandbox implementation. It is a useful research
frame for later parser-like clients, debug affordance views, and legacy IF
imports where we want parser play to remain a UI projection over ordinary
StoryTangl choices.

### Research Direction: Semantic Story Compression

A faithful source port is not the primary goal of the Adventure sandbox work.
The more interesting goal is semantic compression: recovering the playable
shape and feel of a legacy interactive story while factoring repeated behavior
into reusable sandbox capabilities and narrow world-authority handlers.

In this framing, the original source is a dense artifact containing room text,
parser vocabulary, object facts, procedural special cases, scoring logic, and
historical implementation constraints. The StoryTangl port does not need to
preserve those constraints bit-for-bit. It should preserve the player's
experienced affordance structure: where the player can go, what they can
notice, what they can carry, what gates progress, what hazards matter, and what
kinds of actions the world invites.

The compact IR should therefore describe world facts and trait-bearing entities
rather than copy behavior into every object declaration. Traits and components
are semantic handles that sandbox handlers and world authorities can recognize:

```yaml
assets:
  brass_lamp:
    name: brass lamp
    traits: [portable, switchable, provides_light, requires_charge]
    initial:
      location: building
      state: { charge: 330 }

fixtures:
  grate:
    name: steel grate
    traits: [fixture, door, openable, lockable]
    initial:
      locations: [outside_grate, below_grate]
      state: { locked: true, open: false }
    key: keys
```

Here `portable`, `switchable`, `provides_light`, `requires_charge`,
`openable`, and `lockable` are not bespoke mini-programs copied into each
object. They are invitations for generic sandbox contributors or
world-specific authority handlers to publish take/drop, light, timer,
open/close, lock/unlock, warning, scoring, or diagnostic affordances.
Traits are authoring compression; facets are the runtime shape; handlers
project affordances; actions remain the VM contract.

This keeps the authoring surface small:

- locations and exits as data;
- assets, fixtures, mobs, and world concepts as trait-bearing entities;
- common behavior generated from reusable traits;
- unusual behavior supplied by narrow world-authority handlers;
- parser and choice UIs rendered from the same projected choices.

The compression claim is not that every original command response survives.
The claim is that most of the recognizable story/game morphology survives after
factoring the source into reusable semantic patterns.

Possible measurements:

- source LOC or word count vs. compact IR plus handler LOC;
- percentage of rooms, exits, items, and fixtures represented;
- percentage of walkthrough actions supported;
- percentage of core puzzle dependencies represented;
- subjective feel coverage from playtesting;
- number of reusable sandbox capabilities extracted.

This positions StoryTangl as more than an IF interchange format. It becomes a
tool for identifying, compressing, and reusing the semantic structures of
interactive stories.

The current hand-compiled demo fixture is intentionally tiny. It normalizes the
high-level Adventure slice into locations, simple/string exits, message exits,
fixture-gated exits, portable assets, a light source, and one shared openable
lockable grate. The walkthrough exercises:

```text
road -> building
take keys
take brass_lamp
turn on brass_lamp
road -> valley -> slit_streambed -> outside_grate
unlock grate
open grate
down -> below_grate
west -> cobble_crawl
```

The point is not that the schema is final. The point is to keep an executable
pressure fixture while negotiating which schema choices are authoring sugar,
which are generic sandbox traits, and which require world-specific authorities.

The demo world now also carries a small Adventure authority slice over the
generic sandbox surface: a treasure asset can be deposited at a location marked
as a deposit site, location-authored magic-word anchors project `Say XYZZY` as
ordinary actions, and the heavy-nugget climb is plain data: the `up` exit
carries an `availability` guard on the inventory and a `blockers` message, so
the retained movement choice is refused with the world's sentence while the
player carries the nugget. Deposit and magic words are intentionally
domain-owned policies over normal actions, assets, and journal fragments. A
later compact-IR compiler can lower `magic_words` and treasure scoring into the
same surfaces once the schema is stable.

`SandboxSliceCompiler` is the current mechanics-level compiler boundary for
that pressure fixture. It mirrors the broader compiler split in miniature:

- validate compact sandbox IR with typed schema models;
- lower normalized facts into runtime sandbox/story objects;
- preserve coarse `source_map` and `codec_state` inputs for later loader work;
- stop short of claiming to be a codec or world-bundle compiler.

This should stay aligned with the current loader/compiler architecture and the
Car Wars passages example:

- `StoryCodec` implementations own source-format cleanup, extraction, and
  source-specific shims;
- `WorldCompiler` owns bundle orchestration, codec registration, domain module
  loading, and world assembly;
- `StoryCompiler` owns near-native story data to template-bundle lowering;
- mechanics-level compilers such as `SandboxSliceCompiler` may validate and
  lower a shared intermediate form while it is still incubating;
- world-specific behavior belongs in domain authorities or registered handlers,
  not in the compact IR itself.

In Car Wars terms, the aligned pattern is `CarWarsPassagesCodec` plus a local
compiler that registers that codec. Older bridge-style passage script managers
are useful prior art but should not be copied as the long-term shape.

The intended future layering is:

```text
source-specific codec/extractor
  -> compact sandbox slice IR
  -> SandboxSliceCompiler
  -> StoryTangl world-bundle/compiler integration
```

This keeps source-format decisions local to codecs and keeps the shared layer
focused on reusable semantic facts: locations, exits, assets, fixtures, mobs,
traits, schedules, and contribution hooks.

### Current Materialization Contract

`SandboxSliceCompiler` currently materializes all declared compact-slice
locations, assets, fixtures, and mobs into a runtime `StoryGraph` immediately.
That eager behavior is intentional for this mechanics-level pressure fixture:
it gives offscreen simulated concepts, such as a parked wounded pirate or a
shared grate fixture, stable runtime addresses without requiring the broader
world-bundle loader to support hybrid provisioning yet.

### Future RFC: Hybrid Materialization

StoryTangl's just-in-time story creation remains a strength: a branch, scene,
or prop does not need to become runtime graph state until the story actually
needs it. A future sandbox/world-bundle compiler should therefore support a
hybrid policy: stable sandbox facts can be eager while optional narrative
expansions stay lazy.

The compact IR already has materialization and stable runtime identity hints so
that future compiler work has a named place to express this policy:

```yaml
scope:
  id: cave
  materialization:
    policy: mixed
    stable:
      locations: [cobble_crawl, pirate_lair]
      assets: [brass_lamp]
      fixtures: [grate]
      mobs: [wounded_pirate]

locations:
  cobble_crawl:
    name: In Cobble Crawl
    runtime_identity: { stable: true }
```

This is not a new graph primitive. It is an author/compiler signal that some
concepts must be materialized before first observation because other runtime
systems can refer to them. For example, the pirate and his current resting
location may need stable runtime identity so schedules, presence hints, and
inventory can refer to him. A dialog scene with the pirate does not need to
exist until the player chooses to talk; at that moment a handler/compiler can
create a scene shaped by the pirate's injury, fear, hostility, prior gifts, and
the current location.

A future world-bundle compiler can use the same materialization signal to
choose which concepts are pre-materialized inside an otherwise lazy graph.

Likely inference rules:

- locations referenced by scheduled mobs or events need stable runtime identity;
- mobs with pathing, schedules, inventory, or mutable state need stable runtime
  identity;
- holders of mutable offscreen assets need stable runtime identity;
- fixtures referenced by `through` exits need stable shared identity;
- timed assets or fixtures need stable identity if their clocks tick while
  offscreen.

This keeps offscreen simulation explicit without giving up StoryTangl's normal
ability to provision ordinary narrative branches on demand.

---

## What Is Out Of Scope For The First Spike

- A parser engine.
- A separate action, attempt, resolution, or ledger model.
- A full parser-IF object ontology.
- Zork-grade ambiguity, quantities, containers, supporters, daemons, or NPC
  routines.
- Importing Colossal Cave or Zork before the toy sandbox proves the shape.

Ambiguity and payloads can come later through `Action.accepts` and
`choice_payload`.

---

## Four-Room Toy Example

Scope: `tiny_cave_scope`

Locations:

- `road`
- `building`
- `cave_entrance`
- `inside_cave`

Links:

```text
road.east -> building
road.west -> cave_entrance
building.west -> road
cave_entrance.east -> road
cave_entrance.down -> inside_cave
inside_cave.up -> cave_entrance
```

State:

```text
world_turn = 0
inventory = []
grate_locked = true
grate_open = false
lamp_lit = false
inside_cave.light = false
```

Objects:

- `keys`: portable, initially in `building`
- `lamp`: portable, initially in `building`
- `leaflet`: readable, initially in `building`
- `grate`: lockable/openable, present at `cave_entrance`

Entry availability:

```text
inside_cave.available = grate_open
```

Visibility:

```text
scope.visibility_rules = [darkness]
darkness.when = not location.light and not player_has_lit_light_source
darkness.suppress_location_description = true
darkness.suppress_asset_affordances = true
darkness.suppress_fixture_affordances = true
```

The player can enter `inside_cave` after opening the grate, but without a lit
lamp the journal says only that it is pitch dark and local object choices are
hidden. The carried lamp still offers `Turn on lamp`; after it is lit, normal
room text and local object affordances return.

Scheduled event:

At `world_turn == 2`, if the player is at `road`, a traveler event appears.
If forced, it is an ordinary triggered action. If selectable, it is an ordinary
dynamic choice. Either way, it uses the same interaction payload as a
location-, mob-, asset-, or fixture-sponsored affordance.

Scope-level once event:

The scope donates `Take in your surroundings` to all four locations. The event
targets an `orientation` block, returns to the originating location, and is
projected only while `orientation` has not been visited. Selecting it from any
location marks the shared target visited, so the event disappears everywhere in
the scope.

First acceptance tests:

- movement choices are generated from `links`
- target entry availability gates `inside_cave`
- fixture-gated exits stay unavailable until the fixture is opened
- `wait` advances `world_turn`
- a selectable scheduled event matches only at the requested time and location
- a scope-level once event can be selected from any location, return, and then
  disappear everywhere
- a role/provider concept can donate a sandbox event through the gathered
  namespace
- all output remains normal journal fragments and `ChoiceFragment`s
- replay of the same choices reaches the same state

---

## Legacy IF Import Direction

Colossal Cave and Zork should layer on top of this model by extracting compact
world facts:

- locations and links
- object placement
- object state
- object traits/components
- schedule/presence rules
- generated choice rules
- diagnostic response rules
- scoring rules
- original text artifacts

Ports should not require a new engine or a giant faithful reimplementation of
every source routine. They may require richer data extraction, more projection
rules, world-specific authority handlers, and transient actor support for
entities such as pirates, trolls, and grues.
