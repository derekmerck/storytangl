# tangl.story — Design Notes

> Status: Current contract; #514 authority identity applies at construction and runtime.
> #592 slice 1 enforces explicit text Actions before ordinary movement.
> Authority: Journal fragment types are defined in `tangl.journal.fragments`;
> story owns the narrative vocabulary, compilation, and journal policy layered
> over VM/core.

## Position in the Architecture

Story is the narrative domain layer between service and vm.

```
Service  → Lifecycle, persistence, transport
Story    → Narrative vocabulary, compilation, journal policy
VM       → Traversal, provisioning, execution pipeline
Core     → Graph/entity/dispatch primitives
```

Story may import vm/core. It must not import service.

## Canonical Surface

The story package is organized around four things:

- Narrative vocabulary: `Block`, `Scene`, `MenuBlock`, `Action`, `Actor`,
  `Location`, `Player`, `Role`, `Setting`. `Player` is an optional
  non-structural protagonist fixture: a provider `Node` that publishes itself
  into the scoped namespace (`player`) for authored predicate access. It is
  never auto-injected; a world opts in by composing a subclass (a generic
  world-level player-declaration API is intentionally deferred).
- Compilation: `StoryCompiler` turns authored data into a validated template
  registry plus compile metadata.
- Runtime authority: `World` is the singleton story authority and the public
  owner of `create_story(...)`.
- Runtime graph behavior: `StoryGraph` carries story locals, runtime template
  provenance, and story-layer authorities.

`StoryMaterializer` is a story-policy helper, not a second generic graph
factory. Generic topology materialization belongs to `GraphFactory` and
`TraversableGraphFactory`; story keeps only story-specific post-passes and
preview/prelink policy.

## Choice Disclosure

### Explicit text submission (#592 slice 1)

The TextAccepts/validator models predate authoritative Action submission enforcement.
Story's `Action.validate_payload` enforces explicit `TextAccepts` Actions after
Frame's authored-activation/submitted-override merge, before selected lazy-destination
admission. Ordinary destination-dependent VALIDATE dispatch runs once afterward.
No adapter duplicates that merge.
Non-text accepts, ordinary picks and game moves retain their existing policy.
There is no upward VM import, new endpoint or new phase.

The effective payload must contain string `text`, even when optional. Missing/null
is not optional empty. Required blank uses Python `str.strip()` only as a predicate;
the submitted text is never trimmed/coerced/normalized. Optional explicit `""` is
valid unless another validator excludes it. Inclusive length counts Unicode code
points (`len`), not grapheme clusters or UTF-16 units. Regex uses Python `re.search`
with only `i`/`m`/`s`; invalid patterns/unsupported flags reject explicitly. Enum uses
exact strings when case-sensitive and Python `lower()` otherwise, never casefolding.
Current web UTF-16 `string.length` and JavaScript regex checks remain advisory and
may disagree. This slice does not change that widget or introduce a regex framework.

`BackendValidator` supplies no algorithm or proof a domain check ran; actual domain
restrictions still use existing Action/world validation dispatch. Invalid submissions
raise normal `ValueError` before the hop's cursor/effects/history/journal change, not
general transaction rollback. Frame-local selected-request metadata may change.
Automatic Actions use authored payloads through the same VALIDATE seam; bad explicit
text declarations fail without inventing a prompt. Deliberately skipped phases retain
their existing contract. CLI positional text joins/trims words; raw JSON preserves
exact strings. Backend rejection prints the error and leaves choices usable for retry.
Pygame editing (slice 2) and beat paging (#587) remain separate follow-ups.

### Availability and disclosure

Choice availability and disclosure are separate Story contracts. Availability
continues to decide whether an `Action` can be selected. Disclosure decides
only whether an unavailable action is emitted as a disabled `ChoiceFragment`
with its blockers, or omitted from the reader's menu. Omission never makes a
path selectable; direct submission still follows ordinary VM validation.

At rendering, `unavailable_choice_disclosure` resolves from the current scoped
namespace (`"disclose"` by default, `"hide"` when authored), so world locals
provide a default and nested scene/container/block locals override it. An
`Action.unavailable_choice_disclosure` is an optional typed per-choice override
that inherits the scoped policy when absent. This is server-side Story policy,
not advisory `UIHints` and not a new client vocabulary.

## Destination-owned navigation wording (#558)

Choice text is realized at the Story choice-rendering chokepoint, not baked into
generated edges. Explicit `Action.text` (including scheduled event text) wins
and is evaluated in its original source scope. Otherwise a realized destination
may suggest `locals.action_text`, `action_name`, then `locals.menu_text`. These
are authored suggestions only: the destination-label floor is not a suggestion.
Absent a suggestion, the static public `Action.fallback_text` wins over the
ordinary edge-label fallback. Generated menu and sandbox edge labels remain
stable binding identities, not player-facing fallback wording.

This is navigation's current selection/default policy, not a universal semantic
ownership rule for operations. This bounded regression repair stores the
handler's generated `get_move_label` default in `Action.text`, computed once and
reused with the unchanged label. Generated defaults are not explicit author
overrides merely because they currently occupy that field. Distinct moves keep
their wording while navigation into the same block can use its entry suggestion.

Operation identity/authority, text selection (expression, evaluation scope and
explicit bindings), and shared read-only realization are separate concerns.
#553 will replace baking defaults into `Action.text` in both generic and hosted
game projection with late default/world-override selection and appropriate scope
and move bindings. Genuinely authored `Action.text` remains an override. A text
donor need not own the evaluation scope; endpoints alone do not establish either.
#551 retains semantic move/host information independently of displayed labels
for reconstruction/input authority, without undoing this presentation repair.
This slice establishes no permanent operation owner, new dispatcher, persistent
source-selection type, self-loop special case or hidden namespace state.

`presentation.choice_text_source` shares this raw selection policy with static
graph/report inspection; static labels retain authored template source without
evaluating it or requiring a live narrator. The public `render_choice_text`
helper realizes that selection for choices, command matching and Service's
ambiguity candidates. `do_find_edges` continues to return ordinary Actions.
Block and Scene both expose the typed `action_name` vocabulary, including custom
subclass defaults and instance overrides.

Command lookup shares the renderer's disclosure/availability boundary before
evaluating wording. Hidden unavailable choices are neither evaluated nor returned
as command or ambiguity candidates. Disclosed wording errors still propagate;
there is no deferred-error suppression or change to backend selection validation.

Both menu projection paths and scheduled-event binding preserve this distinction.
`fallback_text` is one ordinary persisted string, separate from explicit text;
no cached wording, generic provenance framework or custom serializer is needed.

The existing text evaluator receives a `PhaseCtx.derive` child at the text's
owner, with fresh namespace caches and a non-committed phase (`INIT`). Destination
cast, language/naming settings, live state and current narrator therefore agree,
including context-bound helpers. Standard introductions are forbidden in display.
The owner's scoped `text_template` selects the dialect: `fstring` is the default;
opt into `jinja` for `reference(host)` or other helper calls. A destination
suggestion uses the destination's dialect, while explicit edge/event text uses
the source's dialect. Authors may apply `upper_first` to a completed phrase, e.g.
`{{ reference(host) | upper_first }}`. It changes only the first character and
preserves the remainder and whitespace, unlike Jinja's built-in `capitalize`,
which lowercases the remainder (including names/acronyms). The filter is shared
with explicit `MuBlock.template` Jinja, which remains single-pass; ordinary text's
existing recursive template semantics are unchanged. No automatic sentence/case
inference or concept capitalization parameter is added.
This does not run arrival, UPDATE, JOURNAL, time payment, visits or provisioning.
Lazy unrealized targets retain their static public fallback. A realized
destination's missing binding/template errors propagate rather than being hidden.
Availability, disclosure, blockers and backend submission validation are unchanged.
Explicit semantic choice labels remain supported; no automatic lexical adoption
of ordinary choice strings is added. The compiled/CLI witness is
`worlds/destination_choice_demo`.

## Runtime Authority Model

World/factory authority is the canonical story runtime model.

- `World` subclasses `TraversableGraphFactory`.
- `World.create_story(...)` calls inherited graph materialization, then runs
  story-only post-passes through `StoryMaterializer`.
- `Graph.get_authorities()` delegates through the bound factory, so runtime
  authority is `graph -> presentation/story base registries -> world/factory
  registries`.
- Template, token, and media lookup should go through world/factory authority
  methods, not through VM-owned story discovery seams.

The old provider-collection layer and domain-view compatibility wrappers are no
longer part of the runtime design.

Authority construction follows the same first-occurrence object-identity policy
as runtime dispatch (#514). `WorldBuilder` explicit/domain authority assembly and
`WorldCompiler` domain-module collection retain distinct equal or same-UID
registries; only repeated references to the same object collapse. Neither step
compares, hashes or unstructures authority values. Existing filtering is unchanged:
the loader collection retains `None`, while the builder removes it before World
construction. Non-registry contributions retain their order; runtime `PhaseCtx`
still filters to BehaviorRegistry. Media-index handler deduplication is separate
and unchanged. No authority cache or persistence state is added.

### Construction-ready domain work

``World.create_story`` runs ``story.dispatch.on_story_ready`` handlers after
materialization, topology/prelink passes, the namespace-dependent entry
override, and ``on_story_materialized`` for every node startup realized (all of
them under EAGER, the seed frontier under LAZY). Ready therefore sees the graph
as complete as startup makes it and may rewire what per-node finalization did. The caller is the new ``StoryGraph``; its ``PhaseCtx`` points at the
selected entry. Handlers receive ``init_mode`` and the supplied initialization
``namespace`` and must return ``None``. They may finish construction of ordinary
graph bindings; they do not run the traversal pipeline, arrival effects, clocks,
or JOURNAL. Materialization counts include their additions.

World-owned declaration/setup handlers run in the normal APPLICATION or AUTHOR
layers. Domain binding finalizers use LOCAL/LAST to consume the completed
declarations after those layers, including their LAST-priority handlers. Do not
add or rewrite declarations in that finalization slot: an earlier binding pass
cannot account for a later mutation, especially under frozen-shape policy.

This boundary is before Service primes the initial arrival. It is **not** a
post-arrival or per-playthrough seal. World-specific shape-changing startup work
must finish before bindings that depend on it are established. A later startup
that needs additional recruitment is not proven shape-complete merely because
``story_ready`` ran.

``freeze_shape`` remains an EAGER construction-time promise on an individual
graph, not a mutation ban during construction and not a cached graph on the
World. Prelinking and construction-ready extensions may establish known paths
under that policy; runtime provisioning must not invent new paths. Entry and
player preferences may gate existing paths without changing their existence.
Each new start constructs its own graph and selects its own entry/context. A
future post-setup seal would apply only to that playthrough after its arrival
recruitment, not to another player's start or NG+ run.

After ``story_ready``, frozen EAGER setup reconciles shared scoped Action offers
across realized Blocks using the ordinary scoped reconciler. This closes the
admitted bindings for that setup, including receivers beyond the initial frontier;
it does not realize latent destinations. Later requests for a new or changed
binding fail explicitly while live availability remains read-only.

### Runtime materialization domain work

Compiled Block templates own their authored Action occurrences, including local
scoped offers. Runtime Blocks retain template provenance rather than copies of
those declarations. Story wiring resolves the owning template and materializes
the corresponding edges once; later visits use those edges. The template's
content identity includes its declarations, so equal Block payloads with
different authored Actions remain distinguishable after a cold restore.
Runtime scoped offers continue to embed their Action templates; changing that
ownership is a separate slice.

``StoryMaterializer.story_post_materialize`` invokes
``story.dispatch.on_story_materialized`` after a newly attached traversable
node has provenance and story topology, both for nodes realized at startup
(before ``story_ready``, with ``init_mode`` set) and for nodes realized later at
runtime (``init_mode`` is ``None``; no ready follows). A handler whose work
belongs to the settled graph can leave startup nodes to its ready handler. The caller is that node; its derived
``PhaseCtx`` preserves the materialization context and points at the new node.
Handlers run through the existing authority chain, return ``None``, and may
establish ordinary domain bindings. This is not an arrival, journal, or a new
VM phase. Already-wired nodes do not rerun the hook; restored graphs retain
their persisted bindings rather than rebuilding them during structuring.

A failing runtime hook propagates through lazy resolution as
``MaterializationError``, preserving its original cause. A non-``None`` return is
a contract failure, not a rejected provider. The partially materialized graph
must be discarded; retry and rollback are not promised at this boundary.

Authored children do not by themselves make a runtime node an episodic
container. Automatic entry creation/finalization applies to ``Scene``;
hierarchical sponsors such as sandbox scopes remain grouping nodes.

An Action whose target is not realized can carry the ordinary ``destination``
Dependency, just like an authored lazy choice. Preview is non-mutating, and
selection recruits its target through the normal resolver. Triggered actions
use the VM's existing destination provisioning at PLANNING. Domain handlers do
not implement their own target materialization path.

## StoryGraph

`StoryGraph` is the runtime graph specialization for story execution.

- `locals` holds durable story globals exposed to runtime namespace assembly;
  in-place changes persist even when the mapping began empty.
- `initial_cursor_ids` carries one or more story entry points.
- `wired_node_ids` records which runtime-created traversable nodes have already
  had story topology passes applied.
- `template_for(entity)` returns the template an entity was made from by its
  persisted `templ_id`: one id lookup in every authoritative registry, extra
  registries included. Compiled templates are declarations, so their ids are
  reproduced by recompiling an unchanged world, and restore hashes and scans
  nothing. `templ_hash` stays beside it as the revision the entity was made
  from. Template scope groups walk that template's declared parents.

Action declarations live once on their `BlockTemplate`. A successor written as
a fixed destination (an inferred `next`, a dotted path, `current`) is template
content as written. A bare name defers to scope, so it stays bare in the
template and `qualify_successor_ref` places it when the Action is wired at its
receiver: a root scene of that name wins, otherwise it names a sibling in the
receiver's scene. Synthesized Action labels are also given at wiring, so two
identical declarations in different places are one template.

`StoryGraph.world` is a convenience property over the bound factory when the
factory is a `World`. The factory is the authority; the graph is the per-story
instance state.

## Continuity State Placement

Recurring story nouns should be durable graph concepts rather than reconstructed
from passage-local flags. Their current state and identity survive across scenes,
while scoped namespace gathering and journal composition derive the description
and opportunities appropriate to the current cursor.

Keep the following facts distinct:

- intrinsic and component state belongs to the concept or its owned managers;
- holdings, assignments, familiarity, and social posture belong to explicit
  relationships or relationship-like story state;
- committed encounters belong to ledger/receipt history and may deliberately
  mutate the participating concepts or relationships;
- recoverable questions about prior narration should remain derived queries over
  attributed journal fragments and their stable concept references;
- narrator identification and disclosure belong to concept-local
  `EntityKnowledge`;
- template lineage and planning bindings belong to `StoryGraph` provenance;
- generated actions and journal fragments are projections, not additional
  authoritative copies of the facts they render.

In particular, planning a concept into a scene does not imply a diegetic
encounter. Disclosing it may update narrator knowledge; traversing and committing
an interaction may update relationship state. Handlers must not infer one of
those facts merely from another surface's bookkeeping.

Symbolic prose references resolve from current graph state when a fragment is
generated. Changing one concept field therefore changes every later projection
that reads it. An emitted journal fragment is normally a historical snapshot of
what was disclosed at that step and must not silently rewrite when current state
changes. A deliberate retcon operation may instead replay the realized path,
regenerate affected attributed fragments, and preserve the revision through
replacement/tombstone records. That is an explicit rewrite of the syuzhet, not a
side effect of ordinary concept mutation.

## Compilation and World Assembly

### World Global Seeds

Each call to `World.create_story()` copies a finite graph of native mutable
containers from the world's global namespace into the new graph. Nested
dictionaries, lists, and sets belong to that graph, and repeated references in
the source remain repeated references in its copy; reference-like values remain
references rather than becoming a second persistence or ownership mechanism.

### Authored Node Effect Timing

Blocks may name `pre_effects` for UPDATE and `post_effects` for FINALIZE. The
older Block `effects` spelling is an UPDATE alias for `pre_effects`; an author
may not provide both spellings on the same block. Compilation lowers both names
into the VM's one `effects` list as `TraversableEffect` values with explicit
trigger phases, and decompilation restores the author-facing pair. Actions
remain edges and retain their ordinary UPDATE `effects` behavior.

### Settled Draws

A block may declare `draws`, names for dice its visit rolls, each with its
number of sides. PLANNING rolls each one once, from the frame RNG, and keeps the
result as a `Draw` at `instance_uid(block, "name#n")`, where `n` counts the
visits to the block already completed. The block is planned while it is still on
the frontier and again on arrival; both plannings compute the same address, so
the second finds the draw and rolls nothing. A later visit addresses a new draw;
earlier draws stay as the record of what was rolled. A call does not end a
visit: history counts the return as a visit of its own, so when the call
completes, the resumed visit carries its draws to that address and nothing is
rolled again, whatever phase the return enters at. Planning inside the call
may already have taken a speculative draw there (the caller planned as
frontier, even through a closed edge); the resumed visit replaces it. A die
has at least one side, checked where it is authored.

The namespace publishes a visit's settled draws by name, and reading rolls
nothing. Choice availability, choice text and journal content all read that one
value, so a draw that decides shape (which way on is offered) is single-
assignment: re-planning, rollback and replay, and a reopened save cannot change
it. A draw placed at its address before the block is planned is not rolled,
which is how an author or a test puts a thumb on the scale.

This is the one sanctioned graph addition during PLANNING outside provisioning:
it keeps PLANNING repeatable because it is idempotent per visit. CarWars cw6.85
("roll 1 die, multiply by 19") is the first consumer (`carwars-gamebooks` #21,
storytangl #788). The draw is a uniform die; anything richer (dice sums, tables,
weights) waits for a consumer.

`StoryCompiler` validates authored script data and produces:

- a `TemplateRegistry`
- world/story metadata
- entry-template references
- compile issues and source/codec metadata

World bundles select their source codec in `world.yaml`. Before decode, the
compiler imports the bundle's trusted domain module once; that module may expose
`get_story_codecs()` to contribute codecs for that bundle only. The local
contributions overlay the application's built-in registry without changing it,
then lower their private source representation directly to cardinal story data.
The same loaded domain adjuncts are reused for `WorldBuilder` assembly.

**A bundle contribution wins, and that is the intended rule.**
`_resolve_story_codec()` consults the bundle's contributions before the
application registry. Resolution is ordered by specificity, not by who
registered it: a contribution from a world's own domain module is inherently
scoped to that world, so it outranks a generic registration for the codec type.
If an application ships a weak `passages` codec, a world that ships its own gets
its own.

There is no parameterization seam, and none is planned. `get_story_codecs()`
returns constructed instances, so a contribution carries exactly one
configuration.

That is a smaller constraint than it first appears, because most of what tempts
an author to parameterize a codec does not belong to a codec at all. Graph
initialization depth is already a runtime per-story toggle — `InitMode.LAZY` /
`InitMode.EAGER` on `World.create_story()`, surfaced per request by the service
manager — and governs the initial shape of a new graph. Which media a template
prefers when it emits an instance onto a graph is a property of the template. A
codec reads source into cardinal data and nothing more. Policy about what a
graph looks like at birth belongs to the runtime toggle; policy about what a
template emits belongs to the template. Before reaching for a construction
parameter, check the option is really about *reading the source*; the first
candidate to be examined this way, CarWars' flavor-media mode, turned out to be
template-emission policy wearing a codec argument.

A finer binding — an application registration scoped to one world's singleton
label, outranking even that world's own contribution — is a natural extension if
a real conflict ever calls for it. Nothing needs it today, and it is not built.

Domain modules contribute through a small set of parallel hooks:
`get_authorities()`, `get_story_codecs()`, and `get_media_index_handlers()`, plus
the `class_registry` collected automatically from the module's `Entity`
subclasses.

The module itself is imported once and cached, but the hooks are called on every
domain-adjunct load, which is once per world-facet build: once per `compile()`,
once per `compile_anthology()` and shared across all its stories, and again for
`encode()`. Hooks should therefore be cheap and free of side effects — they
declare contributions, they do not perform setup.

That domain module also contributes a `class_registry` of its `Entity`
subclasses, and bare authored `kind` names resolve through it after the cardinal
vocabulary. Cardinal bare names win, so a bundle cannot quietly redefine
`Block` or `Scene`; everything the core does not already name is the world's to
supply. Explicit Entity class objects and dotted import paths instead identify
their class exactly, even when its bare `__name__` matches a cardinal. This is
the same registry the asset compiler uses for `asset_kind`, so a bundle
contributes block kinds and asset kinds through one pathway rather than by
subclassing `StoryCompiler`. An authored kind that resolves to nothing records
a `compile:unresolved_kind` issue instead of silently compiling as the fallback,
because a world losing its own block kinds should not look like a world that
never declared any.

`StoryCompiler.decompile()` is the inverse semantic projection: it recovers a
portable, deterministic cardinal mapping from a compiled template bundle for a
later codec to encode. It canonicalizes hierarchy and payload kinds rather than
recreating original file placement, section sugar, or diagnostic provenance.
`WorldCompiler.encode(bundle, story_bundle, story_key=None)` resolves the
bundle's matching codec, including its local domain contribution, and returns
an ``EncodeResult`` containing safe manifest-declared source artifacts and
structured diagnostics, without writing or materializing a graph. Near-native
encoding and the strict Twee 3 exporter both reject
multi-file stories rather than inventing a source repartitioning or
manifest-rewrite policy. The Twee exporter supports one ordinary ``world``
scene of non-anonymous blocks with text and simple actions, preserving passage
names, order, tags, header metadata, and format hints from codec state. Its
output is normalized rather than byte-identical; artifacts with import loss or
unrepresentable controls fail explicitly.

### Codec and Interchange Status

The minimum viable interchange spine is landed. Bundle-local codecs can lower
their own structured source directly to cardinal story data; deterministic
decompilation returns compiled templates to that same cardinal boundary; and
near-native YAML plus the strict simple-world Twee subset prove normalized
semantic fixed points through ``DecodeResult`` and ``EncodeResult``. Codec
losses also persist into the authoring-diagnostics path and prevent strict
Twee export.

The remaining work is tracked by issue #382 and should be driven by real source
formats rather than a speculative universal codec framework. The immediate
target is to retrofit the CarWars passages loader, or an equivalently
nontrivial demo-world side-loader, as a proper world-local codec. That proof
should precede broader work on per-operation fidelity vocabulary, explicit
lossy-export policy, opaque foreign-syntax residue, richer directory or archive
source roots, deterministic multi-file repartitioning, and source-span or
concrete-syntax support for same-file rewriting.

Strict export remains the default. A codec must not silently emit artifacts
after discarding information, and foreign source syntax must not leak into the
cardinal story vocabulary merely to make a particular format round-trip.

That compiled bundle is a build-time artifact. `WorldBuilder` copies the
surviving fields onto `World` and wires in adjunct resources such as:

- dispatch authorities
- class registry / imported domain modules
- media/resources/assets
- optional extra template registries
- world-owned presentation contributors through ordinary dispatch authorities

The compiled bundle may still exist as an internal helper during loading, but it
is not the canonical runtime contract for story execution.

## StoryMaterializer

`StoryMaterializer` keeps only story-specific runtime work:

- finalize scene/container contracts
- wire role/setting dependencies
- wire menu fanouts
- wire block actions
- wire media dependencies
- run eager prelink/preview policy

It does not duplicate generic graph topology expansion.

For runtime lookups it should prefer:

- `PhaseCtx` as the only VM execution context
- `PhaseCtx.derive(...)` for nested validation/preview child contexts
- `templ_hash` plus template selectors for template→entity recovery

It should not maintain parallel runtime context types or broad compatibility
maps when graph/template lookup can answer the question directly.

## Dispatch and Journal

`story_dispatch` is the shared story behavior registry.

- `on_gather_ns` contributes story/world symbols to assembled namespaces.
- `on_journal` emits raw journal fragments.
- `on_compose_journal` performs post-merge fragment rewriting.

The journal is the only narrative output surface. Story owns what fragments
mean; service/transports decide how to present them.

A block's `content_hints` (`PresentationHints`) ride on every line its content
is journaled as -- its plain text, each line a callout is composed into, and
each of a prose block's stored units -- so an author can say how a client is
meant to read a line without a second channel. A line keeps its own say over
the block's (`presentation.hints.layered`): its own fields win, and style tags
and style properties add up. One convention so far (#629): a style tag `status:<section_id>` marks
a line that restates that `ui-status` section -- a scene's title,
`status:scene`; a day line, `status:day` and `status:period`. The journal keeps
the line, for clients that show no status; a client whose status bar carries
every section a line names may leave it to the bar.

## Graph Analysis And Projection

Story also owns the graph-analysis helpers that sit *beside* runtime execution
rather than inside the VM pipeline.

- `ProjectedGraph` is the canonical analysis/view model for graph inspection.
- `project_story_graph(...)` is the live-graph adapter.
- `project_world_graph(...)` is defined by creating an eager frozen inspection
  story, then projecting that `StoryGraph`.
- Selection is expressed with core `Selector`; there is no parallel graph-query
  DSL.
- Processors are ordered pure transforms over `ProjectedGraph`.
- Structural rewrites such as chain collapse happen **after** projection, not
  on the source `StoryGraph`.
- Renderers such as DOT are dumb sinks over the projected view. They do not
  inspect runtime graph internals directly.

The canonical runtime inspection pipeline is:

`project_story_graph(...) -> annotate_runtime(...) -> focus_runtime_window(...) -> cluster_by_scene() -> collapse_linear_chains(...) -> mark_runtime_styles() -> to_dot(...)`

## What Story Does Not Define

Story does not define:

- traversal algorithms or phase ordering
- provisioning mechanics or offer ranking
- persistence, auth, or transport contracts
- graph/entity base abstractions
- media backend implementations

Story configures the engine for narrative use; vm/core provide the machinery.
