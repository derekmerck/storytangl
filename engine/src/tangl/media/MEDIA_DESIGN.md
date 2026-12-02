# tangl.media — Design Notes

```{storytangl-topic}
:topics: media
:facets: overview, design
:relation: defines
:related: journal, widget, prose, presence
```

> Status: Current contract; #571 slice 1 adds file-backed audio transport.
> #770 classifies MIDI scores as audio and serves them through the music snapshot.
> #768 serves precompiled Playdate PDI plates as static image resources.
> #661 P0 indexes selected groups from an admitted SVG resource with original IDs,
> registration, channel metadata and integrity diagnostics. The [Modiste catalogue](https://github.com/derekmerck/storytangl/blob/main/worlds/modiste_demo/README.md)
> witnesses world-owned Afreet conventions and bounded coverage.
> #661 P1 adds pure explicit selection/rule and palette resolution to ordered,
> source-referenced plans; Modiste exercises choices and JSON Service reopen.
> #661 P2 assembles the selected source groups into a palette-bound SVG via
> VectorSpec, ordinary media provisioning and JOURNAL delivery. World-owned
> annotations specify exact source targets; selected hidden groups are activated.
> Assembly retains shared ancestors and their IDs; an order that would split one
> shared ancestor is rejected rather than changing its compositing semantics.
> #661 P3a optionally derives a PNG from an admitted SVG using Chromium through
> Playwright. The source content hash, requested dimensions, transparent or white
> background, centered contain fit, renderer revision, browser and Playwright versions enter
> derivative identity; graph UUIDs and local paths do not. Browser availability
> and version are checked before reuse. A missing or failed renderer leaves the
> SVG available, and reads and restore do not render. #661 P3b adds an explicit
> Modiste export with world-declared region targets, graph-owned PNG references,
> per-region coverage, registration and absent depth metadata. Its bounded mask
> path paints nominated opaque fills white for the region and black for other
> nominated geometry in source layer order. The mask value is red multiplied by
> alpha; anti-aliased edge pixels have intermediate values. Source transparency,
> strokes, filters, stylesheet-driven geometry and clipping, use/image/text and
> depth are outside this approximation and reported as limits. #661 P4b maps a
> committed Modiste wearer and structured Look through world-owned ensemble and
> appearance-preset mappings into the existing recipe and plan. Depth synthesis
> remains future work.
> Coverage uses the same inherited-fill rules as mask generation; partial passes
> record visible-pixel presence separately. A selected `fill:none` palette is
> rejected for export because it changes coverage, while beauty remains available.
> Chromium loads the SVG as an isolated image, so scripts and external resources
> do not contribute to the derivative; contain fit affects the outer image only.
> #602 preserves structured JSON placeholder content through DTO and constructor-form
> serialization; CLI renders only the named resource and unresolved reason.
> #562's opt-in prose portrait backend selects packed look variants from pre-admitted
> graph resources; #538 slice 1 replaces associated pygame portraits in place.
> #587 adds optional compact pygame pages pairing following portraits with preceding
> lines; beat-synchronized audio remains deferred.
> #514 reuses manager-local pure lexical relative-path derivations during lookup.
> Graph-local static admission/JSON restoration is covered as the current stopgap
> for CarWars #34; scoped catalog/provenance design remains deferred under #284.
> #571 slice 2a implements explicit control targets and read-only desired-BGM
> snapshots. Slice 2b adds co-located pygame BGM playback and local controls;
> Pygame also consumes ordered character barks with simple local BGM attenuation.
> Web playback, generic effects/voice policy and remote pygame audio remain deferred.
> Authority: Canonical journal fragment types live in `tangl.journal.fragments`;
> presentation hints live in `tangl.presentation.hints`; `tangl.journal.media`
> remains a fragment-only compatibility re-export surface.
>
> Architectural intent, design decisions, and rationale for the canonical media
> package of the StoryTangl narrative engine.
> This document describes the current v3.8 framework. The source packages are
> `tangl.core`, `tangl.vm`, `tangl.story`, `tangl.service`, and `tangl.media`
> (no version suffix).
>
> The static media pipeline (file-based assets through to service-layer payload
> resolution) is wired and tested. File-backed `MediaRIT` inventory loading can
> cache the resolved content hash through `utils.shelved2`, keyed by source
> path plus file stat in a versioned RIT-local namespace, so repeat indexing
> does not reread unchanged files. Version changes bypass older derived
> pickles without loading or rewriting them; no persistence aliases or import-time
> cache deletion are needed. That
> cache is optional and can be disabled globally with
> `service.caches.shelved = false` for constrained runtimes. The generative
> creator pipeline now has real sync/async lifecycle infrastructure plus a
> deterministic in-process checker harness and a first real ComfyUI worker
> backend. This note describes the implemented
> architecture and the design commitments for the still-evolving creator layer.
> Shelf operations open, access and close their backend on the calling thread,
> serialized per canonical path within one process. Clearing empties a shelf
> through its backend; errors propagate without deleting files. Offline disposal
> requires exclusive ownership with all users closed. This lock does not provide
> cross-process writer coordination. Shared-server restart and concurrency
> witnesses remain follow-up work under #645; HTTP tests retain cache disabling.
> A standalone `scripts/comfy_batch.py` helper also supports templated workflow
> jobs, source uploads, resumable JSON receipts, and optional collection without
> entering the forge/provisioning lifecycle.
>
> The package-level architecture is canonical here. The public entry point at
> `docs/src/design/MEDIA_DESIGN.md` summarizes the cross-package pipeline and
> points here rather than maintaining a duplicate media specification.

---

## Position in the Architecture

Media is a satellite package that provides resource inventory, provisioning, and
creator infrastructure for non-textual narrative content, images, audio, video,
vectors. It sits alongside the core→vm→story→service stack rather than inside it:

```text
Service  → Dereferences MediaRIT → client-facing URLs/data  (service/media.py)
Story    → Declares media deps, emits MediaFragment in journal  (story/system_handlers.py)
VM       → Resolves MediaDep edges during PLANNING  (vm provisioning)
Media    → Inventory, provisioning offers, creator pipeline  ← this document
Core     → Entity, Registry, Record primitives used by media types
```

Media types are imported by story (for dependency wiring) and by service (for
dereferencing). Media does not import from story or service. The
`tangl.journal.fragments` defines `MediaFragment` as cross-cutting journal
output. `tangl.presentation.hints` defines the advisory `StagingHints` value
that it carries; the `tangl.journal.media` package remains a fragment-only
compatibility re-export.

### Litmus Test

| Question                                                    | Layer             |
|-------------------------------------------------------------|-------------------|
| Does it track, index, or inventory media resources?         | Media             |
| Does it define how a media resource becomes a URL or data?  | Service           |
| Does it declare which block needs which media?              | Story             |
| Does it generate media from specs (images, audio, SVG)?     | Media (creators)  |
| Does it emit media references into the journal stream?      | Story             |

### Media's Defining Characteristic

Media provides **resource indirection**. Authored scripts reference media by
name, path, inline data, or generative spec. The media package inventories those
references, wraps them in content-addressed `MediaRIT` entities, and resolves
them through the same dependency/provisioning machinery that the VM uses for
concepts. The service layer dereferences the final `MediaRIT` into a
transport-appropriate format (URL, inline data, passthrough path) — media
itself never decides how content reaches the client.

### Classification Boundary

`MediaDataType` is a semantic classification (`IMAGE`, `VECTOR`, `AUDIO`, and
so on), not a filename parser. Author-facing declarations pass through the
ordinary `EnumPlusMixin` enum boundary, so documented enum names, values, and
aliases normalize there while unknown explicit values fail loudly.
`MediaDataType.from_path()` is the separate, explicit filename-extension
inference path; it normalizes a leading dot and case, and only that path maps an
unknown extension to `OTHER`.

This classification is distinct from the file's encoding or format (`png`,
`svg`, `mp3`), the narrative `MediaRole`, and the service transport
representation (URL, inline data, or passthrough path). Existing field names
remain compatible while those concepts are progressively clarified; this note
does not introduce a general schema migration. #571 removes the unused role-like
`MediaDataType.SFX`, `VOICE` and `MUSIC` members; the repo audit found no persisted
consumer or authored declarations using those medium values. Audio resources
use `AUDIO`; their roles remain `music`, `sound_fx`, `character_vox` or
`narrative_vox`. This is not an alias-based restoration policy for external saves.

### File-backed audio (#571 slice 1)

Audio takes the ordinary declaration → `MediaDep` → provisioning → `MediaRIT`
→ `MediaFragment`/journal → Service/media-profile → client DTO path. There is
no audio inventory, separate loader, fragment hierarchy or control transport.
For example, a block can declare the following using existing authoring syntax:

```yaml
media:
  - name: island-theme.wav
    media_role: music
    staging_hints:
      media_timing: loop
```

Inventory classification normalizes case and a leading dot. `MediaRIT` retains
optional `media_format` and `mime_type` declarations; for file-backed AUDIO the
following small extension table supplies absent values. An explicit declaration
is retained. These are declared formats, not a probe of arbitrary file bytes:

| File extension / `media_format` | `mime_type` |
|---|---|
| `mp3` | `audio/mpeg` |
| `wav` | `audio/wav` |
| `ogg` | `audio/ogg` |
| `flac` | `audio/flac` |
| `m4a` | `audio/mp4` |
| `mid`, `midi` | `audio/midi` |

OGG and M4A identify containers, not Vorbis/Opus/AAC codecs. Unknown formats
retain absent metadata rather than guessing. A pack index handler can declare
more precise known MIME parameters. Container/codec distinctions follow the
[MDN media-format reference](https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Formats/Containers).
No probing, transcoding or audio-generation backend is required. Tests generate
a tiny mono, 16-bit PCM WAV at 8 kHz in `tmp_path`, persist it through real JSON,
serve/fetch its bytes and read them with the stdlib WAV reader. That is the
tested transport/decode floor, **not browser/device playback evidence** or a
promise that every client decodes every listed container. MIDI is a score.
A REST test checks that an authored score reaches `presentation.music` and
that its URL serves the original bytes. Instrument assignment and playback
remain client responsibilities.

The journal retains the graph-owned RIT reference and per-occurrence role/hints.
Service supplies the represented RIT's `media_format`/`mime_type` beside its
`rit_id`. `MEDIA_SERVER` now serves AUDIO using the same scope-relative URL
machinery as images; `PASSTHROUGH` carries a co-located path and `INLINE_DATA`
carries base64 bytes. `content_format` names that actual representation (`url`,
`path`, `data`), never `rit` after dereference. Static fallbacks describe the
actual fallback resource, including its identity and format, without redefining
`rit_id` to solve alternate encodings. Video/animation exclusions are unchanged.
This does not generalize external-URL admission (#407).

An unfetched Git LFS pointer is not media content. The shared file-availability
check reads only the known pointer prefix: directory inventories omit pointers,
and explicit `from_source`/`register_file` calls reject them before hashing.
Static graph-local identity continues to require real content; no pointer digest,
new lifecycle state or fabricated identity is introduced. Service also applies
this check to held references before any URL/path/inline delivery and uses the
ordinary unavailable-media omission/text fallback. Neither projection nor a
failed source load changes journal state. Availability is not negatively cached:
after materialization, reindexing/source loading and held-reference resolution
can be retried normally. This is not codec probing or an automatic LFS fetch.

`MediaRenderProfile(include_audio=False)` explicitly omits audio, or returns the
existing text fallback if supplied. REST accepts `render_profile=raw,no_audio`.
Pygame bridges without a music owner use this opt-out; the runnable client opts
in with its persistent BGM owner. Audio is never loaded as an image.
Projection never mutates the journal, and
prose/choice interaction remains available. This is a bounded opt-out, not a
general codec/capability-negotiation system. Web's historical media view has a
role-substring audio branch that misses `sound_fx` and `*_vox`; it is not a
persistent music owner. Transport slice #574 did not deliver playback; slice 2b
now delivers co-located pygame BGM. Web playback remains pending.

### Control targets and desired music (#571 slice 2a)

Resource identity is the existing `rit_id`, not URL equality or a newly minted
asset id. Fragment `uid` identifies an occurrence (including a one-shot or
restart control). An ongoing slot is a role/handle, not an identity-bearing
entity. Initially there is one BGM slot, `music`:

- Same RIT continues across blocks **and directly adjacent scenes** selecting it.
- Absence of a cue keeps the slot; another RIT replaces it. Stop and deliberate
  restart are explicit, and duplicate delivery of a restart UID cannot restart
  twice. Loop/repetition mode and lifecycle action are distinct axes.
- Local mute/pause/volume survive redraw and authored track changes. Switching
  story/world or client teardown stops old playback; scene changes alone do not.
- Backend output suggests desired presentation, never asserts that playback is
  present or running. Absent targets are harmless; unsupported suggestions must
  not block story interaction. Removing presentation neither deletes cached
  bytes nor edits historical journal records.

`ControlFragment.target` is the discriminated `PresentationTarget` value from
`tangl.presentation.targets`. `fragment_id` and `rit_id` are UUIDs; roles and
handles are exact authored strings. `MediaFragment.presentation_handle` carries
the binding, including through ordinary authored media declarations. A RIT is
not a character. `origin_id` remains provenance, not a media resource id.

The old `ref_id`/`ref_type` and `reference_id`/`reference_type` control fields are
replaced, not retained as aliases. Repo callers, fixtures, Web registry handling
and portable conformance ports now use explicit targets. No runtime persisted
producer of the old control form was found. `ControlFragment.matches()` and
`references()` match current presentations; missing matches are no-ops. Ordinary
`update` patches use `payload` plus explicit patch intent; `delete` removes matched presentations,
not cached asset bytes or historical journal entries. Updates never invent a
missing target. Web supports these registry operations; pygame playback/staging
control realization remains separate.

Addressing a presentation does not require supplying a resource. Delete/stop
uses only the target. `patch_kind="presentation"` with `payload` updates captions,
placement, visibility and existing per-use hints on a matched presentation,
without a descriptor or asset reload. Permitted fields are `text`, `fallback_text`,
`staging_hints`, `presentation_hints`/`hints`, `media_role` and `presentation_handle`.
In these named hint containers, a presentation patch merges only the supplied
coordinates. Omitted coordinates (including repetition) remain unchanged;
explicit null clears a nullable coordinate. Supplying the whole container as
null clears it entirely, while omitting it leaves it alone. Nested coordinate
values, such as a visibility binding or style dictionary, are complete values,
not recursive patches. The operation copies rather than mutating prior hints,
and does not run repetition inheritance that could undo an explicit clear.
This does not change ordinary content/game patches or full typed replacement's
complete-descriptor and same-RIT repetition rules.
For example:

```json
{"uid":"move-alice", "fragment_type":"update",
 "target":{"kind":"handle", "handle":"character:alice"},
 "patch_kind":"presentation",
 "payload":{"text":"Alice speaks", "staging_hints":{"media_x":0.25}}}
```

The default `patch_kind="content"` retains ordinary prose/game patches, including
their `content` and `data` fields, but never applies them to a MediaFragment.
Text content must not be reinterpreted as a media URL or byte source. Media
resource/transport fields (`rit_id`, URL/path/source fields, media content formats,
medium/codec/MIME and sprite-sheet descriptors) are invalid in generic payloads;
authors supply an ordinary typed `media` value instead. No URL-string guessing,
client-state lookup or second media resolver is involved.

An `update` with `media` and no `media_action` replaces only existing matching
media, without upsert. It adopts the complete descriptor rather than merging
stale source fields, but preserves the addressed occurrence UID and inherits
an omitted repeat hint when the RIT is unchanged. Roles, handles and other
per-use fields desired after replacement belong in that descriptor. Already
supported URL/data media need no universal RIT identity; the persistent music
slot retains its separate RIT-identity contract. The pending-media conformance
witness uses this typed replacement shape.

The following are **current DTO shapes**, replacing the earlier proposals.
UUID placeholders stand for real wire UUID strings. A normal resolved media
descriptor starts music; another descriptor with a different RIT replaces it:

```json
{"uid":"cue-1", "fragment_type":"media", "rit_id":"track-A",
 "media_type":"audio", "media_role":"music", "content_format":"url",
 "url":"/media/world/island/theme.wav", "media_format":"wav", "mime_type":"audio/wav",
 "staging_hints":{"media_timing":"loop"}}
```

Replace: an ordinary new occurrence `cue-2` with `rit_id: track-B` and its
service-resolved descriptor. Restating `track-A` while it is current continues;
restating it in a new scene is not an implicit restart. An explicit restart
retains the repetition suggestion on an ordinary resolved descriptor:

```json
{"uid":"restart-1", "fragment_type":"update",
 "target":{"kind":"role", "media_role":"music"},
 "media_action":"restart", "media":{
   "uid":"restart-descriptor", "fragment_type":"media",
   "rit_id":"track-A", "media_type":"audio", "media_role":"music",
   "content_format":"url", "url":"/media/world/island/theme.wav",
   "media_format":"wav", "mime_type":"audio/wav",
   "staging_hints":{"media_timing":"loop"}}}
```

An ordinary `MediaFragment` starts/replaces a selection. A restart is an
`update` with `media_action="restart"` plus an ordinary `media` descriptor, not
an opaque nested patch. It applies to the matching selected resource; it does
not choose a different recording or redefine repetition. Repetition remains
`staging_hints.media_timing="loop"` (or `start` for once). An omitted repeat hint
on a same-RIT restatement retains the prior declaration. Music lifecycle stop
and restart use controls, not the sprite-oriented stop/restart timing hints.
The nested descriptor uses the same resolver as ordinary media. Constructor
form recursively persists it with the existing marker and graph RIT reference.
No second control-only fetching path is introduced. Live controls keep their
UIDs for the later playback owner's restart deduplication; physical application
and audible deduplication are not implemented in this slice.
Resource-less stop and other target examples:

```json
{"uid":"stop-1", "fragment_type":"delete",
 "target":{"kind":"role", "media_role":"music"}}
{"uid":"clear-avatars-1", "fragment_type":"delete",
 "target":{"kind":"role", "media_role":"avatar_im"}}
{"uid":"stop-resource-1", "fragment_type":"delete",
 "target":{"kind":"rit", "rit_id":"track-A"}}
{"uid":"remove-occurrence-1", "fragment_type":"delete",
 "target":{"kind":"fragment", "fragment_id":"cue-1"}}
{"uid":"remove-bob-1", "fragment_type":"delete",
 "target":{"kind":"handle", "handle":"character:bob"}}
```

A RIT target matches active uses of that resource; a fragment target matches
one occurrence. Role targets match current instances without backend enumeration
(for example all current avatars). Handles are stable authored bindings where
needed, not additional entity identities. This is not a client selector/query
language or RPC framework. Native and Web tests include avatar/image controls,
so this vocabulary is not audio-only.

`journal.presentation.desired_music()` folds the canonical journal **read-only**.
It runs in Service's `_build_runtime_envelope`, over full history before the
requested journal window or any capability omission/fallback. Scene/group
boundaries do not clear the slot. Resource changes replace; deletes match the
current occurrence/resource/role/handle; restart events leave selection and
repetition intact. Current desired media is transient projection, not another
persisted state store or mutable Service session.
Only RIT-identified cues bind this persistent slot. Direct locator declarations
without admitted resource identity are outside this contract (#407); no URL
comparison or synthetic asset ID is substituted.

Service-built `RuntimeEnvelope.presentation` is an explicit synchronization
snapshot, including on incremental responses with no new media. Its one key is
`music`; `null` explicitly means empty or unavailable for that delivery profile.
REST resolves it through the same ordinary media resolver used for fragments
and nested control media. The typed payload uses a keyed map, preserving null
through REST's exclude-none policy without custom serializers. Native attached
callers receive the canonical fragment and choose their normal media profile;
only an explicitly requested passthrough profile delivers a local path.
Path-only descriptors cannot be ported by guessing a URL: incompatible profiles
omit/fall back normally, while RIT-backed sources use ordinary scoped routing.
Snapshot values are resolved media, ordinary nonplayable content fallback, or
explicit null. A pending resource's `poll_media` directive belongs only to the
incremental fragment stream; the snapshot maps that resolver result to null.
This does not change polling policy or mutate canonical journal intent.

```json
{"presentation":{"music":null}}
{"presentation":{"music":{
  "uid":"cue-1", "fragment_type":"media",
  "rit_id":"track-A", "media_type":"audio", "media_role":"music",
  "content_format":"url", "url":"/media/world/island/theme.wav",
  "media_format":"wav", "mime_type":"audio/wav",
  "staging_hints":{"media_timing":"loop"}}}}
```

These are snapshots, not new audible restart events. Reconnect/unlock presents
only current desired music: no audible historical effects, restarts or backlog
of track transitions. Exact playback-position restoration is deferred.
Returned journal windows remain historical narrative; their controls/effects
are not a playback queue. The snapshot contains only the final selection, never
historical restart actions, effects, voice or transition events. Omission,
text fallback, missing sources and unmaterialized LFS pointers follow ordinary
media policy without journal mutation. If a static fallback is represented,
its actual RIT identity and format are retained; the original RIT is not relabelled.
On create/get/reconnect, consume the snapshot for music rather than audibly
executing historical journal fragments. Later playback owners may apply fresh
occurrence controls from `resolve_choice`'s live incremental delivery; the
snapshot itself is always synchronization state, never a restart request.
Scene declarations and available service/presentation affordances can advertise
the same suggestion; world-static availability is distinct from current-story
desired presentation. Automatic world/scene/block inheritance and an implicit
return-to-previous-track stack are deferred.

Service stays request-stateless: no playback clocks, timers, mixers, device
state, acknowledgements or hidden ongoing client session. Bounded hints may
describe client-local timing relationships (a 100 ms animation frame, dismissing
an avatar when music starts); clocks and coordination belong to the client.
No choreography is implemented, and story correctness must not depend on media
finishing. Tightly synchronized plugin/socket work would be separate.

Pygame now has one persistent music owner outside image drawing/history. It
resolves current desired music through the bridge's existing PASSTHROUGH profile,
loads only local paths, and keys continuity by RIT identity. Fresh live restart
controls deduplicate by control UID using canonical target matching; snapshots
never execute historical controls. Local mute/volume survive track changes;
story switches and teardown stop playback. Device/media failures log and leave
play usable. Unchanged RITs never restart on snapshot restatement; changed repeat
suggestions take effect on the next load or explicit restart. The Marmoset
opening cue uses ordinary pack-relative inventory lookup; resolved aliases
normalize to the existing resource identifier at materialization, retaining the
authored path for diagnostics. No new persisted state or loader is introduced.

Pygame character barks use ordinary AUDIO/`character_vox` fragments and the same
profile/path resolver, preserving donating source, origin, step, occurrence UID,
handle and caption. Fresh openings and live choice output enqueue serially in
emitted order for the immediate presentation batch. New presentation cancels
unfinished prior dialogue; redraw/preferences do not. Refresh/reconnect/history
never enqueue playback. Deduplication spans queued, active, consumed and skipped
UIDs; distinct occurrences of the same recording may play twice. This is a
client presentation policy, not a new backend lifetime or utterance vocabulary.

A separate voice channel wakes the idle pygame loop with native completion
events. Stale stop/completion events cannot interrupt newer busy playback.
Missing/pointer/unsupported or failed clips skip without blocking later cues or
choices. While voice plays, the music owner multiplies current user gain/mute
by a local attenuation factor, retaining it across adjacent clips. Drain,
cancellation/failure and teardown unduck; track changes inherit attenuation,
and unducking never restarts stopped music. Device initialization/retry policy
is shared with the music owner. No clocks, acknowledgements or audio queue state
cross Service/persistence, and no custom serializer is involved.

Web's persistent playback owner remains a later slice. Local pygame
paths and remote Web URLs are the initial floor; remote pygame audio waits for
a proper shared loading path. Then one-shot effects deduplicate by occurrence
UID: two executions of the same authored node produce distinct occurrences,
whereas refetching one occurrence is silent. Automatic voice selection remains
later work. No TTS/Vocals, spatial sound, general crossfade/ducking specification,
playlists, precise seeking,
seamless-loop editing or general scheduling is included. Packs prepare loopable,
level-matched files; full soundtrack masters stay outside the repository.

---

## Media Module Map

```text
tangl.media
├── Types          → media_data_type.py    (MediaDataType enum: IMAGE, VECTOR, AUDIO, etc.)
│                  → media_role.py         (MediaRole enum: narrative_im, dialog_im, staged_im, etc.)
│                  → type_hints.py         (Media type aliases)
├── Resource       → media_resource/
│                  → media_resource/media_resource_inv_tag.py  (MediaRIT: content-addressed entity)
│                  → media_resource/media_resource_registry.py (MediaResourceRegistry)
│                  → media_resource/media_inventory.py         (MediaInventory: provisioner-facing adapter)
│                  → media_resource/media_dependency.py        (MediaDep: dependency edge for media)
│                  → media_resource/media_provisioning.py      (MediaProvisioner, MediaInventoryProvisioner, MediaSpecProvisioner)
│                  → media_resource/resource_manager.py        (ResourceManager: directory indexing + lookup)
├── Creators       → media_creators/
│                  → media_creators/media_spec.py             (MediaSpec, MediaResolutionClass, on_adapt_media_spec, on_create_media)
│                  → media_creators/checker_forge/            (deterministic in-process harness)
│                  → media_creators/comfy_forge/              (ComfyUI worker backend + workflow spec)
│                  → media_creators/svg_forge/                (SVG composition, partial)
│                  → media_creators/stable_forge/             (Stable Diffusion adapters, partial)
│                  → media_creators/tts_forge/                (text-to-speech adapters, stub/partial)
│                  → media_creators/raster_forge/             (raster assembly, stub)
├── Runtime hooks  → phase_hooks.py                           (pending-job reconcile/dispatch once per planning pass)
│                  → worker_dispatcher.py                     (async submit/poll result protocol)
├── Dispatch       → dispatch.py                              (media_dispatch registry, MediaTask)
│                  → dispatch_handlers.py                     (system resource manager provider)
├── Scoping        → story_media.py                           (story-scoped ResourceManager factory)
│                  → system_media.py                          (system-scoped ResourceManager singleton)
└── Journal (separate package)
                   → tangl.journal.fragments                  (MediaFragment: journal output type)
                   → tangl.presentation.hints                 (StagingHints: client presentation metadata)
```

---

## How Media Dependencies Differ from Concept Dependencies

Media provisioning reuses the VM's dependency/offer/resolver machinery but differs
from concept provisioning in several important ways. Understanding these
differences is key to understanding the media package.

### Same Pattern

Both media and concept dependencies follow the same structural lifecycle:

1. **Script declares** intent (a block needs an image; a scene needs an actor)
2. **Compiler creates** a dependency edge with an open destination
3. **Planning resolves** the dependency by finding or creating a provider
4. **Journal emits** a fragment referencing the resolved provider
5. **Service dereferences** the provider for client delivery

Both use `Dependency` edges, `Requirement` specifications, `ProvisionOffer`
objects, and the resolver's offer-selection pipeline. `MediaDep` extends
`Dependency[MediaRIT]` just as `Role` extends `Dependency[Actor]`.

### Key Differences

**Media dependencies are typically soft.** Missing an actor for a role is usually
a hard failure; the scene cannot render without its villain. Missing a background
image is usually a soft failure; the prose still works, the client shows a
placeholder or nothing. This is reflected in `MediaDep` defaulting
`hard_requirement=False`.

**Media has specialized provisioners.** Concept provisioning uses the VM's
`FindProvisioner`, `TemplateProvisioner`, and `TokenProvisioner` through
standard dispatch hooks. Media provisioning uses:

- `MediaProvisioner` for direct registry/path/data-backed matches
- `MediaInventoryProvisioner` for authority-chain inventory matches
- `MediaSpecProvisioner` for dependency-carried inline `MediaSpec` objects

The offer interface is the same (`ProvisionOffer`), but the search spaces are
different.

**Media inventories are scoped by deployment, not by graph hierarchy.**
Concept templates live in the story's `TemplateRegistry` and are scoped by the
graph hierarchy. Media inventories are scoped by deployment topology:

| Scope     | Source                           | Lifecycle          |
|-----------|----------------------------------|--------------------|
| `sys`     | System media directory           | Process lifetime   |
| `world`   | World bundle media directories   | World load lifetime|
| `story`   | Story-instance media directory   | Story session      |

Resolution order is `story → world → sys` unless scope is explicitly pinned.
This mirrors the dispatch authority chain but operates on registries of media
files, not on behavior registries.

**Media has a creator pipeline that concepts do not.** Concepts are found or
created from templates; both are graph-native operations. Media can additionally
be *generated* from specs via external services or local forges (image
generation, TTS, SVG composition, deterministic test harnesses). The creator
pipeline (`MediaSpec` → adapt → create/register) has no concept-side equivalent
because concept creation is always structural.

**MediaRIT is content-addressed; concepts are identity-addressed.** A `MediaRIT`
is identified primarily by content hash or adapted-spec hash; two identical files
are the same resource regardless of filename. Actors and locations are identified
by `uid`; two actors with identical fields are still different entities.
Content-addressing enables deduplication and caching across stories and sessions.

### Static Inventory Digest Index

`MediaResourceRegistry` keeps a derived, in-memory map from content digest to
the first static record carrying that digest. A record is eligible when it is
`RESOLVED` and already has `preset_content_hash`; normal file indexing meets
that condition because `MediaRIT.from_source()` records the digest once. The map
is rebuilt from `members` at initialization, copy/pickle restoration, and the
start of every `index()` batch. Normal add, overwrite, remove, and clear calls
update it incrementally. It is not a persisted field or part of registry value
equality.

`MediaRIT` fields remain mutable. Re-adding a changed record refreshes its
registered digest/status, and ordinary containment falls back to selector lookup
when it observes a direct mutation that the derived view did not see, then
repairs the view. Pending, running, failed, and other dynamic records never
enter an empty digest bucket and retain ordinary selector semantics. This keeps
static bulk indexing linear while preserving existing mutable-media behavior;
it deliberately does not optimize mixed dynamic inventories.

---

## Component Design

### MediaResourceInventoryTag (MediaRIT)

The indirection entity that decouples narrative references from actual media
storage. A `MediaRIT` wraps one media resource (an image, an audio clip, an SVG
document) and provides:

- **Content hash** for content-addressed deduplication and caching
- **Data type** classification (`IMAGE`, `VECTOR`, `AUDIO`, etc.)
- **Source reference** — one of file path, in-memory data, or generated-spec provenance
- **Lifecycle metadata** — status, worker/job info, timestamps, persistence policy
- **Spec provenance** — adapted/executed spec payloads and hashes for generated media

`MediaRIT` extends `RegistryAware` and `HasContent`. It does *not*
extend `GraphItem`; RITs can live in registries outside any graph. When a media
dependency is resolved, the accepted RIT may be copied into the story graph as a
graph-local entity, but inventory-scoped registries remain the authoritative
source for static assets.

Current rit-backed journal persistence resolves resource IDs only through the
restored story graph. Static inventory resources must therefore be admitted before
emission using `MediaInventoryProvisioner.graph_local_copy` and normal graph
registration; follow the returned provider's actual UID because content reuse can
select an existing graph record. The source stays owned by its inventory, and
repeat admission reuses the graph member. The constructor-form plus JSON ledger
regression covers this without a restore-time world lookup or fragment-embedded
resource bypass.

Graph-local copies are a **stopgap**, not a universal ownership contract.
[The #284 design direction](https://github.com/derekmerck/storytangl/issues/284#issuecomment-6330005455)
is catalog-backed resource selection/materialization with source provenance and
scoped canonical resources plus graph-local bookkeeping. That representation and
request/provider work are deferred; this stopgap adds no serializers, Singleton
design, requests or dummy dependency owners. Optional consumers with a finite
palette may admit it at the existing construction boundary and keep composition
read-only. This does not change direct graph-only restoration or close #284/#400.

**What a MediaRIT does NOT carry:** client-relative URLs, transport format
decisions, or presentation hints. Those belong on `MediaFragment` (journal layer)
and the service dereferencing pipeline.


### MediaDep (`media_dependency.py`)

Dependency edge linking a structural node to a media resource.
`MediaDep(Dependency[MediaRIT])` with a `model_validator` that constructs a
standard `Requirement` from authored media declaration fields (`media_id`,
`media_path`, `media_data`, `media_spec`).

**Dual representation.** `MediaDep` carries both the structured declaration
fields (`media_id`, `scope`, `media_role`, `script_spec`, `realized_spec`,
`final_spec`) and the derived `Requirement` that the provisioning pipeline
consumes. The declaration fields are authoring provenance; the requirement is
the live provisioning contract.

**Three resolution paths based on authored input:**

1. **`media_id` or `media_path`** → identifier-based lookup in media registries.
   The requirement carries `has_identifier` and `authored_path`.
2. **`media_data`** → inline data. The requirement carries a fallback template
   `MediaRIT` for direct use.
3. **`media_spec`** → generative recipe. The spec is stored on the dependency and
   fed into the spec provisioner at planning time.


### Provisioners (`media_provisioning.py`)

Three provisioner types generate offers for media dependencies:

**`MediaProvisioner`** operates on directly attached `MediaResourceRegistry`
instances. It searches by identifier, and if CREATE policy is allowed and a
template with inline data exists, creates a new RIT and registers it.

**`MediaInventoryProvisioner`** operates on authority-chain-discovered
`MediaInventory` instances. It searches all inventories with a selector derived
from the requirement and offers EXISTING matches. The accept callback produces a
graph-local copy of the candidate RIT when needed.

**`MediaSpecProvisioner`** operates on dependency-carried inline `MediaSpec`
objects. It adapts the spec against runtime context, uses the adapted-spec
fingerprint as the identifier, reuses an existing story-scoped RIT when present,
or offers CREATE through `materialize_rit_from_spec`.

All three yield standard `ProvisionOffer` objects that the resolver's selection
pipeline ranks and accepts.


### ResourceManager (`resource_manager.py`)

Directory indexing and lookup utilities for one inventory scope. A `ResourceManager`
wraps a `MediaResourceRegistry` with:

- **`index_directory(subdir)`** — scans a folder, creates `MediaRIT` entries,
  applies default tags and optional index handlers
- **`register_file(path)`** — indexes one newly created file into the registry
- **`get_rit(alias)`** — lookup by label, identifier, hash, or relative filename
- **`get_url(rit)`** — deterministic URL-style path derivation from content hash

`get_rit` keeps exact label → general identifier → first basename-or-root-relative
match precedence and registry insertion order, including basename matches outside
the root. Its manager-local derived memo reuses only
`(record.path, resource_path, str(record.path)) → relative string | None` (`None` means lexical
`relative_to` rejected that path/root pair). Both path components are immutable;
changed path/root values therefore select a new key without mutation hooks.
The spelling component distinguishes case-fold-equal Windows paths whose relative
strings differ; it does not change matching or normalize paths/case.
No path resolution, case normalization, stat or admission policy is added.
The manager's lifetime bounds this disposable memo; obsolete value pairs may
remain until the manager is discarded. Entries contain no records, UIDs or graph
pointers and are not identity or persistence state. No serializer changes are
needed. Label/identifier checks, basename checks and registry membership/path
reads remain live on every query: add/remove/overwrite/clear, handlers, direct
relabeling and late registration after a miss need no cache repair. This is not
a record-result, negative-alias-query cache or generic alias index.

Two factory functions create scoped managers:

- **`get_system_resource_manager()`** — cached singleton for the system media
  directory. Loaded once per process.
- **`get_story_resource_manager(story_id)`** — per-story directory. Created on
  demand and removed when a story is dropped.

World-scoped managers are created by loader/compiler infrastructure during world
loading and attached to world facets.

**Sprite sheets ride on their still.** `tangl.media.sprite_sheets` owns
everything that turns an authored sheet into the client-facing
`tangl.presentation.sprite_sheet.SpriteSheetManifest`: the Aseprite export reader
(trim offsets, per-frame pivots from slice keys, ping-pong repeat, and a refusal
for anything it cannot honour), the filename and compact shorthands, and
indexing. A world index handler may set `MediaRIT.sheet_declaration` to declare a
sheet's target still, grid, clip, and timing, or to `False` to reject sheet
classification. After handlers run, the legacy `SheetDeclaration.parse()` grammar
fills only absent declarations. After every indexing pass, `link_sprite_sheets`
consumes the declaration, attaches each one's manifest -- read from its sidecar
export or expanded from its declaration -- and adds a `SpriteSheetRef` to the still
it names in the same directory. Every clip name must lead to one sheet, so two
sheets may not define one clip, and a sheet with no clips, which answers to any
name, must be its still's only sheet. Two
constraints fix that design. Linking must run across files, since a sheet always
sorts before its still. And the reference must travel *with* the still: a story
copies the still's record into its own graph, where the world's inventory is no
longer reachable, so a sheet looked up at payload time would be found in a quick
test and missing in every live session. The ref is plain data, so a saved graph
carries no class path for it.

Worlds that choose the standard hyphenated convention can return
`index_standard_filename` from `get_media_index_handlers()`. It adds
`subject:<first-segment>` and `tag:<segment>` metadata without changing the
filename label. A grid segment declares a sheet, its preceding segment is the
clip, and a following `ms` or `s` segment supplies total duration. This helper is
never installed globally, so worlds that do not opt in retain the legacy parser
and their existing inventory records.


### MediaFragment and StagingHints

`MediaFragment` lives in `tangl.journal.fragments`, not in `tangl.media`,
because it is cross-cutting journal output consumed by both story (emission)
and service (dereferencing). `StagingHints` lives in `tangl.presentation.hints`
because it is client-facing staging vocabulary. `tangl.journal.media` remains a
fragment-only compatibility import path.

**`MediaFragment(ContentFragment)`** carries:

- `content` — a `MediaRIT`, URL string, raw data, or dict payload
- `content_format` — `"rit"`, `"url"`, `"data"`, `"json"`, `"xml"`
- `content_type` — `MediaDataType` classification
- `media_role` — narrative intent (for example `"narrative_im"`, `"dialog_im"`)
- `speaker_id` — optional resolved character/provider UUID, independent of the
  resource, source and origin IDs; retained by ordinary URL/path delivery
- `scope` — inventory scope for service-layer resolution
- `staging_hints` — optional `StagingHints` for client presentation

Shape is presentation metadata, not narrative intent. Authors use one
`narrative_im` role plus `staging_hints.media_shape`; they do not encode
landscape, portrait, or square geometry into the role name.

**`StagingHints`** carries client-facing suggestions: shape, size, position,
transition, duration, timing. These are hints, not commands; the client decides
how to interpret them based on its capabilities.

**The RIT-to-client boundary.** Story journal handlers emit
`MediaFragment(content=rit, content_format="rit")`. The service layer's
`media_fragment_to_payload` translates RIT content into client-appropriate URLs,
inline data, passthrough paths, poll directives, or fallback content. This is
the one place where media indirection is resolved; story code never constructs
client-facing media payloads.

Every payload carries the fragment's `staging_hints`, and a still with sprite
sheets carries `sprite_sheets`: each sheet resolved through the same function as
the still, so URL sits beside URL and bytes beside bytes, with its manifest. That
includes a static fallback standing in for pending media, which is a still like
any other.
Earlier the payload dropped staging hints entirely, which an in-process client
never noticed and a remote client could not work around.

Authored base portraits can declare `speaker: host` alongside `name`,
`media_role: avatar_im` and `staging_hints`. The existing scoped speaker binder
resolves the exact key and current Role/Setting provider at JOURNAL time;
this requires adoption of the naming binder, not a global actor scan or display
name matching. The resulting fragment carries `speaker_id`, not the symbolic
reference. `presentation_handle` still distinguishes deliberate separate
presentations of one speaker. pygame replaces associated avatar/dialog portraits
in place, inheriting omitted staging while retaining explicit false flip.
Staging defaults do not assert a supplied coordinate. No selected packed art
leaves the explicit base intact. Scrolling shows the final expression per speaker;
#587's first pygame slice pairs following generated media with its preceding
attributed line for optional compact local paging. Audio remains batch-applied.


### Creator Pipeline (`media_creators/`)

Infrastructure for generating media from declarative specs. This is the least
mature part of the media package, but it is no longer just scaffolding: the
dispatch registries, spec base class, sync/async lifecycle hooks, and a
deterministic checker harness are all active.

**`MediaSpec(Entity)`** is the base class for generation specifications. It
provides two dispatch-backed methods:

- `adapt_spec(ref, ctx)` → dispatches through `on_adapt_media_spec` to inject
  context-specific details (for example character appearance into an image prompt).
  An adapter may replace a semantic request subtype with a different,
  backend-specific `MediaSpec` subtype; it is not restricted to refining the
  original class.
- `create_media(ref, ctx)` → dispatches through `on_create_media` to invoke the
  appropriate forge, returning `(media_data, realized_spec)`

**`on_adapt_media_spec`** is ordered dispatch over one original spec object.
In-place mutations are visible to subsequent handlers. Returned replacement
specs are collected independently; last non-``None`` result wins, and is not
fed into later handlers. This supports a semantic request adapting to a
backend-specific `MediaSpec` subtype without making the registry a general
reducer. **`on_create_media`** uses first-result aggregation; the first forge
that handles the resulting backend spec type wins. A generated RIT therefore
preserves three distinct payloads: `derivation_spec` is the semantic request,
`adapted_spec` is the backend request used for cache identity, and
`execution_spec` is the concrete backend request returned by the creator.

**Spec payloads and identity.** A generated RIT retains three stored payloads:
the semantic derivation request, the adapted backend request, and the realized
execution request. ``MediaSpec.normalized_spec_payload()`` is that stored
request/provenance form. ``MediaSpec.fingerprint_payload()`` is its rendering
identity projection, which defaults to the normalized payload; ``spec_fingerprint()``
hashes only that projection. A backend may retain non-rendering provenance
without making it part of cache identity. Consequently, a reused RIT retains
the provenance of its first realization while a later equivalent dependency may
carry different non-rendering request provenance. That is normal cache behavior.

**Creator implementations currently present:**

| Forge | Media type | Status |
|-------|------------|--------|
| `checker_forge` | IMAGE | Active deterministic harness used to prove sync/async pipeline slices |
| `comfy_forge` | IMAGE | Active ComfyUI backend with workflow-backed specs, async dispatch, and optional `FAST_SYNC` creation |
| `dicebear_forge` | VECTOR | Active local deterministic portrait example; one CC0 Lorelei style, not a general style catalog |
| `svg_text_forge` | VECTOR | Active local deterministic printable-text leaf with one fixed profile |
| `svg_forge` | VECTOR | Partial — group/transform/viewbox infrastructure exists |
| `stable_forge` | IMAGE | Partial — API client and spec model exist |
| `tts_forge` | AUDIO | Partial/stub — API clients exist, worker-backed flow deferred |
| `raster_forge` | IMAGE | Stub |

The DiceBear example is deliberately narrow: a renderer-neutral `PortraitSpec`
maps a small set of normalized look traits into one locally installed Lorelei
definition. The official DiceBear core provides the generated SVG and resolved
options; the exact definition content hash and package version are part of the
backend request. Unsupported traits remain provenance, but are excluded from
the adapted-spec fingerprint because they cannot change the rendered output.
There is no HTTP renderer path or style-selection catalog at this layer.

`PrintableTextSpec` is the corresponding generic text leaf: an ordered sequence
of printable lines with a semantic default profile that preserves exact source
lines. Its adapter produces a fully resolved `SvgTextSpec` with deterministic
dimensions derived from the resolved line count, plus padding, font, colors,
and adapter version; `SvgTextForge` emits XML-safe standalone SVG. The first
consumer-specific `credential_card` profile deterministically wraps into a
fixed-width, monospaced card-text layout. Its execution layout is capped at
the available card height with a final ellipsis, while the semantic request
retains the complete source wording as derivation provenance. This remains
deliberately narrower than a general text-layout system: font measurement, rich
text, and template rendering remain outside the contract. The semantic request
and resolved SVG request retain the normal derivation/adapted/execution RIT
provenance split.

`composition_forge` is the first one-level consumer of this distinction. A
`CompositionSpec` persists ordered `CompositionInputRef` values with each child
RIT UUID, content hash, role, and layout offset. Before a new parent is created,
media-owned resolution loads those graph-owned children and verifies their live
content hashes. The compositor receives only that resolved SVG plan; it has no
graph, provisioning, world, or credentials knowledge. Composition identity
projects child content hashes, roles, layout, canvas, treatment, and compositor
version while excluding RIT UUIDs, so equivalent child content can reuse a
parent even when supplied by distinct child RIT instances. This is deliberately
one level only; it is not a generic media DAG or recursive renderer.

The creator pipeline will continue to change as richer worker-backed forges and
named spec registries take final shape. The stable commitments are the dispatch
pattern, the two-phase adapt→create contract, and the use of story-scoped
generated RITs as the topological satisfaction point for media deps. The
current Comfy worker endpoint is resolved through one shared settings helper;
today that helper reads `content.apis.stableforge.comfy_workers[0]`, but that
Dynaconf layout is intentionally treated as an implementation detail.
`ComfySpec` keeps the stable-aligned authored fields (`prompt`, `n_prompt`,
`model`, `seed`, `sampler`, `iterations`, `dims`) and materializes a concrete
workflow into `adapted_spec` before either async dispatch or `FAST_SYNC`
creation. As of March 30, 2026, the Comfy adaptation path also uses a small
transient `MediaShotPlan` microconcept during `adapt_spec()`: the gathered
runtime namespace is copied into media-private scratch state, small shot
defaults such as `shot_type="portrait"` or `shot_type="establishing"` are
resolved there, and the resulting plan is then mapped back onto `ComfySpec`
before workflow materialization. This keeps backend workflow assembly
mechanical while preserving the existing dispatch-backed adapt→create contract.


### Dispatch and Phase Hooks (`dispatch.py`, `dispatch_handlers.py`, `phase_hooks.py`)

`media_dispatch` is a standalone `BehaviorRegistry` for media-specific tasks.
Today it has one concrete task: `GET_SYSTEM_RESOURCE_MANAGER`, which returns the
cached system-level `ResourceManager`. This exists so the system media manager
can be overridden or extended without import-time coupling.

The package also installs VM `on_provision` hooks in `phase_hooks.py`:

- **`reconcile_media_jobs`** polls async worker jobs once per planning pass and
  updates story-scoped pending/running RITs
- **`dispatch_media_jobs`** submits newly accepted pending RITs once per
  planning pass

These hooks make the async creator lifecycle part of ordinary planning rather
than a separate sidecar pipeline.

---

## Cross-Cutting Design Decisions

### Client Capability Tiers, and What a Payload Declares

A RIT is a structured object the way markdown is a structured language: a capable
client can accept the structured form and resolve it itself, while a simpler one
asks the server for something directly usable. `MediaRenderProfile` x
`MediaContentProfile` is that negotiation, and the client's appetite picks the
tier.

**The rule.** `content_format` on a DTO describes **what that payload carries**,
never what the fragment was authored as. A dereferenced RIT is a URL, or bytes, or
a path — never still a `"rit"`. `_base_payload` therefore takes the representation
as a required argument: defaulting it made "forgot to relabel" the silent
fallback, and `MEDIA_SERVER` shipped dereferenced payloads labelled `"rit"` for
long enough that the web client encoded the lie as a pending-media check.

Unresolved placeholders carry `content_format: "json"`, not a loadable source.
Fragment DTOs retain the structured object under `content`; the service media
payload keeps its existing flattened JSON fields. Neither representation is a
Python repr string. Text clients name the resource and `unresolved_reason`;
image/audio clients must not interpret the placeholder's `name` as a source.

| Tier | Profile | Payload | Built |
|---|---|---|---|
| Inline bytes | `INLINE_DATA` | `content_format: "data"` (b64) or `"xml"` (SVG source) | yes |
| Served URL | `MEDIA_SERVER` | `content_format: "url"` | yes |
| In-process path | `PASSTHROUGH` | `content_format: "path"` | yes |
| RIT reference | *(`RIT_REF`)* | `content_format: "rit"` + `rit_id`, client resolves | **no** |

`rit_id` already travels on every RIT-backed payload, naming **the resource that
payload represents** — which is not always the fragment's own. A pending resource
served through a static fallback carries the fallback's bytes, so it carries the
fallback's identity; reading it off the fragment would describe one asset with
another's id. It is useful provenance now, and it is the handle the fourth tier
would key on later. That is not a claim the fourth tier already works.

**What the fourth tier needs, when someone wants it.** A `RIT_REF` profile, and a
route — `GET /media/rit/{id}?format=&max_dim=`. There is none today;
`apps/server/.../media_server.py` is static mounts whose paths derive from the
RIT's *filename*.

That route is also the only sane home for **rasterize and resize**, which the
profile cannot express. `MediaContentProfile` chooses a transport
*representation*, never a *transformation*. `MediaPendingPolicy` already covers
the lifecycle question (`POLL` / `FALLBACK` / `DISCARD`), which is the axis a pure
format negotiation like `Accept:` does not have — a markdown-capable client never
has to wait for its markdown to finish generating.

**Playdate PDI.** A world can ship a precompiled one-bit PDI as a static
image resource. The backend serves that file through the ordinary media URL
without the Playdate SDK. If a future client profile requests a generated PDI
variant, the generator can rasterize an SVG through the existing renderer and
prepare one-bit pixels with Pillow. Writing the PDI requires either an optional
configured `pdc` compiler or a small format adapter. Reuse the SVG source
and cache the derivative by source hash, dimensions, dither policy, and
renderer and encoder versions.
[Panic SDK image documentation](https://sdk.play.date/3.1.2/)
· [Community PDI format notes](https://github.com/cranksters/playdate-reverse-engineering/blob/main/formats/pdi.md)

**Backing-store routing is a third axis and does not belong here.** Serving some
data types from the media server and others from a CMS is *server configuration*
with a deployment's lifetime; the render profile is per-request *client* policy.
One knob for both would let a client reroute storage. `_url_prefix` branches on
scope alone; a `(scope, data_type) -> resolver` map would land there, configured
through `tangl.config.settings` beside the rest of `[service.paths]`.

The prose side of this negotiation is declared but inert:
`ContentFragment.content_format` exists, nothing produces it, and the web client
escapes markup and renders it as literal text. A `ProseContentProfile` would be
the symmetric surface, and the rich CLI port is its first plausible consumer.

### Media as a Symmetric Partner to Prose

The media package handles the *non-textual* output dimension of narrative:
images, audio, video, vectors. A future or expanding prose system handles the
*textual* output dimension: narrator voice, character speech, focalization,
epistemic state.

These are symmetric concerns:

| Dimension | Input | Adaptation | Output |
|-----------|-------|------------|--------|
| **Media** | `MediaSpec` | `on_adapt_media_spec` (context → refined spec) | `MediaRIT` → `MediaFragment` |
| **Prose** | intent/template | discourse context → refined text | prose fragments |

Both follow the same pattern: authored intent is adapted to runtime context,
then materialized into a concrete artifact. Both produce journal fragments that
the service layer transforms for client delivery. The media package establishes
the dispatch-backed adapt/create pattern that prose-adjacent systems can reuse.

### Shared Transient Composition Pattern

Media and prose now each have one concrete example of a broader pattern:

`assembled namespace + request-specific context -> transient microconcept -> materialized output`

- **Dialog / prose** uses authored `DialogMuBlock` values for ordinary post-merge
  `compose_journal` rewriting and optionally stored/pre-parsed ordered input.
  Bound names/media live in fresh projected fragments, not on authored values.
- **Media** currently uses `MediaShotPlan` during pre-provision `adapt_spec()`
  before a `MediaRIT` is created or a worker job is dispatched.

This similarity is real, but the lifecycle seam is different enough that the
engine does **not** currently define one shared runtime abstraction for both.
Dialog composition rewrites already-emitted fragments. Media composition
assembles a generation recipe before provisioning. Treating both as the same
dispatch surface too early would blur an important boundary between
story/journal work and media/provisioning work.

The design commitment for now is therefore narrower:

- keep the namespace as the raw scoped input surface,
- keep bound projection state local to the subsystem and phase that owns it;
  authored mu-block ownership can independently opt into embedded persistence,
- and defer any shared "request-scoped contributor" or nested/DAG dispatch
  abstraction until at least one more concrete workflow proves the common
  pressure.

One likely future pressure is request-specific enrichment. Dialog already binds
speaker-facing media payloads by calling entity hooks such as
`adapt_look_media_spec(...)` with context like `media_role="dialog_im"` and
speaker attitude. Media currently still leans more heavily on namespace
snapshots. If multiple consumers begin performing the same late-bound
entity-method calls with different request contexts, that is the moment a
general request-scoped contribution protocol will have earned its complexity.

The opt-in `tangl.prose.portraits` backend uses ordinary packed inventory
references, not generation or runtime face composition. A typed prose-side
declaration owns looks and exact attitude-to-expression policy; UPDATE binds
their finite resources through soft MediaDeps. `MediaInventoryProvisioner.bind_named`
is the same named-alias prelink used by ordinary block media, not a second palette
loader. JOURNAL selects only admitted graph-owned RITs and emits following
`dialog_im` fragments. Selection never copies or registers assets. Fallback stays
inside the nominated look: usable expression variant, usable base/neutral, none.
Normal service dereferencing, source inventory ownership, graph-reference
restoration, and explicit block/base staging remain unchanged. See
[packed portrait authoring](../prose/PROSE_DESIGN.md#packed-portraits-on-nominated-looks-562-backend-slice).

### Indirection Through Content-Addressed Inventory

The `MediaRIT` layer exists so that narrative structure never carries raw media
bytes or transport URLs. Scripts reference media by name or spec; the inventory
resolves names to content-addressed entities; the service layer resolves entities
to client formats. This three-step indirection enables:

- **Deduplication** — same image used in ten scenes is stored once
- **Caching** — content hash is a natural cache key
- **Transport independence** — same RIT becomes a URL, inline blob, or path
  depending on client
- **Reproducibility** — content hash or adapted-spec hash in the patch log proves
  exactly which media was selected or generated

### Scoped Inventories Mirror Dispatch Authorities

The three inventory scopes (`sys`, `world`, `story`) mirror the three dispatch
authority tiers (global, application, local). This is not accidental; media
resources have the same scoping semantics as behavior registries:

- System media are available everywhere (like global dispatch handlers)
- World media are available to all stories from that world (like application
  handlers)
- Story media are available only to one story instance (like local handlers)

Resolution order (`story → world → sys`) ensures the most specific scope wins,
just as local dispatch handlers override application handlers.

### Soft Dependencies by Default

Media declarations default to `hard_requirement=False`. A story should still be
playable, still produce coherent prose and choices, when media is unavailable.
This is both a practical concern (generated media may be slow or fail) and a
philosophical one: the journal's textual content is the primary narrative
artifact; media enriches it but does not replace it.

Authors can override with `hard_requirement=True` for cases where media is
structurally necessary (for example a puzzle that requires examining an image).

---

## Architectural Principles at the Media Layer

### Inventory, Not Generation

The core media pipeline is about *tracking and resolving references*, not about
*creating content*. The creator pipeline is an optional extension. A fully
functional media system can run entirely on pre-authored static assets. This
keeps the critical path simple and testable.

### Same Offer Protocol, Different Search Spaces

Media provisioners yield the same `ProvisionOffer` objects as concept
provisioners. The resolver does not need to know whether it is selecting an
actor or an image; it sees offers with policies, priorities, and callbacks. The
search spaces are different (media registries vs. entity groups), but the
selection mechanics are identical. This reuse is deliberate and should be
preserved.

### Creator Pipeline Is a Deferred-But-Real Concern

The adapt/create dispatch infrastructure exists, the pending-RIT lifecycle is
wired into planning, and the checker harness proves the sync and async code
paths. But worker-backed external forges, named spec registries, richer authoring,
and anticipatory affordances are still in motion. Current decisions (spec base
class, two-phase dispatch, pending RIT as topological satisfaction, first-result
aggregation for creation) are commitments; specific forge backends are not.

---

## Related Documents

| Document | Location | Status |
|----------|----------|--------|
| Public media entry point | `docs/src/design/MEDIA_DESIGN.md` | Current summary and canonical pointer |
| Generative media design | `docs/src/design/GENERATIVE_MEDIA_DESIGN.md` | Current active implementation/design note |
| Media resurrection plan | `docs/notes/media_resurrection_plan.md` | Current execution plan |
| Media client contract | `docs/notes/media_client.md` | Current (JSON fragment examples) |
| Media creator notes | `engine/src/tangl/media/media_creators/notes.md` | Stub (forge vocabulary) |
| Presence/prose contract | `docs/src/design/story/PRESENCE_PROSE_CONTRACT.md` | Active spike (symmetric to media) |
| Story design | `engine/src/tangl/story/STORY_DESIGN.md` | Current |
| VM design (provisioning) | `engine/src/tangl/vm/VM_DESIGN.md` | Current |
| Service design | `engine/src/tangl/service/SERVICE_DESIGN.md` | Current |

---

*See `STORY_DESIGN.md` for how story declares and emits media dependencies.
See `VM_DESIGN.md` for the provisioning mechanics that media provisioners
participate in. See `SERVICE_DESIGN.md` for how the service layer dereferences
`MediaRIT` into client-facing formats.*
