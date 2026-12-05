# StoryTangl Contributor Guide

Welcome! This project powers StoryTangl, an abstract narrative graph engine.
Use this file as the quick-reference guide for design philosophy, coding
conventions, and the core ideas you should understand before contributing.

**Read `ARCHITECTURE.md` first.** It describes what the system *is* — the
concepts, types, and invariants. This file describes how to *work in* it.

This is a **research platform and reference implementation**, not a production
SaaS product. Code clarity, conceptual integrity, and ease of comprehension
are more important than robustness against hypothetical misuse.


## Design philosophy

These principles override all other guidance in this document. When in doubt,
choose the option that leaves the code easier to read in five minutes.

### 1. Parsimony

A proof with 4 statements is better than a proof with 100 statements that
reduce to the same argument. One takes 4% of the cognitive load of the
other. The same applies to code.

- **The shortest correct solution is the best solution.** If you can do it
  in 10 lines, do not do it in 40. If you can do it with one type, do not
  create three. If you can do it with a direct call, do not add a layer of
  indirection.
- **Economy is a design quality, not a shortcut.** Fewer moving parts means
  fewer places for bugs to hide, fewer things to hold in your head, fewer
  joints that can fail.
- **If the design is right, change the test.** Tests are consequences of
  design, not constraints on it. Do not contort an implementation to pass
  a test that encodes a wrong assumption. Fix the test.

### 2. Trust the types

StoryTangl has well-defined types at every layer. Use them.

- **Do not `getattr` your way around typed interfaces.** If a function
  receives a `PhaseCtx`, access `.graph` directly — do not write
  `getattr(ctx, "graph", None)`. If the type is wrong, let it fail loudly.
- **Do not accept `Any` when a concrete type is known.** `_ctx: Any` as a
  parameter type is a design smell. Use the protocol (`VmPhaseCtx`,
  `VmResolverCtx`) or the concrete class (`PhaseCtx`). If multiple context
  types are possible, use a `Union` or a shared protocol.
- **Do not add `isinstance` guards for types the caller is already required
  to provide.**
- **Use protocols for duck typing, not runtime probing.** Do not scatter
  `hasattr`/`getattr`/`callable(getattr(...))` probes through code.

The only valid exception is interop boundaries where data arrives from
persistence, user input, or external systems with genuinely unknown shape.

### 3. Minimize cognitive overhead

Every line of code has a reading cost. Minimize total cost.

- **Prefer direct expression over indirection.** A 3-line function body is
  better than a 1-line call to a helper that exists nowhere else.
  Conversely, if you see the same 3-line stanza pasted in 5 places, extract
  it once and name it well.
- **Do not add layers "for flexibility."** No abstract base class with one
  concrete subclass. No strategy pattern with one strategy. No registry
  when a dict suffices. No factory when a constructor suffices.
  Add the abstraction *when the second use case arrives*, not before.
- **Do not write code to handle cases that cannot arise.** If the graph
  always has a cursor during phase execution, do not write `if cursor is None:
  return`. If a function is only called from one site and that site always
  passes a non-None value, do not guard against None.
- **Do not add compatibility shims preemptively.** If a rename happens,
  update the callers. A shim is warranted only when external consumers
  exist that you cannot update (e.g., persisted pickle references).

### 4. Reuse existing patterns

The codebase already has well-tested mechanisms. Use them before inventing
alternatives. **See `ARCHITECTURE.md` for the canonical type map.**

- **Selector** is how you query entities. Do not write bespoke filter loops.
- **BehaviorRegistry** and `chain_execute_all` is how you compose dispatch.
  Do not invent new plugin/hook registries.
- **`PhaseCtx.derive()`** is how you create a child context for a different
  cursor. Do not manually pluck fields off a context to build another one.
- **EntityTemplate → materialize** is how you create runtime entities from
  authored data. Do not bypass this with direct constructor calls unless the
  entity is genuinely ephemeral (like an `AnonymousEdge`).
- **`_DESIGN.md` files** in each subpackage describe the intended shape.
  Read the relevant design doc before adding a new module or public class.
  If your addition doesn't fit the described shape, discuss the mismatch
  before proceeding.

### 5. Keep layer boundaries sharp

```
Service  → Lifecycle, persistence, transport, access control
Story    → Narrative vocabulary, compilation, materialization, journal content
VM       → Phase pipeline, provisioning, traversal mechanics, replay
Core     → Timeless primitives: entity, registry, graph, selector, dispatch
```

- Import only downward. Story may import VM and Core. VM may import Core.
  Service may import all three. **Never import upward.**
- If a function needs knowledge from a higher layer, accept it as a callback
  or protocol parameter — do not import the module.
- If you find yourself wanting to import `tangl.story` from `tangl.vm`, the
  feature belongs in story, not vm. Move it.

### 6. Prefer deletion over annotation

If code is not used, delete it. Do not comment it out. Do not add a
`# deprecated` or `# legacy` marker and leave it. `git` remembers.

- **No `# TODO: maybe...` on speculative features.** File an issue or delete
  the comment.
- **No legacy compatibility shims without a documented consumer.** If you
  cannot name the call site that needs the shim, the shim is dead code.
- **No accumulation of "just in case" parameters.** If a parameter is always
  passed as `None` or `False`, remove it.

### 7. Stop and escalate, don't work around

**If you find yourself doing any of the following, STOP and surface the
design question instead of solving it locally:**

- Creating a parallel version of a type that already exists elsewhere.
- Writing a custom serializer or validator for something that is (or should
  be) a Singleton. Singletons already serialize as `(class, label)`.
- Writing more than 3 lines of type coercion or defensive probing.
- Adding a bridge, adapter, or shim between two things that should be the
  same thing.
- Adding a parameter, field, or flag to handle a case that only arises
  because of a decision made upstream.
- Catching a broad exception to suppress a type error, import error, or
  attribute error that "shouldn't happen."

The right response to friction is to ask whether the upstream decision is
wrong, not to absorb the friction into more code.

---

## Design invariants

These are structural facts about the system. If you find yourself violating
one, it means either the code you're looking at is wrong, or the thing
you're trying to do belongs somewhere else. **See `ARCHITECTURE.md` for the
full type map and rationale.**

- **One fragment hierarchy.** `BaseFragment` (core) is the base.
  `journal/fragments.py` defines the concrete reusable fragment types.
  Compatibility re-exports may exist, but there is no second fragment model.
- **One context type for phase execution.** `PhaseCtx` is the concrete
  runtime context for the phase pipeline. Use it directly or call
  `.derive()` for a child context. Do not create alternative context types.
- **Singletons serialize themselves.** `Singleton.unstructure()` produces
  `{"kind": Class, "label": "x"}`. `Singleton.structure(data)` looks up the
  live instance. Do not write custom serializers, validators, or reference-
  tracking machinery for Singletons.
- **One dispatch mechanism.** `BehaviorRegistry.chain_execute_all` is how
  behaviors compose. `on_*/do_*` hooks in `core.dispatch`, `vm.dispatch`,
  and `story.dispatch` are the registration surfaces. Do not create
  alternative hook systems.
- **One authority-chain mechanism.** Core `Graph` delegates
  `get_authorities()` to `self.factory` when a singleton graph authority is
  bound. Story still has a transitional `StoryGraph` override that layers
  story and world authorities on top, but new features should move toward
  the same factory-bound authority model rather than inventing parallel
  registries or discovery seams.
- **One template → entity path.** `EntityTemplate.materialize()` is the core
  shape-instantiation path. Higher layers may add policy or post-
  materialization behavior, but they should not bypass the template system.
- **One constructor-form persistence path.** Graph/runtime objects round-trip
  through `unstructure()` / `structure()`. `EntityTemplate.materialize()` and
  service DTO projection may wrap that path for their own workflows, but raw
  `model_dump()` / `model_validate()` is not a persistence contract and is not
  proof that graph-owned state survives. Any type that points at another entity
  must persist an explicit reference form (usually ids) and restore live
  pointers through the owning registry/graph.
- **Keep persistence values native.** UUID- and date-looking strings denote
  UUIDs or temporal values, not opaque names. Keep UUIDs, dates, and datetimes
  typed through runtime and `unstructure()`; serializer decoding intentionally
  coerces recognized values, so original spelling is not guaranteed. Formatting
  belongs at display or explicit DTO boundaries. See
  [type purity](docs/src/contrib/coding_style.md#4a-type-purity-on-attributes).
- **Embedded constructor-form fields must opt in explicitly.** Field
  `include=True` only says "persist this field even if it was mutated in
  place." A separate marker such as `unstructurable=True` should mean "this field
  contains constructor-form-capable value objects; recursively call
  `unstructure()` / `structure()` here." Do not infer recursive graph embedding
  from `Entity`-like types by default: full graph items should usually be
  referenced by id, while embedded managers/value objects opt into
  constructor-form recursion. This generalizes the existing one-off pattern in
  `Registry.members` and `EntityTemplate.payload`: fields excluded from raw
  Pydantic dumping but deliberately walked through constructor form.
  It must stay much smaller than the retired v2.3 automorphic structuring
  experiments: no data-driven self-casting,
  no opportunistic template/default lookup, no child-field inference from
  property names, and no broad "make the object shape itself" pipeline.
- **Import direction is a strict DAG.** `core ← vm ← story ← service`.
  No cycles, no upward imports, no conditional cross-layer imports.
- **Every entity in the runtime graph is an Entity subclass.** If something
  lives in the graph, it inherits from `Entity` or a graph-aware descendant
  such as `Node`, `Edge`, or `Record`.
- **The journal is the only narrative output surface.** JOURNAL phase
  handlers produce fragments. Service delivers fragments. There is no
  parallel content channel.

---

## Repository layout
- `engine/src/tangl/`: primary Python package with the runtime engine.
- `engine/tests/`: canonical test suite (pytest based).
- `apps/` and `worlds/`: optional entry points and sample content.
- `docs/`: Sphinx documentation sources.

## Orientation bundles
- If the runtime has `repomix` installed, you may use curated opt-in bundles for broad repo orientation or cross-cutting work instead of scanning the whole repo ad hoc.
- Generate them with `python3 scripts/repomix_bundle.py --list` and then request only the smallest relevant bundle such as `foundation`, `service-persistence`, `mechanics-media-prose`, `apps`, or `docs-index`.
- Generated outputs live under `tmp/repomix/`. You may consult pre-generated bundles there when present, but regenerate them if the task touches changed areas or the bundle appears stale.
- Treat bundles as orientation aids, not source of truth. Read and edit the real repository files before making code changes.
- For topic-focused reorientation, build the local developer reference index with
  `poetry run tangl-devref build`, then use `tangl-devref find`, `map`, or `pack`
  for compact context around concepts such as `phase_ctx`, `provisioning`, or
  `journal`. The index lives under `tmp/devref/` and is disposable.
- `tangl-devref sync-issues` folds GitHub issues into that index by their
  `devref:<topic>` labels, so `map <topic>` returns the governing design docs,
  the key code, and the open issues together. It captures open issues only:
  retrieval shows an issue's title and topics but not its state, so indexing
  closed work would present finished business as outstanding. Pass
  `--state all` when you specifically want that history. It is the only devref
  command that reaches the network; `build` only reads the snapshot it leaves in
  `tmp/devref/issues.json`, and indexes no issues when that file is absent.
- The legacy `scripts/dump_code.py` script predates the curated Repomix bundles;
  prefer `repomix_bundle.py` or `tangl-devref` unless you specifically need the
  older dump format.
- The Sphinx smoke test builds docs into pytest's temporary directory. Do not
  assume `docs/build/html/` exists after the test suite; run an explicit docs build
  if a local server needs static HTML at the configured service path.

## Feature workflow
- Prospective stories and world expansions belong in `docs/src/world-designs/`;
  issues retain implementation dependencies and acceptance criteria. Follow that
  collection's ownership/promotion guidance rather than listing unimplemented
  concepts as playable demos. Moving a premise into docs does not close its work.
- A new demo world must include a README stating intent, how to run it, and the
  capability its maintained witnesses actually demonstrate. Add catalog metadata to
  its tracked `world.yaml` and run `poetry run python scripts/world_catalog.py` in
  the same PR. See the [catalog instructions](worlds/README.md#world-inventory).
  Preserve narrow fixtures when a sibling showcase would make their purpose clearer.
- Prefer one continuous implementation task and one design/planning task in a
  shared checkout. Do not require a new thread, branch, worktree, or contract
  artifact for every implementation phase.
- Implementation owns execution against an approved contract; design/planning
  owns newly discovered architectural decisions. A higher-layer bug may justify
  a lower-layer repair only when it exposes a violated lower-layer invariant,
  not merely because teaching the lower layer about the consumer is convenient.
- Pause implementation for a design checkpoint when a change unexpectedly
  alters a foundational contract in Core, persistence, VM, or Service. Triggers
  include identity or authority, ownership or binding, persistence shape or
  restoration order, phase timing or repeatability, fallback behavior, or a new
  validation/serialization interception. Crossing three or more layers or
  needing hidden state to finish a "small" fix is also a pause signal.
- Keep the escalation lightweight: report the failing behavior, the assumption
  that proved false, the smallest reproduction, the implicated contracts, and
  plausible boundaries. Stop before selecting a new architecture. Once the
  design is settled, return a bounded contract and validation target to
  implementation.
- For substantial changes, briefly identify the capability, canonical
  chokepoint, affected surfaces, and validation before editing. Update the
  nearest durable design note when the architectural contract changes.
- Use `tangl-devref` and curated bundles for orientation, then verify claims in
  the real files. If Poetry is unavailable only because it cannot create its
  cache, use an existing project Python with the repository source paths or
  fall back to targeted `rg`; do not install dependencies just for planning.
- Reviews should compare the actual diff with canonical docs and behavioral
  tests. CodeRabbit is supplementary; use the actual PR base SHA and inspect
  unresolved inline threads rather than loading entire generated walkthroughs.
- Keep graph materialization and mutation at setup or UPDATE boundaries when
  PLANNING must remain repeatable. Check owner rebinding and fresh-process
  Singleton availability whenever graph-owned state crosses persistence.

## Coding style
- Target **Python 3.13**. Use `from __future__ import annotations` for forward
  references.
- **Type hints everywhere.** Prefer concrete types (`list[str]`, not
  `Iterable[Any]`). Reuse aliases from `tangl.type_hints`.
- Engine models inherit from **`BaseModelPlus`** or other Pydantic models.
  Use it for new persistent entities unless you have a strong reason not to.
- Explicit, grouped imports: stdlib → third-party → local. No wildcards.
- Black-like formatting: 4-space indents, trailing commas for diffs, double
  quotes. Lines under 100 characters.
- For author-facing YAML/JSON/Pydantic enum values, use `EnumPlusMixin` before
  `Enum`/`IntEnum`; keep runtime fields enum-typed and do not repeat
  string-to-enum validators in domain models.
- Module-level loggers: `logging.getLogger(__name__)`. Structured messages,
  no f-strings inside log calls.
- See `docs/src/contrib/coding_style.md` for deeper rationale.

## Docstrings and comments
- **reStructuredText** for Sphinx compatibility.
- Follow `Why / Key Features / API / Notes / See also` for public classes
  (see `docs/src/contrib/docstring_style.md`).
- Triple double quotes. Commentary inside docstrings; inline comments only
  for implementation clarification.
- Do not write docstrings that merely restate the function signature. If the
  name and types are self-explanatory, a one-line summary suffices.

## References
- The project library lives in Zotero. `docs/src/bibliography/storytangl.bib` is
  its Better BibTeX export: do not edit it by hand, and do not invent cite keys.
  A missing reference is a note to the maintainer, not a new `.bib` entry.
- Cite in Sphinx pages with `` {cite}`key` `` (Markdown) or `` :cite:`key` ``
  (reStructuredText). Entries carry `devref:<topic>` keywords.
- For READMEs and other files Sphinx does not index, paste the output of
  `poetry run python scripts/mini_bib.py -k <topic>` (or explicit keys) at the end.

## Testing
- Run `pytest engine/tests` before submitting changes.
- Use the poetry-managed venv. Add test paths to `PYTHONPATH` if needed.
- Keep fixtures lightweight and deterministic.
- See `engine/tests/AGENTS.md` for detailed test conventions.

## Configuration
- Dynaconf via `tangl.config.settings` and `defaults.toml`.
- Paths under `[service.paths]` with `@path` casting.
- Read config through `tangl.config.settings` or its helpers.
- Do not introduce parallel settings systems.

### Media & Binary Assets (PNG / LFS safety)

StoryTangl tracks `.png`, `.jpg`, and `.webp` through Git LFS
(`.gitattributes`), so binaries do not bloat the git object store. What the
rules below protect is different: LFS is **not always available**. A fork, a
mirror, a contributor without `git-lfs`, or a CI job that forgets
`lfs: true` gets pointer files instead of images, and anything reading their
bytes fails confusingly rather than skipping.

1. **Prefer SVG** for diagrams, primitives, and anything vector-shaped. It
   diffs, needs no LFS, and needs no render node.
2. **Never commit source or generation art** — full-resolution renders, source
   sheets, intermediates. Reference them by sha256 from pack provenance
   instead. Two 1280x800 sources behind a single demo plate outweigh every
   shipped asset in this repository combined. A *conformed* sprite sheet that a
   client reads at runtime is a shipped asset, not source, and is governed by
   rules 4 and 5 like any other.
3. **Nothing in CI may depend on LFS having materialized.** A test that reads
   image bytes must either tolerate a pointer file or read an asset that is not
   in LFS.
4. **Required binary assets go in regular git, and must be adjudicated.** An
   asset a test asserts the bytes of is required. Un-LFS it in a scoped
   `.gitattributes` *and* record why it must be binary, in an `AGENTS.md` beside
   it. The `.gitattributes` alone is not the adjudication; it is the mechanism.
5. **A demo world whose subject is images may ship images.** Pause at dozens,
   not at one. Conformed to target resolution, described by a pack manifest,
   named in that world's README.
6. **Tests write images to `tmp_path`, never into the repository.**
7. **Optional media is fetched on request.** Media most checkouts never use,
   such as a world's soundtrack, is excluded from default LFS fetches by the
   committed `.lfsconfig`, so a clone holds pointer files for it. Fetch it once
   with `git lfs pull -I "<path>" -X ""`, or always, in one checkout, by
   clearing the exclusion there: `git config lfs.fetchexclude ""`. Audio is in
   LFS by extension.

## Miscellaneous
- No try/except around imports. Declare dependencies in `pyproject.toml`.
- `Path` objects over raw strings for filesystem paths.
- Use `model_dump`/`model_validate` only for local Pydantic snapshots, DTOs, or
  schema-bound data. For persistence, graph round-trips, materialization inputs,
  and anything with entity references, use the blessed `unstructure()` /
  `structure()` path instead of overriding or relying on `model_dump()`.
- If updating an implementation detailed in a `_DESIGN.md` doc, update the
  doc's status section so it does not go stale.
