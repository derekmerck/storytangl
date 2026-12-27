# StoryTangl Worlds

The worlds in this directory are a teaching collection, not a ladder of
increasingly complete games. They are organized by the kind of idea an author
is likely to be looking for: first an ordinary StoryTangl world, then isolated
mechanics, then compositions that produce recognizable game grammars, and
finally architectural proofs and adapters.

Reader-facing titles are allowed to be memorable; directory names and manifest
labels are the stable machine identifiers.

The descriptions below state **intent**. They do not imply that every possible
client, persistence path, or integration surface is currently exercised for
every world. The maintained conformance classification is tracked separately in
[#438](https://github.com/derekmerck/storytangl/issues/438). The catalog work
itself is tracked in
[#461](https://github.com/derekmerck/storytangl/issues/461), and the distinction
between focused fixtures, conformance worlds, and showcase stories is described
in [#395](https://github.com/derekmerck/storytangl/issues/395).

Prospective stories and unimplemented expansions live in
[World Designs](../docs/src/world-designs/index.rst). That collection records their
premises, feature experiments, and first playable proofs; it does not add them to
this executable teaching catalog. New worlds should link back to their design
provenance while stating their actual supported behavior and maintained witnesses.

## Start Here

### [The Crossroads Inn](reference/) — `reference`

**Role:** author-facing tutorial.

A deliberately ordinary near-native YAML world: scenes contain blocks, blocks
offer choices, one actor is templated, and media is optional. Nothing in this
world is meant to be clever. Copy it when you want to see the smallest
recognizable StoryTangl story bundle before adding a mechanic.

**[Crossroads Inn: Receiver First](crossroads_receiver/)** and
**[Crossroads Inn: Sponsor First](crossroads_sponsor/)** tell the same small
encounter with explicit calls or one scoped owned-scene offer. Their shared
comparison shows the actual Role, navigation and extension edits, with local
Service, JSON and CLI witnesses.

**[Crossroads Inn: Media Demo](tanglbit_music_probe/)** exercises the same
kind of choice-and-prose interaction with a projected knowledge readout.
TanglBit also downloads a one-bit inn illustration, Aria's portrait, and a
MIDI score. The CLI walkthrough covers the story and readout as text.

## Small Pieces: One Mechanic at a Time

These worlds keep the surrounding fiction thin so the reusable interaction
shape stays visible.

Meeting Rin remembers the person across scenes, preserves literal spoken names,
and proves recognition through JSON service restoration, replay, and a CLI witness.

## Game Recipes: Familiar Flavors from Ordinary StoryTangl Parts

These are compositions rather than new runtimes. The comparisons below describe
**mechanical flavor and organizational lineage**, not content adaptation.

## Advanced: Architecture, Authoring Adapters, and Foreign Hosts

These examples are not “my first game” templates. They probe how far the same
runtime model can be pushed or approached from a different authoring or
presentation environment.

The advanced trio is deliberately asymmetric:

```text
foreign authoring                    foreign presentation host
      Twee/Twine  ->  StoryTangl  ->  Ren'Py
                          |
                          +-> Loomworks: the graph itself as a machine
```

## World Inventory

In each demo manifest, set `metadata.catalog.category` to **Start Here**,
**Small Pieces**, **Game Recipes**, or **Advanced**. The inventory uses
`metadata.title` and `metadata.description` by default. Use `catalog.title`
or `catalog.intent` when the teaching catalog needs different wording.
Add a short `catalog.highlight` describing what the demo shows, a
`catalog.image` pointing to a tracked image within the bundle, or both.
The optional `metadata.proof_class` is displayed when the manifest declares it.

Stage the new manifest and any linked assets so Git can discover them.
Run `poetry run python scripts/world_catalog.py` and commit the updated
inventory with the world. Use `--check` to validate without writing.

<!-- BEGIN GENERATED WORLD CATALOG -->

### Start Here

| World | Intent | Highlight | Proof class |
| --- | --- | --- | --- |
| [Crossroads Inn: Receiver First](crossroads_receiver/README.md) (`crossroads_receiver`) | A shared conversation linked explicitly from receiving places. | Compare explicit calls with the sponsor-first edition through Service, JSON and CLI witnesses. | finite |
| [Crossroads Inn: Sponsor First](crossroads_sponsor/README.md) (`crossroads_sponsor`) | A shared conversation offered by its scoped owner. | Offer the same conversation from its scoped owner and compare the authoring edits. | finite |
| [The Crossroads Inn](reference/README.md) (`reference`) | A small author-facing baseline for an ordinary StoryTangl world: scenes, blocks, choices, one actor, and optional media. | The author-facing tutorial for an ordinary near-native world. | — |
| [Crossroads Inn: Media Demo](tanglbit_music_probe/README.md) (`tanglbit_music_probe`) | Choice and prose with a projected knowledge readout. | TanglBit downloads a one-bit illustration, Aria’s portrait and a MIDI score. | — |

### Small Pieces

| World | Intent | Highlight | Proof class |
| --- | --- | --- | --- |
| [The Contest Pit](bag_rps_pit/) (`bag_rps_pit`) | Bag-RPS: commit a reserve of force and deplete an opponent. | You want a contest over aggregate resources rather than one symbolic move. | — |
| [The Back-Room Table](blackjack_parlour/) (`blackjack_parlour`) | One narratively loaded hand of blackjack. | You want a card-game kernel embedded in traversal. | — |
| [Casting Desk](casting_desk/README.md) (`casting_desk`) | Three fixed applicants completed once through explicit UPDATE, including shared-bank human origins and a compound sprite name, from world-authored banks with no national pack. | You want authored partial names/facts, repeatable generation, inspection and JSON restore using the same actor-owned name. | finite |
| [Fogbound Manifest](composed_beat_demo/README.md) (`composed_beat_demo`) | Journal gather → enrich → compose, including cross-phase contribution and post-merge assembly. | You want to control how several semantic contributions become one narrated beat. | — |
| [Meeting Rin](concept_naming_demo/README.md) (`concept_naming_demo`) | Explicit actor/place naming and narrator-local introductions, with linked speaker and choice labels. | You want anonymous-before/known-after prose without world-specific knowledge checks. | — |
| [Night Shift](ed_queue_demo/README.md) (`ed_queue_demo`) | A deterministic discrete-event queue simulation that reports through normal journal fragments. | You want simulation state to participate in a story without a second runtime. | — |
| [The Salvage Yard](incremental_yard/README.md) (`incremental_yard`) | Repeated re-entry, accumulation, and cycle resolution. | You want a small incremental/planning loop. | — |
| [The Silver Thimble](kim_tray/) (`kim_tray`) | Observation, retention, and recall over a small object set. | You want a memory/recognition interaction. | — |
| [The Long Watch](long_watch/README.md) (`long_watch`) | A control panel as one choice: power bars under one ceiling, two hands at stations, one commit a watch. | You want a reader to set many things freely and send them together. | finite |
| [The Modiste's Catalogue](modiste_demo/README.md) (`modiste_demo`) | A world-scoped catalogue and interactive, source-traceable SVG figures. | You want to explore outfit and palette choices. | fixture |
| [Three Hands at the Tavern](rps_tavern/) (`rps_tavern`) | A minimal Rock-Paper-Scissors `HasGame` encounter inside an ordinary story shell. | You want one compact competitive game block. | — |

### Game Recipes

| World | Intent | Highlight | Proof class |
| --- | --- | --- | --- |
| [Grand Grotto](adventure_sandbox_slice/README.md) (`adventure_sandbox_slice`) | A *Colossal Cave*-style spatial adventure slice: locations, inventory, light, locks, darkness, and projected affordances. | The text UI can disguise the current typed choice frontier as completable command phrases, producing a parser-like interaction without a second parser runtime. | open-ended |
| [Balance of Power](balance_of_power/README.md) (`balance_of_power`) | Superpower brinkmanship in the tradition of Crawford's *Balance of Power*: set aid policy, survive the Soviet challenge on a nine-rung ladder, and watch the world drift in response. | Most of the game is data (nations, policies, rungs, headlines, tunables) lowered by a small world codec; a pure rules module and a thin facade supply the rest. | finite |
| [Hungry Colony](colony_loop/) (`colony_loop`) | Production → force conversion → raid → attrition/reward fed back into the production shell. | Demonstrates composition: two small kernels constrain the same durable state instead of appearing as disconnected minigames. | — |
| [Coronate the Regent](coronate_the_regent/README.md) (`coronate_the_regent`) | Preparation under a fixed schedule in the tradition of *Long Live the Queen*: train now, discover much later which earlier choices mattered. | Ordinary journal and optional scene art carry a mechanically richer loop without requiring a special client. | — |
| [The Checkpoint](credential_gate/README.md) (`credential_gate`) | Inspection and disposition in the tradition of *Papers, Please*: examine evidence against rules, then rule on the case. | Structured credential packets, inspection, mediation, and disposition over the shared credentials mechanic. | finite |
| [Hall Monitor](hall_monitor/README.md) (`hall_monitor`) | The same credentials evaluator under school vocabulary, with a recurring bearer and delayed world-authored consequence. | Shows that the mechanic is semantic rather than checkpoint-specific: the same packet/disposition lifecycle projects into a very different fiction. | — |
| [One Red Paperclip](red_paperclip/README.md) (`red_paperclip`) | A one-slot barter and route-planning puzzle over a graph of traders and holdings. | The same semantic choices work as CLI rows or pygame map hitboxes; the world also has its own graph-analysis tooling. | — |
| [Marmoset Island](repartee_loop/README.md) (`repartee_loop`) | A battle-of-wits loop in the tradition of *Monkey Island*: lose to learn a response, retain it, recognize the matching call later, and reuse it. | CLI floor plus pygame map, staged sprites, animation, and a swappable visual reskin. The alternate art pack is **Marmoset Orbital Station**: the graph, prose, choices, and staging semantics stay the same while the presentation changes. | — |
| [Salon Season](salon_season/README.md) (`salon_season`) | One record, read by two regimes, decides who lives: favor and papers gathered in a 1789 Season are reread by a 1793 revolutionary committee, where the player assembles case packets from what people hold. | The same wallet is weighed under two episode readings, and the boundary writes nothing. The accused bring their own cases to the session, and the proxy you bound sits as examiner. | finite |

### Advanced

| World | Intent | Highlight | Proof class |
| --- | --- | --- | --- |
| [The performance in the square](destination_choice_demo/README.md) (`destination_choice_demo`) | Project choice wording from a destination’s scope. | An offer can name a concept afforded at its destination. | open-ended |
| [Loomworks](logic_demo/README.md) (`logic_demo`) | Can authored graph topology and traversal perform computation without handing arbitrary code to `exec`/`eval`? The world contains parity, half-adder, and full-adder machines plus a sparse narrative skin over the same topology. | Includes parity, half-adder and full-adder machines. | — |
| [Ren'Py Demo](renpy_demo/) (`renpy_demo`) | Can Ren'Py act as a foreign presentation host while StoryTangl remains the narrative backend? The current world is intentionally still a compact adapter proof and is due for a more coherent vignette/art pass. | Ren’Py hosts presentation while StoryTangl runs the story. | adapter |
| [Twine Logic Demo](twine_logic_demo/README.md) (`twine_logic_demo`) | A secondary parity fixture for the same codec path. It is useful for authoring-format parity, but is not the recommended first Twine example. | Exercises authoring-format parity on the same codec path. | — |
| [The Ruined Tower](twine_reference/) (`twine_reference`) | Can a small Twee/Twine story be consumed as foreign source and compiled into the ordinary StoryTangl runtime graph? | A compact first example of the Twee/Twine codec. | — |

<!-- END GENERATED WORLD CATALOG -->

## Choosing an Example

If you are writing your first world, copy **The Crossroads Inn**.

If you need one reusable interaction, start from the smallest world that isolates
it. If you are trying to reproduce the *feel* of a known game structure, look at
the recipe worlds and ask which durable state and mechanics create that flavor.
If you are changing source formats or clients, start in the advanced section.

A strong demo does not need to exercise every StoryTangl feature. Its job is to
make one useful idea unusually easy to see.

## Minimal Bundle Shape

Near-native worlds conventionally look like:

```text
my_world/
├── world.yaml
├── script.yaml
└── media/          # optional
```

A minimal manifest is:

```yaml
label: my_world
metadata:
  title: "My Story"
scripts: script.yaml
```

For alternate codecs, domain modules, multi-story anthologies, or custom media
inventory, use the nearest example above rather than growing the beginner world
into an omnibus template.

World discovery, runtime startup, and client commands are documented in the
repository [README](../README.md). New demo worlds should state their intent
clearly and should not claim integration surfaces their maintained witnesses do
not actually exercise.
