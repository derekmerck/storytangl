# tangl.vm — Design Notes

> Architectural intent, design decisions, and rationale for the canonical vm package
> of the StoryTangl narrative engine (v3.8 framework).
> This document describes the current v3.8 framework. The source packages are
> `tangl.core`, `tangl.vm`, and `tangl.story` (no version suffix).

---

## Position in the Architecture

VM is the execution layer. It adds temporal structure, context-dependent evaluation,
and traversal semantics on top of the timeless primitives core provides. The dependency
direction is strictly upward: vm imports from core, story imports from vm.

```
Service  → Lifecycle management, persistence, API
Story    → Domain semantics, narrative concepts
VM       → Temporal evolution, context-dependent evaluation   ← this document
Core     → Timeless primitives and mechanisms
```

**VM's defining characteristic is the phase pipeline.** Where core provides static
graph topology, vm provides the machinery that moves a cursor through that topology,
fires behavior at each step, and produces a deterministic, replayable output stream.
VM knows about time in the sense of *causal ordering* — phases have a defined sequence,
steps accumulate, the cursor has a history — but it knows nothing about wall-clock time
or narrative meaning.

### What VM Explicitly Does NOT Define

- Narrative concepts: scenes, characters, inventory, dialogue (Story)
- Domain-specific singleton types: weapons, clothing, animals (Story/World)
- Persistence backends, access control, session management (Service)
- Content rendering: text generation, image selection, audio synthesis (Story/Service)

VM provides the *contract* for how these things plug in, not their implementation.

### VM Module Map

```
tangl.vm
├── Resolution     → resolution_phase.py  (ResolutionPhase enum, causal ordering)
├── Factory        → factory.py           (TraversableGraph, TraversableGraphFactory)
├── Traversal      → traversable.py       (TraversableNode, TraversableEdge, AnonymousEdge)
│                  → traversal.py         (history queries: visit_count, call_depth, etc.)
├── Runtime        → runtime/frame.py     (Frame: one resolve_choice driver)
│                  → runtime/ledger.py    (Ledger: state across player actions)
│                  → runtime/causality.py (CausalityMode: clean/soft_dirty/hard_dirty)
│                  → ctx.py              (VmPhaseCtx protocol)
├── Provisioning   → provision/           (Requirement, Dependency, Resolver, Provisioners)
├── Dispatch       → dispatch.py          (on_*/do_* hook pairs for the phase pipeline)
│                  → system_handlers.py   (SYSTEM-layer behavior registrations)
└── Replay         → replay/              (Event, Patch, StepRecord, DiffReplayEngine)
```

---

## Component Design

### TraversableGraph / TraversableGraphFactory (`factory.py`)

VM adds one narrow factory layer above core eager topology expansion.

**`TraversableGraph`** is a `core.Graph` subtype carrying one extra field:
`initial_cursor_id`. This is traversal metadata derived from graph shape, not
session state. `Ledger` still owns the live cursor and cursor history.

**`TraversableGraphFactory`** subclasses `core.GraphFactory` and adds only two
behaviors after core materialization:

- resolve the default traversal entry via `get_entry_cursor()`
- validate traversal contracts with `assert_traversal_contracts()`

It also exposes `materialize_seed_graph(...)`, the VM-level public seam for
lazy seed-graph creation from an already-resolved template subset. This keeps
selected-path seeding in VM without introducing a second runtime factory type.

This keeps VM's authority surface small. Planning, replay, and causality stay
runtime behavior over a traversable graph; they are not separate factory
classes.

### ResolutionPhase (`resolution_phase.py`)

The canonical enumeration of pipeline stages, in causal order:

```
INIT → VALIDATE → PLANNING → PREREQS → UPDATE → JOURNAL → FINALIZE → POSTREQS
```

**Phase ordering is causal, not arbitrary.** Each phase has a defined semantic role and
runs in order from the incoming edge's `entry_phase`. A phase-resume can skip earlier
phases; a redirect follows its target with that edge's own entry policy. In particular,
PLANNING runs before PREREQS:

| Phase | Role | Aggregation |
|-------|------|-------------|
| VALIDATE | Is this movement legal? Gate on all-true. | all_true |
| PLANNING | Provision this node's frontier dependencies. | in-place; returns `None` |
| PREREQS | Auto-redirect? Container descent? | first_result → edge |
| UPDATE | Mutate state for arrival. | in-place; returns `None` |
| JOURNAL | Emit content fragments. | merge (all contributions) |
| FINALIZE | Commit step record, emit patch. | last_result → patch |
| POSTREQS | Continuation redirect? | first_result → edge |

**`trigger_phase` on effects and edges encodes causal intent.** `TraversableEffect`
carries a `trigger_phase` field (default `UPDATE`) so a single `effects` list covers both
arrival effects and departure effects without needing separate `entry_effects` /
`final_effects` fields. The system handler for UPDATE fires effects tagged UPDATE; the
system handler for FINALIZE fires effects tagged FINALIZE. Same mechanism, declared
intent at the data level.

Story authoring lowers Block `pre_effects` / `post_effects` into that same list with
UPDATE / FINALIZE annotations. The older Block `effects` spelling remains an UPDATE
alias; it is not a second runtime store.

**Phase is VM vocabulary; core knows nothing about it.** `ResolutionPhase` must not be
imported into `core`. This is why `HasAvailability`, `HasEffects`, and
`TraversableEffect` live in `vm.traversable` rather than `core.bases`, even though
they wrap core primitives (`Predicate`, `Effect`). See *Traversal Traits* below.

**Atomic pipeline, no split around input.** FINALIZE and POSTREQS run immediately after
JOURNAL — the player's next choice is recorded at the start of the *next*
`resolve_choice` call, not at the end of the current pipeline. This keeps the pipeline
atomic and simplifies replay: a step completes its applicable phases without waiting
for another input midway. Redirects and declared entry phases still control which
phases run.

### Turn atomicity and frontier timing

The [Open Links convergence contract](../../design/planning/AFFORDANCE_MODEL.md#assembly-gating-and-walking-convergence-contract)
names three operations: assemble declarations over a neighbourhood, gate existing
opportunities without graph mutation, and walk with explicit readiness and phase
entry. It is a design target, not a claim that every projector is consolidated.
Relationship effects are inputs to later assembly; they are not additional
projection engines. Setup and runtime breadth share the operation; frozen shape
additionally requires a closed construction boundary. Unchanged inputs preserve
bindings after re-entry or restore; changed inputs need reconciliation.

User interaction begins a turn; presentation of the next live frontier ends it. The
pipeline never blocks midway for more external instruction. A question that needs a
player answer is itself an end-of-turn choice surface; the answer begins another
complete cycle.

PLANNING establishes the topology of the next frontier. From the current node it
provisions the successor nodes, providers, dependencies, and actions that may be
selected next. Those successors must exist before they are presented: a disclosed
“note on the door” is either a fact on an already-provisioned provider or a durable
constraint that any remaining lazy realization must satisfy.

A lazily materialized edge carries its destination as a dependency. Planning requests
readiness for the current node's immediate destinations, including their containing
scopes. Outside that neighborhood, a viable unresolved destination requires readiness;
preview never creates it or evaluates its template as a namespace. Selection checks
payload and known source refusals, requests readiness, and validates the actual target
before pushing a call bookmark or moving. A source guard checked before readiness is
not evaluated again for that submission; structural attachment is rechecked after
assembly. An already-ready destination uses ordinary validation. A destination
refusal may retain dormant constructed shape. Readiness runs provisioning, not arrival
phases. This does not
provide rollback or a release policy for tentative scarce claims; crossing and call
completion remain separate work under #726 and #560.

UPDATE changes committed state after the frontier's shape is mostly settled. It may
lock or unlock already-provisioned doors, transfer custody, apply injury, change
relationships, or activate the selected successor. Availability and presentation then
interpret the provisioned frontier under that updated state.

UPDATE may create an entity when creation is itself a consequence, but the new entity
does not retroactively participate in a frontier assembled earlier in the same turn.
(Namespaces are gathered again after UPDATE, so values it changes are read; the
frontier's topology is not.) Ordinary interaction with it begins during the following turn's PLANNING.
If same-turn use appears necessary, the design has usually hidden another turn;
represent that as an automatic setup/continuation step instead.

A pre-materialized world does not waive this rule. Adding “one temporary sword”
directly during UPDATE because it is convenient bypasses the dependency/affordance and
provenance contracts just as surely as lazy story generation does. If the sword must
be a selectable or inspectable possibility this turn, provision it into the frontier.
If receiving the sword is the consequence of the selected action, create/transfer it
during UPDATE and expose its uses next turn.

JIT provisioning of the current node is an exceptional recovery path for startup,
out-of-order/debug traversal, stale derived frontier state, or explicit on-demand
projections such as a map. It is not the ordinary choice lifecycle.

A generic provisioning handler may skip constructing a resolver only when its
node has no provider-less dependency and no fanout work permitted by the current
shape policy. This is a dispatch-local fast path, not a viability judgement:
explicit previews, availability checks, triggered destinations, and every other
`on_provision` contributor still run through their normal callers.

```
user input
  → validate selected choice
  → provision next frontier
  → settle prerequisites
  → update committed state
  → journal and project live choices
  → return control to user
```

**Phases are recursively refinable symbols.** A phase is atomic at the contract
boundary but may be decomposed at the implementation boundary. At the VM level,
`UPDATE` is one causal symbol in the pipeline. Internally it may be refined into
selected-edge effects, node effects, and a domain-local update chain. That chain may
itself refine into smaller steps such as charge depletion, mob movement, schedule
advancement, or queue service completion. The same grammar-like rule applies to
`JOURNAL`: callers see `JOURNAL(ctx) -> fragments`, while the implementation may
gather content candidates, enrich them, and only produce concrete fragments during
the final composition step.

A refinement preserves the parent phase's entry and exit contracts, not every
intermediate representation. Private substeps may pass raw candidates, annotations,
tick events, receipts, or other domain-local shapes, but those shapes must not leak
across the parent boundary unless they are intentionally promoted into public
vocabulary. This is the boundary rule that makes recursive phase refinement useful
instead of turning the phase bus into a stack of incompatible private runtimes.

`PhaseCtx.injected_journal_fragments` is the promoted side channel for one common
cross-phase case: UPDATE-time work that needs to emit concrete journal fragments
during the same `follow_edge` pass. UPDATE handlers may append fragments there;
`do_journal` drains the list before normal journal render results are merged,
then sends the combined list through composition. This preserves generated order:
effect narration from UPDATE precedes JOURNAL-time rendering. Handlers must not
put such ephemeral render material in persistent entity `locals`. Injected
fragments should preserve the donor `source_id`; use the cursor id only when the
cursor genuinely composes new replacement prose.

Domain packages may therefore subdivide a VM phase with their own behavior chain,
provided the outer VM contract remains intact. For example, a sandbox package may
invoke `do_sandbox_tick` from an `on_update` handler after normal selected-edge and
node effects have run. That sandbox tick is not a new VM phase; it is a domain-local
refinement of UPDATE. If a mechanic truly must interleave earlier or later, it can
still register an ordinary `on_update` or `on_finalize` handler with explicit
priority, but that is an advanced phase-ordering decision and should be documented
at the call site.


### Traversal Contracts (`traversable.py`)

Adds the traversal contract to core's topology: which nodes the cursor can visit, how
movement works, and what container structure means for the pipeline.

#### TraversableNode

`TraversableNode` composes three vm-layer traits — `HasAvailability`, `HasEffects`,
`HasState` — plus core's `HierarchicalNode`:

**Leaf / container duality.** One class covers both cases. Container behavior activates
when `source_id` is set — no separate `TraversableLeaf` / `TraversableContainer`. When
the cursor arrives at a container, the system-level PREREQS handler detects `is_container`
and returns an `AnonymousEdge` to the source. The frame follows that edge normally, which
may itself trigger further descent. Nested containers descend recursively through normal
pipeline execution with no special mechanism.

**UUID-referenced source/sink.** Stored as `source_id` / `sink_id`, dereferenced through
the graph. Unlike the legacy `TraversableSubgraph` which created hidden `__SOURCE` /
`__SINK` nodes, v38 designates existing members as source and sink. Edges into the
container target the container itself; edges out of the container originate from the sink.

**Container entry projection.** `source_id` is the default entry, not the only possible
entry. A container may opt into re-entry policy by overriding `resolve_entry(ctx)`;
the built-in `HasContainerEntryProjection` surface supports a remembered `resume_id`
and ordered conditional entry rules. PREREQS descent calls `enter(ctx)`, which resolves
the active child and returns an ordinary `AnonymousEdge` to that child. This is still
one VM cursor: the bookmark is a continuation target, not a second cursor.

**Delegated enterability.** An edge targeting a container first checks the edge's own
availability, then the container boundary, then the resolved child's availability in a
derived context for that child. If a remembered resume target exists but is currently
unavailable, the container is unavailable; it does not silently fall back to an entry
rule or `source_id`. Malformed targets such as missing nodes or nodes outside the
container fail loudly at point of use.

**Sink reachability is analysis, not runtime availability.** `has_forward_progress()`
remains useful for static checks, tests, and authoring diagnostics, but live container
entry does not prove that the sink is reachable. Sandboxes, board tracks, games, and
re-entrant story hubs may intentionally loop, wait on schedules, or have no immediate
terminal path. Runtime enterability only asks whether the active entry can be entered
under ordinary VM rules; provisioning continues through the normal PLANNING path after
the descent commits.

**Provisionability preview is dependency-only and non-mutating.** During PLANNING,
container frontier viability delegates to the resolved entry target and asks whether
that target's open hard dependencies are already satisfied or have admissible offers
under `ctx.derive(cursor_id=resolved_entry.uid)`. This preview does not bind providers,
materialize templates, create dynamic edges, or prove full route solvability. Committed
traversal still provisions normally after PREREQS descent reaches the resolved entry.

**LCA-based movement.** Every cursor movement is `goto(target)` whose context
implications are determined by the lowest common ancestor (LCA) of source and target in
the hierarchy. The ancestor chain at any cursor position defines the complete resource
scope. `decompose_move(source, target)` yields `(exit_path, enter_path, pivot)` for
teardown/setup hooks. The namespace is always recomputed from `cursor.ancestors` rather
than maintained as a mutable stack — correctness over cleverness for MVP.

#### TraversableEdge

Wraps core's `Edge` with phase-control fields:

- `entry_phase` — which pipeline phase to start at when arriving via this edge. Return
  edges set `entry_phase=UPDATE` to skip VALIDATE/PLANNING on already-processed nodes.
- `return_phase` — marks this edge as a *call*. The frame pushes it onto the return
  stack before following, so the call is open for its whole traversal, and each phase
  context carries the open calls as `meta["call_stack_ids"]`. A call remains open while
  the callee offers an ordinary edge that its graph factory judges selectable for reader
  input. The VM factory's default is traversal availability; a Story `World` also admits
  viable selection-time provisioning. When the pipeline has no redirect and no selectable
  continuation, the frame pops the stack and follows `get_return_edge()` back to the
  predecessor at `return_phase`. Triggered edges are redirects, not selectable
  continuations. Popping an exhausted call runs the VM `complete_call` dispatch once
  with the original call edge as its caller. Completion is after the callee's last
  JOURNAL output and before the return edge reaches the origin's next PLANNING or
  presentation frontier. Completion fragments run through the current callee's normal
  JOURNAL composition fold after the callee's FINALIZE records, then commit before that
  return pipeline. A `complete_call` handler that returns a `ChoiceFragment` fails
  loudly before composition because completion has no selectable frontier. This is
  causal ledger traversal,
  not calendar time; it does not make a node's ordinary FINALIZE phase a whole-scene
  completion signal.
- `once` — offer this edge only until its successor has been visited, by any route.
  "Visited" is the ledger's cursor history, read through the phase context by
  `has_visited(node, ctx=ctx)`; a node's `_visited` locals are not consulted.
- `availability` — edge-local activation guards evaluated against the
  predecessor scope before successor entry availability is checked.
- `effects` — edge-local runtime effects applied to the successor/arrival
  node's namespace during UPDATE before node-local arrival effects fire.

**Call/return semantics are edge properties, not graph structure.** One edge UUID in the
graph serves as the call bookmark — there is no separate return-edge data structure.
`get_return_edge()` constructs an `AnonymousEdge` pointing back to the predecessor.

**Completion is separate from return disposition.** The rule above describes today's
exhaustion-based completion. An ordinary jump inside an open call does not discard
that call, so later exhaustion can still pop it. This does not establish correct
escape, restart or intended-ending semantics. The
[#560 completion checkpoint](https://github.com/derekmerck/storytangl/issues/560#issuecomment-7073304705)
owns explicit return, abandonment and ending policy as well as resume/re-entry.
Lexical scope exit must not silently unwind the stack. A shared return action would
resolve the active bookmark at execution, not store one caller in a reusable
declaration. Retirement must preserve
call edges that still-open bookmarks require, including persisted call-stack UUIDs.
No new completion or unwind behavior is implemented by this note.

The completion witness must include normal return, permanent escape and death/restart,
then a later terminal passage and JSON-restored continuation. Jumping to a start node
inside the same Ledger is not by itself a fresh run or a call-stack reset. An explicit
return alone also leaves unanswered how an abandoned call is released and whether
its completion hooks run; those decisions belong to #560.

**Exhausted-call completion is explicit, not node FINALIZE.** A node's ordinary
FINALIZE belongs to every traversal step, including an open multi-node callee; it does
not imply that a scene or subcall has ended. Only the frame's stack pop proves that the
current call has no selectable internal continuation. At that point the existing VM
dispatch registry runs `complete_call` with the persistent call edge as `caller` and
composes its fragments in the callee's JOURNAL context before following the transient
return edge. Completion runs before the exhausted callee hop's replay trace is sealed,
so its graph mutations belong to that terminal step's delta and state hash. The ledger
persists only the still-open call-edge UUIDs, so restore and replay reproduce the same
one completion per exhausted traversal without a second completion record or time state.

**Edge availability is action activation, not destination entry.** A door can publish
an "unlock door" action while locked, make that action activatable only when a key is
in the current scope, apply `door_locked = False` as an edge effect, and return to the
same location. The destination location's own availability still expresses whether
the cursor may enter that destination at all.

**Current edge effects are arrival-relative.** This makes a selected edge useful as
semantic sugar for "take this action, mutate the target context, then journal there."
For a re-entrant self-loop the source and target namespace are the same, so an unlock
action naturally updates the current location before it journals again. A separate
departure-relative effect surface may be needed later for actions that mutate the
source context while leaving it, such as "leave the west door unlocked behind you."
That should be explicit rather than inferred from the same `effects` list, because
edge direction otherwise becomes ambiguous.

**Selected-edge namespace shortcuts.** During traversal, the gathered namespace
includes `_edge`, `_predecessor` / `_p`, and `_successor` / `_s` when a selected edge
is known. `_p` primarily comes from the selected edge's predecessor, with cursor
history as a fallback for anonymous edges. This is intentionally an object shortcut,
not a predecessor namespace overlay. It lets an arrival-relative effect deliberately
reach back to the source node:

```python
_p.locals["door_locked"] = False
locals["entered_from"] = _p.label
```

If authored effects need the predecessor's fully assembled helper namespace later
for component-injected functions, add `_predecessor_ns` as an explicit contract with
clear sync-back semantics.

#### AnonymousEdge

Lightweight dataclass for transient traversal operations (prereq redirects, container
descent, return edges). No graph membership, no UUID, GC-friendly. `entry_phase` is
supported; `return_phase` is not — only persistent `TraversableEdge` instances with
stable UUIDs serve as call bookmarks.

**Same interface as TraversableEdge for Frame.** `frame.follow_edge` accepts
`AnyTraversableEdge = Union[AnonymousEdge, TraversableEdge]` so the pipeline machinery
never branches on edge type.

#### Traversal Traits (`HasAvailability`, `HasEffects`, `TraversableEffect`)

These live in `vm.traversable` rather than `core.bases` because they depend on
`ResolutionPhase`, which is VM vocabulary. The migration from core is deliberate:

**`HasAvailability`** — list of `core.Predicate` instances evaluated against a
namespace. `available(ns, ctx, rand)` tests own conditions. `available_for(other, ctx)`
tests against another entity's namespace, used by resolvers evaluating whether a
candidate satisfies a requirement and by `on_link` / `on_unlink` hooks on dependency
edges.

**`HasEffects`** — list of `TraversableEffect` instances partitioned and applied by
phase. `apply_effects(phase, ctx)` applies matching effects to own namespace.
`apply_effects_to(other, phase, ctx)` applies to another entity's namespace for
edge selection and dependency link/unlink hooks. `_sync_locals(ns)` writes changed
namespace values back to `self.locals`, and `apply_effects_to(...)` mirrors that
sync to the target's `locals` when present. This is an entity concern, not a
`RuntimeOp` concern: `RuntimeOp` knows only about the namespace dict.

**`TraversableEffect`** — wraps `core.Effect` with a `trigger_phase` field (default
`UPDATE`). The wrapper pattern follows the established ladder:
`Effect → TraversableEffect → StoryEffect` at successive layers. A single `effects`
list with phase annotation replaces v37's separate `entry_effects` / `final_effects`
fields.

**Duck-typed system handlers, not required inheritance.** System handlers check
`hasattr(caller, "apply_effects")` rather than `isinstance(caller, HasEffects)`. This
keeps `TraversableNode` free to compose traits without being forced into a specific MRO,
and makes traits accessible to story-layer node types that may have their own base
classes.


### Dispatch Hook Pairs (`dispatch.py`)

The phase pipeline exposed as `on_*` / `do_*` decorator and invocation pairs. Each pair
covers one pipeline stage plus the two cross-cutting helpers for namespace assembly and
requirement resolution.

**Pipeline hooks:**

| Decorator | Invocation | Phase |
|-----------|------------|-------|
| `on_validate` | `do_validate` | VALIDATE |
| `on_provision` | `do_provision` | PLANNING |
| `on_prereqs` | `do_prereqs` | PREREQS |
| `on_update` | `do_update` | UPDATE |
| `on_journal` | `do_journal` | JOURNAL |
| `on_finalize` | `do_finalize` | FINALIZE |
| `on_postreqs` | `do_postreqs` | POSTREQS |

**Cross-cutting helpers:**

| Decorator | Invocation | Purpose |
|-----------|------------|---------|
| `on_gather_ns` | `do_gather_ns` | Namespace assembly from caller/ancestor `get_ns()` + immediate dispatch |
| `on_resolve` | `do_resolve` | Offer override/filter during provisioning |

**`do_resolve` is a filter hook, not an addition hook.** Handlers return `None` to leave
existing offers unchanged, or `Iterable[ProvisionOffer]` to replace them. Provisioners
(Find, Template, Token) contribute offers *before* `do_resolve` fires in
`Resolver.gather_offers`. `do_resolve` is for late filtering, scoring adjustments, and
story-layer offer manipulation — not for generating new offer sources.

**Search-space discovery is authority-based, not dispatch-based.** `PhaseCtx`
delegates template, token, and media lookup directly to `graph.factory` /
world authority methods. The VM no longer exposes dedicated discovery hook
families for those search spaces, which keeps story/media vocabulary out of
the VM dispatch surface.

**Aggregation modes match phase semantics.** PREREQS and POSTREQS use `first_result`
(first redirect wins, subsequent handlers skipped). VALIDATE uses `all_true` (all
handlers must pass). JOURNAL uses merge (all handler contributions combined). PLANNING
and UPDATE execute all matching handlers but require `None` returns; their
effects are committed in place. These are not arbitrary choices — they
follow from what each phase does.

**Domain subphases use the same dispatch hygiene.** When a mechanics or story package
adds a local behavior chain inside a VM phase, use recognizable phase-bus vocabulary:
an `on_<domain_event>` registration surface, a `do_<domain_event>` invocation surface,
boring handler signatures such as `(*, caller, ctx, **kw)`, explicit `Priority`, and a
documented return shape. Name the chain after the domain event, not the first current
consumer: `sandbox_tick` is healthier than `charge_update_loop` because charges, mobs,
schedules, hazards, and queues can all be tick consumers. Avoid private context types,
private ledgers, private fragment hierarchies, and hidden output channels. If a
domain-local refinement gains a second non-domain consumer, promote the generic piece
intentionally rather than letting one package own a framework concept by accident.

**`AggregationMode` will drive a hook factory.** Each `do_*` function currently
hardcodes its own fold call. The intent is to replace this copy-paste with a table of
`(task_name, agg_mode)` pairs driving a single `_make_do_hook(task, agg_mode)` factory.
`CallReceipt.aggregate(mode, *receipts)` is the bridge; `AggregationMode` in
`core.behavior` is the vocabulary. This refactor reduces ~15 near-identical function
bodies to a declaration table. It is deferred past MVP but the vocabulary is already in
place.


### Phase Context (`runtime/frame.py` — `PhaseCtx`)

The dispatch context for one `follow_edge` invocation. Created fresh at each cursor hop;
discarded when the hop completes.

**Registry assembly stays explicit at call time.** The `do_*` helpers dispatch through
`vm_dispatch`; `PhaseCtx.get_authorities()` contributes only *additional* registries.
If the graph exposes `get_authorities()`, those registries are appended in declaration
order. Frame and Ledger may also inject populated local registries explicitly for one
call path via `PhaseCtx.local_authorities`. This keeps story/world registries automatic
while preserving narrow local override seams without ambient per-instance discovery.

Authority producers follow Core dispatch's object-identity deduplication (#514):
first occurrence wins only for the same object, not an equal value or shared UID.
`PhaseCtx` keeps its BehaviorRegistry filter and reads graph/local sources afresh
on every call. Assembly performs no value comparison/hash or serialization; later
dispatch/replay semantics are unchanged. See Core's Behavior & Dispatch contract.

**Template scope discovery is factory-authority-first.** `PhaseCtx.get_template_scope_groups()`
delegates to the bound graph factory when it exposes `get_template_scope_groups(...)`
and otherwise falls back to the factory's template registry. Token catalogs and media
inventories use the same authority pattern through `get_token_catalogs(...)` and
`get_media_inventories(...)`.

**Namespace is cached per-node per-context.** `get_ns(node)` delegates to
`do_gather_ns` on cache miss, caches the result by node UID. `do_gather_ns` uses a
two-phase model: (1) caller + ancestors contribute via `get_ns()`, (2) immediate-caller
dispatch contributors add runtime/context layers. Different nodes during the same
pipeline pass (cursor, frontier nodes during PLANNING, ancestors during condition
evaluation) each get their own cached namespace. The cache is discarded after UPDATE
and FINALIZE: JOURNAL renders what UPDATE changed, and the node's own triggered
continues read what UPDATE and FINALIZE changed. That is what the split between the two
is for -- state for arrival in UPDATE, which the content then describes, and bookkeeping
after the content in FINALIZE. This is the usual division of responsibility, not a
prohibition on intentional, policy-owned JOURNAL mutation during committed realization;
opt-in concept introductions are one example. A DEBUG-only before/after graph hash
is diagnostic and does not reject or undo such changes. The cache dies with the PhaseCtx.

**Visit-history queries resolve stable node references.** The VM namespace exposes
`visited(ref)`, `visit_count(ref)`, and `steps_since_visit(ref)` through one resolver
for a `TraversableNode`, UUID, qualified path, identifier, or label. Unknown references
retain the query-specific empty result: `False`, `0`, and `-1`, respectively.
`steps_since_visit` counts cursor-history edge follows since the most recent visit: it
is `0` at the referenced current node, positive for an earlier visit, and `-1` when
never visited. It is not elapsed sandbox time or `Ledger.turn`. Caller-relative
`node_visited`, `node_num_visits`, `node_steps_since`, and `is_first_visit` remain
available for arrival-local effects and rendering. `history(**criteria)` asks the
questions those cannot: it is a `Selector` over the visited nodes, one entry per visit,
oldest first, so a condition can ask which scene came last or how many visits carried a
tag, instead of an effect writing a key that restates the history. All of these are
uncached views over the ledger's existing cursor history, so persistence, rollback, and
replay need no secondary visit index.

**Child runtime contexts come from `PhaseCtx.derive()`.** Provisioning and
post-materialization validation sometimes need a `PhaseCtx` scoped to a different cursor
without losing tracing, RNG, dirty callbacks, or local authorities. The supported path is
`ctx.derive(cursor_id=..., graph=..., meta_overrides=...)`, which carries forward shared
runtime identity/config state while intentionally resetting per-pass caches and nested
dispatch result buffers. Manual field-plucking is not part of the contract.

**Namespace handlers must not call `get_ns` for the node they're building.** That
would cause infinite recursion. Use handler priority ordering instead — a handler that
needs a partial namespace can register at a later priority and rely on earlier handlers
having already contributed their portions.

**Seeded randomness for deterministic replay.** The Frame seeds its `_random` from
`hashing_func(graph.value_hash(), cursor.uid, step_base)` in `__post_init__`. The seed
is deterministic from graph state + position + step, so replaying the same sequence of
choices produces the same random outcomes. `ctx.get_random()` exposes the shared RNG;
`rand` is threaded through `RuntimeOp.eval/exec` and `HasAvailability.available` as
`rand: Random | None`. Passing `rand=None` preserves backward-compatible behavior
(expression has no `rand` available).

A seeded draw repeats only while everything before it in the frame draws the
same way. A draw that decides the frontier must be a fact instead: Story's
settled draws (`Block.draws`, see `story/STORY_DESIGN.md`) roll once per visit
during PLANNING and keep the value at a derived address, so later planning reads
it and the RNG is not consulted again.


### Frame (`runtime/frame.py`)

**Owned requirement kind references survive JSON.** At the owning
`HasRequirement.requirement` (including Dependency/Affordance) and
`Fanout.requirement` constructor fields, an explicit string `has_kind`
reference resolves through the existing loaded-Entity class lookup used by graph
constructor restoration. Unknown/unloaded references raise; no modules are imported,
arbitrary strings/fields are not self-cast, and live Requirement objects keep their
existing matching semantics. This narrow repair lets unresolved lazy destinations
resolve after graph/Ledger constructor form plus actual JSON restoration. It adds
no serializer or general class-coercion pipeline. Both owners reuse one explicit
restoration routine; Fanout retains its distinct multiple-provider API and semantics.

Drives one `resolve_choice` call: a sequence of `follow_edge` steps through the graph
until the pipeline reaches a selectable continuation, or a terminal unwinds the return
stack and that stack is exhausted.

**Frames are ephemeral.** Created by Ledger for each player action, consume edges,
produce output into `output_stream`, then discarded. Their output is deterministically
reproducible from graph state and the chosen edge.

**`follow_edge` is the unit of work.** Each call: (1) prepares the hop and validates
the incoming edge, (2) advances cursor and builds a fresh PhaseCtx, (3) runs the full
phase pipeline VALIDATE→POSTREQS, and (4) returns any redirect edge or `None`.
`resolve_choice` remains an explicit loop over returned edges, selectable-continuation
boundaries, and return-stack unwind;
the VM keeps this bus concrete rather than hiding it behind a generic phase-spec table
because redirect capture, tracing, and return-edge resumption are part of the runtime
contract.

**Payload guard precedes admission.** Frame merges authored/submitted payload once,
then calls the edge's typed `validate_payload(payload)` hook when VALIDATE is enabled.
VM edges default to accepting it; higher layers own their payload vocabulary.
Only then may a selected persistent edge provision a missing destination, followed
by the ordinary destination-dependent VALIDATE chain exactly once. Automatic edges
retain their existing planning-time provisioning policy. The hop's before-snapshot
precedes lazy admission so its delta includes newly admitted members and bindings.
This is not a general rollback or failure-atomicity guarantee for later validation.

**Selectability is factory policy.** `TraversableGraphFactory.is_selectable_edge()`
defaults to `edge.available(ctx=ctx)`. A higher-layer factory may refine that decision
without VM importing its vocabulary; `World` uses the same Story policy that publishes
available `ChoiceFragment` values, including viable lazy destinations.

**POSTREQS decides live choice publication.** JOURNAL and FINALIZE both execute before
POSTREQS, but Frame collects their records until that single POSTREQS dispatch finishes.
If it redirects, Frame drops only `ChoiceFragment` records from the intermediate cursor
before appending the batch, so a client never receives controls it cannot select. This
does not add a phase or repeat POSTREQS; content and FINALIZE records keep their normal
causal order.

**`output_stream` is an `OrderedRegistry`.** Fragments (JOURNAL) and patches (FINALIZE)
are appended to a shared `OrderedRegistry`. The registry's append-only, seq-ordered
semantics ensure the output is total-ordered and reproducible.

**Step counter is absolute.** `step_base` carries the ledger's `cursor_steps` at frame
creation. `ctx.step = step_base + frame.cursor_steps` gives the absolute step number
at any point, which appears in records and is used for replay slicing.

**`cursor_trace` and `redirect_trace` for diagnostics.** The trace lists accumulate
during `resolve_choice` for debugging infinite redirects and softlock analysis. They are
not persisted — diagnostic instrumentation only.


### Ledger (`runtime/ledger.py`)

Persistent state across player actions. Where Frame is ephemeral, Ledger is durable.

**Ledger owns the cursor, return stack, and step count.** Frame borrows these for the
duration of a `resolve_choice` call and returns them (mutated) when done. Ledger is the
authoritative source of "where are we."

**Ledger creates Frames, not the other way around.** `ledger.resolve_choice(edge)` builds
a Frame from current ledger state, runs it, validates the resulting return stack, and
writes back cursor, trace, and step counters through small sync helpers. Callers never
construct Frames directly.

**Two ways to move the cursor: do and jump (#757).**

- *Do*: `Ledger.resolve_choice(edge_id)` resolves a choice the story offered. Before
  any frame runs, the ledger refuses an edge whose predecessor is not the current cursor,
  or one that is an automatic continuation (`trigger_phase` set). The error points at
  jump. While a call is open the cursor is the callee, so the callee's own choices pass.
  Hidden or unavailable choices are refused later, by availability during VALIDATE.
  The purpose is logical consistency, not security: a story only advances by a choice it
  actually offered.
- *Jump*: `Ledger.jump_to_node(node_id)` is any digressive cursor move: a developer
  goto, a bespoke client's own navigation, a backdoor to chapter 2. It enters the target
  through `Frame.goto_node`, so the destination is provisioned just in time, and commits
  like a choice (step records, graph commit, snapshot cadence), except that its steps
  record `was_choice=False` and `choice_steps` does not move. A jump is *forced*; see
  Causality Modes. A jump bypasses only the target's availability: `goto_node` enters
  through an `AnonymousEdge` at PLANNING, skipping VALIDATE. Everything after that is
  the target's ordinary pipeline. Its PREREQS and POSTREQS redirects are followed, and
  UPDATE, JOURNAL and FINALIZE run. Skipping redirects is not supported; it would need a
  stop-before-phase counterpart to `entry_phase`, on the call/return side. `Ledger.enter_node(node)` is the same entry without the forced mark,
  and is how a fresh story enters its initial cursor. Service exposes jump as
  `story.jump`, a client operation, and the CLI dev command `goto_node` calls it.

**A step that fails is not recovered.** There are three kinds of failure, and only the
first two are expected:

- *Refused before the frame:* an off-cursor edge, an automatic continuation, or an
  unknown edge or jump target. Nothing has changed yet.
- *Refused at VALIDATE:* an unavailable choice. Effects have not run, but provisioning
  may already have added shape for the destination, such as a lazily materialized block.
  That residue is intended: shape changes belong to provisioning and stay repeatable.
  `test_refused_lazy_entry_roundtrips_before_replay` pins it.
- *Raised mid-frame:* an effect, handler or render that throws, the depth limit, or a
  handler meeting input it cannot handle (for example, a reusable page entered without
  the payload it expects). This is an engine or content bug, not an outcome to recover
  from cleanly. The ledger does not commit the step: there is no settled step record, no
  cursor move, and no counter change. A failed frame is not an untouched stream, though.
  The frame writes into the ledger's output stream as it goes, so hops that completed
  before the failure leave unsettled `StepRecord`s and their journal fragments. The graph
  also keeps whatever the partial frame mutated, and there is no transaction to roll back.
  What survives depends on storage. The Service writes a session back only when the call
  succeeds, so serialized storage (JSON and the like) drops the failed step entirely.
  Native in-memory storage hands out the live ledger, so the partial records and graph
  mutations stay. A jump's own forced bookkeeping is the one exception kept tidy: it is
  written only after entry succeeds. To resume cleanly, reload a serialized copy. Rolling
  back to the current step does not help: the failed frame left `cursor_steps` where it
  was, so `rollback_to_step` sees nothing to do. Only a rollback to an *earlier* settled
  step rebuilds the graph and truncates the leftovers, at the cost of that step.

**Event sourcing via OrderedRegistry.** Ledger's output accumulates in a single
`OrderedRegistry` across all frames. Replay slices this registry by step range and
re-executes fragments to reconstruct any point-in-time state.

**Journal retrieval is one bounded slice primitive.** `Ledger.get_slice()` returns
fragments in the half-open step span `[since_step, until_step)`, with optional
`Selector` filtering; `get_journal()` is compatibility sugar over that primitive.
Retrieving committed fragments is observational: it does not realize JOURNAL or
repeat its policy effects. Service reads and transport project those stored results.
Higher-level reads compute bounds and then call the same primitive: `get_current_update()`
uses the most recent resolution watermark, bookmarks resolve to a marker step, and
section-style reads run from one marker to the next compatible marker or the current
step. Section/book/scene names are data, not VM enums. A container may opt into automatic
section markers by setting `locals["section_type"]` plus optional `section_name` and
`section_path`; the ledger writes those markers as ordinary stream fragments when the
container-entry hop commits. Markers are points, spans are computed views.


### Provisioning (`provision/`)

The frontier constraint satisfaction system. Provisioning answers: "what entities does
the cursor need in its scope, and how do we find or create them?"

The conceptual vocabulary — the **open link** as the planning primitive, the
dependency/affordance duality (same object, opposite fixed endpoints), fanout as a
cardinality/rule-generation mode, the planning matrix, and the distinction between
admission (projection-time) and live availability (use-time) — is canonical in
`docs/src/design/planning/AFFORDANCE_MODEL.md`. This section documents the VM
implementation surface of that model.

#### Requirement and Dependency

`Requirement` is a `Selector` with provision metadata. Because it inherits Selector, a
Requirement IS a query — `requirement.satisfied_by(entity)` is `selector.matches(entity)`.
This means the same callable-attribute convention that powers `Selector.matches` also
powers requirement satisfaction checking, and `requirement.filter(entities)` returns all
entities satisfying the requirement out of an iterable pool.

`Dependency` is a graph edge that records the resolved provider. Before resolution,
`dependency.provider_id` is `None`. After resolution, it points to the winning entity's
UID. Dependency edges participate in the graph topology — they are real `Edge` subclasses
stored in the graph, not ephemeral data structures.

#### Provisioners

Provisioners are stateless or lightly-stateful objects that generate `ProvisionOffer`
instances for a given requirement. Three symmetrical provisioner types cover the three
fundamental resolution strategies:

| Provisioner | Source | Policy | Distance |
|-------------|--------|--------|----------|
| `FindProvisioner` | entity_groups from graph | EXISTING | location distance |
| `TemplateProvisioner` | `ctx.get_template_scope_groups()` | CREATE | scope distance |
| `TokenProvisioner` | `ctx.get_token_catalogs(requirement=...)` | CREATE | 0 |

**Provisioners are not registered — they are called.** `Resolver.gather_offers` calls
each provisioner directly before `do_resolve` fires. This is intentional: provisioners
are offer *sources*, not offer *filters*. The hook (`do_resolve`) is for late
manipulation of the already-assembled offer list, not for contributing new sources.

**Distance encodes scope proximity.** `FindProvisioner(values=entity_group, distance=i)`
encodes how far from the cursor this group of entities lives. Distance 0 is the cursor
itself; distance 1 is the immediate parent scope; higher distances are further ancestors
or global scope. `ProvisionOffer.priority` is adjusted by distance so closer providers
naturally rank higher in offer selection.

#### TokenProvisioner

`TokenProvisioner` integrates singleton catalog discovery into the standard offer
pipeline. It is a thin source/filter/offer loop:

```python
# Resolver-side discovery
catalogs = ctx.get_token_catalogs(requirement=requirement)
offers = TokenProvisioner(catalogs=catalogs).get_dependency_offers(requirement)
```

Each catalog wraps one singleton type (`TokenCatalog.wst`) and matches only its explicit
members (`catalog.find_all(selector=...)`). For each match, TokenProvisioner yields a
`CREATE | TOKEN` offer whose callback mints
`Token[wst](token_from=instance.label, ...)`.

Token creation is always treated as synthetic provisioning. Existing token entities on
the graph are still discovered by `FindProvisioner` like any other entity. Once bound,
a token resolves its definition through an authoritative factory catalog when one is
declared for its type; a miss there does not fall back. Token types without a factory
catalog remain unscoped and may use the process-global singleton fallback.
Update/clone composition excludes TOKEN offers by policy.

#### Offer Selection

`Resolver.gather_offers` assembles all offers from all provisioners plus `do_resolve`
filtering, then applies `_allowed(offer)` filtering against `requirement.provision_policy`.
The first (highest-priority) allowed offer wins and its `callback()` is invoked to
materialize the provider.

`ProvisionPolicy` flags encode the selection contract: `EXISTING` (find an existing
entity), `CREATE` (clone/mint a new one), `STUB` (debug/preview fallback, only when
stubs are allowed), `TOKEN` (specifically a singleton token). Requirements can restrict
which policies are acceptable.

`Resolver.preview_requirement()` and `Resolver.preview_frontier_node()` expose the
non-mutating side of the same contract. They gather and filter admissible offers, then
report viability without invoking offer callbacks, binding dependency providers, or
creating topology. Container entry projection uses this path to hide an entry whose
active child has unsatisfied hard requirements that cannot currently be provisioned.

**Selected-path runtime materialization.** When a CREATE or CLONE offer is
accepted for a traversable requirement, resolver may need to build missing
structural prefix segments before binding the final provider. The supported
contract is selected-path-safe rather than a general recursive planning system:

- missing intermediate segments are materialized, attached, post-materialized,
  and validated one by one before the final provider is bound
- newly created providers are post-materialized and validated before dependency
  binding completes
- preview checks the same selected-path contract through story-provided preview
  hooks, but remains pure and must not mutate graph state

Story owns the domain-specific postconditions for authored topology and
container-entry behavior; VM owns the offer-selection, chain execution, and
validation order that makes those postconditions hold at commit time.

Post-materialization hook failures are fatal ``MaterializationError`` exceptions,
with the original error preserved as their cause. They are not ordinary candidate
rejections and must propagate to the caller. Materialization is not transactional:
the failing graph may already contain attached or wired entities and must be
discarded, not retried. This does not change normal runtime-validation rejection.

#### Causality Modes (Debug/Preview Traversal)

Runtime context carries a monotonic causality mode:

- `CLEAN`: normal authored traversal assumptions hold. Bounded `inspect` reads do not
  change this mode.
- `SOFT_DIRTY`: the record contains forced moves (a jump) or explicit non-structural
  debug mutations (`check`, `apply`). It is no longer reproducible from choices alone,
  but authored rules still apply: availability runs, and STUBs are not linked
  automatically.
- `HARD_DIRTY`: a forced unavailable traversal, an accepted unresolved `STUB`, or an
  explicit structural mutation broke the causal chain. Availability becomes permissive,
  and STUB linking is allowed automatically. A jump never sets this mode; it stays
  reserved for those cases and for a future explicit debug mode.

**A jump is forced.** "Forced" means only "this result can't be reproduced
deterministically from choices": a debugging fact about the record, not a change to the
rules. `Ledger.jump_to_node` writes it in three places:

- the target node gains the `forced` tag, assigned before the frame runs so it lands in
  that step's graph delta, and survives JSON restore and rollback;
- a `ForcedJumpRecord` names the target (`cursor_id`), one per jump. It is stamped at the
  jump's first traversal step, the jump's update boundary. Rollback to a jump restores that
  boundary, so the current update holds only the jumped page. Rollback to before a jump
  truncates the record along with the jump's steps and tag;
- the session moves `CLEAN` → `SOFT_DIRTY`, recorded once as a
  `CausalityTransitionRecord`. A later jump writes another `ForcedJumpRecord`, but no
  transition record, because the mode does not change.

All three are written only when entry succeeds. A jump whose entry raises leaves no tag,
record or mode change behind. The causality mode itself is session-wide and is not
rolled back.

The jump provisions its target with ordinary rules (`allow_stubs=False`). A client using
jump for legitimate client-space fan-out would deserve no mark; that refinement is
deferred until it matters.

The low-level `Frame.goto_node()` method is also used for ordinary initialization
(`Ledger.enter_node`), so calling it does not itself define a dirty transition.
Transitions are append-only audit records in the ledger output stream via
`CausalityTransitionRecord`.


### Authority Chain and Back-Pointer Aliasing

The authority chain is the mechanism by which world-specific registries participate in
vm-level dispatch without any direct dependency between vm and world.

**The full pointer chain:**
```
item.registry          ← RegistryAware back-pointer (core)
item.registry.factory  ← registry's owning factory/world
item.graph             ← GraphItem alias for item.registry
item.graph.factory     ← same as registry.factory, via graph
item.story             ← StoryItem alias for item.registry
item.story.world       ← StoryGraph.world (= story.factory)
```

All of these are the same underlying pointer walking through aliases defined at each
layer. Higher-layer code uses the ergonomic alias; lower-layer code uses the canonical
name. Nothing new at the vm layer — vm just consumes `ctx.graph` and
`graph.get_authorities()`.

**`PhaseCtx.get_authorities()` is the authority aggregation point.** It calls
`graph.get_authorities()` for environment-level registries and appends any explicit
local registries supplied by the current Frame or Ledger. Authority dispatch is
therefore automatic for graph-owned registries, while local experimental or audit
registries remain opt-in per call path.

**Four world manager types, one authority pattern.** A complete world provides:

| Manager | Authority hook | VM consumer |
|---------|---------------|-------------|
| `DomainManager` | registers handlers directly | fires through normal dispatch |
| World/factory template providers | `World.get_template_scope_groups(...)` | Template search-space discovery |
| World asset/domain providers | `World.get_token_catalogs(...)` | Token catalog discovery |
| World/media providers | `World.get_media_inventories(...)` | Media inventory discovery |

Template scope groups, token catalogs, and media inventories now come from the
graph/factory authority chain, so the VM stays ignorant of world/facet plumbing
details without carrying story/media-specific dispatch tasks.


### System Handlers (`system_handlers.py`)

SYSTEM-layer behaviors registered at module import time on `vm_dispatch`. These are the
built-in VM behaviors that run for every node regardless of story content.

**System handlers are duck-typed, not type-gated.** Each handler checks for the relevant
method via `hasattr(caller, "method_name")` rather than `isinstance(caller, SomeTrait)`.
This means:
- Any node class that exposes `apply_effects` participates in effect dispatch
- No required inheritance from `HasEffects` — composition by convention
- Story-layer node types with their own base classes can opt in by implementing the method

**Two-phase effect dispatch:**

```python
@on_update
def apply_runtime_effects(*, caller, ctx, **kw):
    if hasattr(caller, "apply_effects"):
        caller.apply_effects(phase=ResolutionPhase.UPDATE, ctx=ctx)

@on_finalize
def apply_final_runtime_effects(*, caller, ctx, **kw):
    if hasattr(caller, "apply_effects"):
        caller.apply_effects(phase=ResolutionPhase.FINALIZE, ctx=ctx)
```

UPDATE effects fire on arrival. FINALIZE effects fire on departure/commit. The
`trigger_phase` field on `TraversableEffect` determines which handler fires it.

**Container descent is a PREREQS handler.** When the cursor arrives at a container node
(`is_container=True`), the system PREREQS handler calls `node.enter(ctx)` and returns
the resulting `AnonymousEdge`. The frame's PREREQS aggregation is `first_result`, so
this redirect is followed and the pipeline re-runs at the resolved entry node. Nested
containers descend recursively through normal pipeline execution, each resolving its
own active entry.

**Dynamic frontier refresh.** Domain packages that project dynamic choices during
PLANNING or after a relevant UPDATE must treat those edges as ephemeral affordances. Before rebuilding, a provider
clears only the previous dynamic edges it generated for that owner node. This is
**cleanup ownership**, a compound key: scope to the owner node's `edges_out`, then
match a discriminator tag set. Discriminators across projector families are mutually
non-subsuming (a subset antichain — families intentionally share tags such as
`dynamic`), not set-disjoint; the per-family discriminators and the contract are
documented in the audit table of `docs/src/design/planning/AFFORDANCE_MODEL.md` and
pinned by invariant tests in `engine/tests/mechanics/test_sandbox_architecture.py`.
Re-entering a hub, game, or sandbox location therefore recomputes the local frontier
from current state instead of relying on stale generated paths. The pattern itself —
phase-local creation of ordinary `Action`s from a scoped source, with explicit
admission, payload, availability, projection, and cleanup — is named **dynamic action
projection** in that doc.


---

## Cross-Cutting Design Decisions

### Why Dispatch Cannot Bootstrap Itself

The authority chain (`graph.get_authorities()` → `[story_dispatch, world_registries]`)
must be assembled before any dispatch call fires. This means the assembly mechanism
cannot be a dispatch hook. `PhaseCtx.get_authorities()` uses
`getattr(graph, "get_authorities", None)` — a plain duck-type check — for exactly this
reason.

This is a fundamental structural constraint: **you cannot use dispatch to assemble the
dispatch chain.** Any future redesign of the authority pattern must respect this.
`Graph.get_authorities()` is the correct primitive precisely because it is a method
call, not a hook invocation.

### Deterministic Replay as a Core Invariant

Every source of non-determinism in the VM is either eliminated or seeded:

- `random` is seeded from `hashing_func(graph.value_hash(), cursor.uid, step_base)`
- Offer selection is deterministic given a fixed offer list. The canonical
  `offer_sort_key()` ends with the offer creation sequence, which provides a
  stable final tie-break after policy, scope, caller distance, exact-kind,
  specificity, and priority ranking.
- Namespace assembly is deterministic (ancestor chain is a tree, traversal order is fixed)

Replay works by re-running `resolve_choice` with the same sequence of chosen edges
against the same initial graph state. The seeded RNG ensures random effects produce the
same outcomes. The ordered output stream accumulates replay-stable records.
A jump is not a choice, so re-choosing cannot reproduce it. Rollback restores a jumped
record from its checkpoints and stored deltas, and its `ForcedJumpRecord`s mark where
choice replay stops being sufficient.

**`rand=None` is backward-compatible in RuntimeOp.** Expressions that don't use `rand`
are unaffected by whether a seeded `Random` is injected. Expressions that do use `rand`
must be written to expect it — if they call `rand.random()` and `rand` is not injected,
they will get a `NameError`. This is intentional: non-deterministic expressions should
be explicit about their randomness.

### The Wrapper Inheritance Ladder

Every vm-layer concept wraps a core primitive rather than modifying it:

```
core.Edge           topology endpoints
  vm.TraversableEdge    + entry_phase, return_phase, once
    story.Choice          + narrative metadata, label, availability label

core.Effect         serializable expression
  vm.TraversableEffect  + trigger_phase
    story.StoryEffect     + narrative context helpers (future)

core.Predicate      serializable boolean expression
  (used directly in vm.HasAvailability — no phase annotation needed)
```

This pattern keeps each layer's additions local, prevents upward imports, and gives
authors a consistent inheritance ladder to extend. A story author who wants a custom
edge type with narrative-specific fields subclasses `Choice`, not `TraversableEdge`.
The vm machinery sees `TraversableEdge` (via `isinstance` or duck-type) and behaves
correctly.

### Search-Space Discovery: Authority-Native, Not VM-Wired

Resolver performs search-space discovery by calling the runtime context:

- `ctx.get_template_scope_groups()`
- `ctx.get_token_catalogs(requirement=req)`
- `ctx.get_media_inventories(requirement=req)`

World/factory authorities decide where that data comes from (story lineage maps,
world fields, asset/resource managers, mod systems). The VM contract is only
"typed context in, normalized registries/catalogs/inventories out."

This keeps provisioning extensible without adding VM-specific integration points
for each new story/media search space.

### Availability vs. Existence

The system distinguishes between *existence* (a choice is structurally present in the
graph) and *availability* (the choice can currently be offered to the player). Renderers
receive the complete choice list with availability flags; the decision to hide unavailable
choices entirely vs. showing them grayed-out is a presentation concern, not a VM concern.

This separation prevents anachronistic content problems where future states would appear
before they should be visible. The VM creates all structurally possible choices via
`edges_out`, marks their availability via `HasAvailability.available(ns=ctx.get_ns(node))`,
and passes the annotated list to the renderer. The renderer decides presentation.

---

## v37 → v38 VM Migration Summary

| Aspect | v37 | v38 | Rationale |
|--------|-----|-----|-----------|
| Effect lists | `entry_effects` / `final_effects` (two fields) | `effects: list[TraversableEffect]` + `trigger_phase` | Single list, phase declared on the effect |
| Availability/Effects location | `core.bases.HasAvailability`, `HasEffects` | `vm.traversable.HasAvailability`, `HasEffects` | Phase vocabulary is VM, not core |
| Token provisioning | token helpers in core | `TokenProvisioner` in vm | Provisioning is context-aware; core is timeless |
| Template discovery | Graph/facet call-chain wiring | `ctx.get_template_scope_groups()` via factory authority | VM no longer knows world internals |
| Catalog discovery | Explicit wiring / polling APIs | `ctx.get_token_catalogs()` via factory authority | Unified discovery contract across search spaces |
| System handlers | Self-registering mixins via `@on_update` on class body | Module-level `@on_update` with `hasattr` duck-type | No import side effects on dispatch registry |
| Phase dispatch | Manual aggregation per `do_*` function | `AggregationMode` table driving factory (planned) | Eliminate copy-paste; aggregation mode is data |
| Provisioner registration | Implicit (attached to context) | Explicit call in `gather_offers` | Clear source of truth for what generates offers |
| RNG | `Random()` on each use | `ctx.get_random()`, seeded from graph state | Deterministic replay |
| Namespace | Rebuilt per expression | Cached per node per PhaseCtx, discarded after UPDATE and FINALIZE | Performance; each phase reads the state the phases before it left |
| Container descent | `enter()` / `exit()` methods | `enter()` only; ascent via normal edge/stack | Ascent is not a node operation — it's a pipeline continuation |
| TraversableSubgraph | Synthetic source/sink nodes with auto-wired edges | `source_id` / `sink_id` on existing members | No hidden graph pollution |

---

## Architectural Principles at the VM Layer

### Policy-Free Execution Mechanics

VM defines *how* the pipeline runs, not *what* it does. System handlers provide the
built-in VM behaviors (container descent, effect application, namespace contribution).
Story handlers provide narrative behaviors (content emission, character state). World
handlers provide domain behaviors (token catalog lookup, media provisioning). None of
these require vm to know anything about story concepts.

### Context as the Integration Surface

`PhaseCtx` is the integration surface between vm mechanics and application policy.
Everything vm needs to run is accessible through ctx: registries, namespace, graph,
randomness. Everything application layers need to inject is provided by implementing
the ctx protocol. Neither side knows the other's internals.

### Offers as a Decoupling Mechanism

Provisioners, offers, and selection policies decouple *finding* providers from *choosing*
among them. A provisioner knows how to generate candidates; it knows nothing about
which candidate will win. Selection policy (`provision_policy`, `priority`, `distance`)
is data on the offer, not logic in the provisioner. This means selection strategy can
evolve (scoring, player preference, author hints) without touching provisioner code.

### Correctness Over Cleverness

For MVP, the namespace is always recomputed from `cursor.ancestors` rather than
incrementally maintained. Container descent recurses through normal pipeline execution
rather than being a special mechanism. These are intentional choices: correctness is
established first; optimization (incremental namespace, descent memoization) is
deferred until profiling identifies actual bottlenecks.

---

*See also `CORE_DESIGN.md` for the timeless primitives vm builds on. Companion design
notes for `tangl.story` and `tangl.service` will follow the same pattern.*
