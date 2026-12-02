# TanglBit: a constrained implementation witness

*Research note, December 2, 2026. This records a working experiment and
its implications, not a new normative client specification.*

[TanglBit](https://github.com/derekmerck/storytangl/tree/main/apps/tanglbit)
is a small Lua client for Playdate's 400 × 240 one-bit display. The point of
the experiment is not just that a story can run on another machine. An
implementation with deliberately limited resources is a useful witness
for the sufficiency of a slice of the StoryTangl specification.

## What worked

The client plays the ordinary Crossroads Inn sponsor-first world through the
existing HTTP/JSON Service, using its authentication and server-issued choice
IDs. The graph, traversal, provisioning, effects and ledger remain on the
server. The client keeps reading position and choice focus, renders the
returned fragments, and submits a choice only upon confirmation.

A separate opt-in media probe extends that floor with a one-bit illustration,
a portrait and a looping four-voice MIDI theme. On December 2 the physical
handheld opened the probe over Wi-Fi, displayed the downloaded PDI illustration
and played the downloaded score. Its compiled package contained Lua and
metadata, not the media assets. The Simulator also demonstrated the
downloaded portrait, image removal and return as the passage changes, and
a replacement score fetched by the same build. See
[PR #769](https://github.com/derekmerck/storytangl/pull/769) and the
[client README](https://github.com/derekmerck/storytangl/blob/main/apps/tanglbit/README.md)
for setup and the evidence boundary.

## Parametric appearance, native representation

The portrait is especially interesting. Aria's 72 × 72 picture is not a
bespoke drawing made for Playdate: it comes from the same DiceBear portrait
forge exercised by the credentials experiment. The probe passes
`PortraitSpec(label="aria", identity_key="crossroads.aria", explicit_seed="aria")`
through `adapt_portrait_spec` and `DiceBearForge.create_media` to produce a
Lorelei SVG. Rasterization, monochrome thresholding and Panic's `pdc` compiler
produce the native PDI. The
[media probe](https://github.com/derekmerck/storytangl/tree/main/apps/tanglbit/notes/worlds/tanglbit_music_probe)
documents the recipe; its manifest records source and output hashes.

This is an instance of the intended separation between a character's
parametric appearance, the realization of that appearance as artwork, and a
representation suited to a particular client. Aria is fixed in this probe;
the world serves prepared bytes. It does not yet demonstrate live portrait
generation, automatic selection of PDI, or derivative creation for newly
provisioned actors. But the recipe suggests how the existing appearance
pipeline could realize a newly bound NPC without changing the handheld
program or requiring an author to draw each portrait. The client need not
know how the avatar was generated.

Music exposes a similar distinction: the probe sends a small score rather
than recorded audio. Its Lua fixed-tempo reader drives the native sequencer
with four fixed voices. A score with a separately declared instrument palette
could also have a recorded rendition for clients without synthesis support.
The current probe does not implement that general contract.

## A minimal slice, not a minimal engine

For a specified narrative interaction slice, ask which resources are
sufficient to realize it. A working implementation establishes an upper
bound on the required capabilities, not a proof of mathematical minimality.
The resources are a vector rather than a single number: screen and input
facilities, network and storage, memory and computation, media formats,
and which responsibilities are delegated to another machine.

| Resource | TanglBit witness |
| --- | --- |
| Display | Monochrome pixels, text measurement, clipping and scrolling |
| Input | Directional movement or crank; separate explicit confirmation |
| Transport | HTTP/JSON, authentication, opaque server-issued edge IDs |
| Presentation state | Reading offset, choice focus, current passage and media |
| Artwork | Prepared one-bit bitmap; no SVG renderer needed on device |
| Music | Fixed-tempo score reader and native synthesis |
| Execution | Remote authoritative Service; no local graph VM |

The useful abstraction of the input surface is not a specific widget or
button arrangement. Reading position, choice focus and commitment are
distinct. The player can scroll a passage without committing an action.
At the end of the prose, movement advances focus into choices, and reverse
movement returns to reading. Confirmation submits the selected edge. This
policy differs from the desktop clients while preserving the same semantic
distinction.

A constrained client also exposes omissions that a richer implementation can
hide. A small font may lose glyphs in a proper name. A short viewport can hide
a required option. An unsupported interactive fragment might require a
different presentation or explicit refusal, not silent deletion. Optional
decoration and evidence the reader needs to make a decision are not the same.
A fallback must be judged against the information and interaction required by
the slice, not pixel equivalence.

## How to test sufficiency

The next bounded test should use actual Service envelopes and the real Lua
projection, rather than a second implementation of the client written for
tests. Given a long passage and a multi-step update, verify that prose
survives in order, only the current available choice frontier is selectable,
movement alone submits nothing, and confirmation submits the intended edge
exactly once. Check the resulting envelope against the reference walk.
The device-specific rendering, Wi-Fi behavior and audible music remain
separate Simulator/hardware checks.

One can then remove or substitute a capability and repeat the witness.
For example, D-pad movement can replace the crank, and a text rendition
might replace a picture if it preserves the required evidence. A negative
witness matters: it identifies the missing operation or observation that
prevents the smaller implementation from satisfying the specified slice.
Record both the resources removed and those retained or delegated. Do not
infer support for arbitrary fragments, whole worlds or historical replay
from one successful playthrough.

## Follow-through

This experiment puts pressure on the existing portable presentation contract
([#235](https://github.com/derekmerck/storytangl/issues/235)) and the media
representation seam ([#410](https://github.com/derekmerck/storytangl/issues/410)):
one semantic resource can have a native bitmap, vector, text or other
representation, and a score can have synthesized or recorded realizations.
Selection and derivation remain distinct from transport and presentation
lifetime. Prepared resources work today; general negotiation and
on-demand derivatives are follow-up work.

The [client tracker #768](https://github.com/derekmerck/storytangl/issues/768)
owns the Lua/REST CI witness and remaining hardware tests.
[#771](https://github.com/derekmerck/storytangl/issues/771) owns lost-response
recovery across remote clients;
[#770](https://github.com/derekmerck/storytangl/issues/770) owns score
semantics and recorded derivatives. The [proof inventory #438](https://github.com/derekmerck/storytangl/issues/438)
distinguishes the actual device smoke from the future automated checks.

The eventual [portable appliance #468](https://github.com/derekmerck/storytangl/issues/468)
asks a complementary question: what is the smallest *execution* substrate
that can run a bounded story locally? TanglBit currently witnesses the
presentation side with execution delegated. A future local interpreter
would have to demonstrate its own sufficiency for story state, authorized
transitions and fragment emission. The geopolitical mockup is an appealing
possible consumer of either approach, not an implemented Balance of Power
client. The constrained implementation is a means of exploring the
specification, not a new requirement that every feature fit this machine.
