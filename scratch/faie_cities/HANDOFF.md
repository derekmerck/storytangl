# Handoff: building Faie Cities

For an implementation agent starting cold. Written 2026-12-26 against `main` at `2c17a725`. Check
anything here against the code and tests before relying on it; plans go stale.

## What you are building

A short text management sim. The player is the Catcher, who clears infestations of small winged people
and is paid to think of them as vermin. His stock is a **number**. Any of them can be taken out of the
cages, and then she is **someone**: a name, skills, marks, a history. She can also be folded back into
the number, which costs nothing and hides whatever was done to her. Then a visitor comes and counts.

**The one thing to protect:** no score says how good the Catcher has been. The moral record is the
inventory. If you find yourself adding a humanity meter, or a flag that restates something the graph
already knows, stop.

## Read first, in this order

1. `AGENTS.md` and `ARCHITECTURE.md`.
2. `docs/src/world-designs/faie-cities.md`: the design, and what was considered and rejected.
3. `scratch/faie_cities/worlds/faie_spike/`: about 170 lines of world code that already work.
4. `worlds/salon_season/`: the model to copy for layout, README, readings, Service tests and CLI witness.
5. `worlds/modiste_demo/`: only when you reach milestone 5.

## Settled. Do not reopen without asking

- **World-local code.** The spikes needed no engine change. If you think you need one, stop and report
  the smallest failing example.
- **Text and CLI first.** Figures are optional and later. No pygame staging and no sprite sheets.
- **Shape in provisioning, custody in effects.** The next creature exists, unheld, before anyone picks
  her. Taking her out and folding her back are each one two-legged transaction.
- **One shared "attend" scene, called about a creature.** Not a scene per creature.
- **A folded creature is still in the count** and can be drawn again, with her name, her mark, and the
  fact that she was folded.
- **The census is computed once, when the visitor counts.** It is not accumulated by earlier scenes.
- **Authors do not mark up state changes.** Cues derive from the effect.
- **Tone.** The Catcher narrates like a husbandry manual. Everyone is an adult. Breeding and harvest are
  ledger lines, and cruelty is stated flatly, never lingered on.

## Milestones

One reviewable PR each. Stop after each for review. Every milestone leaves something playable.

### 1. One cage, one visitor

The smallest thing that has the idea in it: about five minutes, ugly prose.

- A new `worlds/faie_cities` with `world.yaml`, README, script and domain module.
- The Spire falls and forty are counted. The player can take one out, attend her, hobble her, put her
  back, or fold her into the count.
- A herald walks the cages, computes a census of plain facts (`held`, `hobbled`) and says one of at least
  two different things.

**Done when**, in tests through the Service with JSON persistence:
- taking out and folding back conserve the total, and a failed second leg restores the count;
- three walks (untouched; hobbled and kept; hobbled and folded back) have the same total, and the herald
  cannot tell the first from the third, though the graph can;
- a folded creature can be drawn again with the same name and mark, and forty creatures are never more
  than forty identities;
- a CLI witness plays to the end, and it works in both EAGER and LAZY.

Port the spike's logic, not its compressed style.

### 2. A week that pays

- Two facilities (workshop, corsairs), a market, and a weekly rollover with income and rent.
- Assigning creatures by attending them one at a time. If you add a whole-week order, it is one bundled
  choice that is accepted or refused as a unit.
- Selling someone is different from folding her back: she leaves the count for good.

**Done when** a reader can play two weeks, go broke or not, and every price is visible before the choice.

**Do not** build pages of menus as story steps. That pattern is on hold in
[#808](https://github.com/derekmerck/storytangl/issues/808). If assignment feels clumsy, report it there
as evidence; do not solve it here.

### 3. A selfish reason to look

- Individuals differ in skill, and one pair is worth much more together than apart.
- Attending someone can reveal it. The Catcher notes it as a productivity finding, not as friendship.
- Two scripted players: **greedy** (best return on offer) and **curious** (attends everyone). They read
  two info channels, `roster` and `facilities`, and submit ordinary choices. The prose uses the same
  functions as the channels.

**Done when** a test compares the two at equal cash and headcount, and reports how many individuals each
met and kept.

**This is the milestone most likely to prove the design wrong.** If greedy never needs an individual, the
bonus is too small or too well hidden. Report the numbers and stop. Do not tune them until they pass.

### 4. The playable proof

- The herald weighs the census for her princess, and a second reader (the outcasts) weighs the same facts
  differently. Follow `Reading` in Salon Season; keep it local.
- What she counts, and what she lets pass, shows what her side wants.
- A gift, thanks and one small request: she is gentling him. Say nothing about it.
- A prose pass, to about ten minutes.

**Done when** two walks with the same cash and headcount end in different offers with different silences,
and none of the brief's "This would be falsified if" conditions hold. The playtest conditions need
people: list them for Derek rather than claiming them.

### 5. Figures

Only after milestone 4 is accepted. Text remains complete without them.

- One figure per individual. Two kinds: winder and tinker.
- Hobbling swaps raised wings for lowered ones. Folding her back removes her own figure; drawing her again
  restores the identical one.
- Then, as a second PR, the crowd: one flattened picture of the whole count, with the folded among them,
  remade only when the holding changes. The text offers the same search. Measure the cost first.
- Follow Modiste: committed appearance, then recipe, plan, `VectorSpec`, and an ordinary media dependency
  resolved at UPDATE. Reading or restoring never renders.

**Done when** the lowered wings appear in the delivered SVG and the prose says the same thing, a missing
drawing leaves the story playable, and recipe identity survives JSON reopen.

### Later, and not part of this handoff

Generated plates (#661), the princess's records, standing orders, the other kinds, assigned rat and homunculus tellings, and the
wider war. Each needs its own decision.

## Traps we already hit

**Story**
- Offers are planned before UPDATE. An offer built from current custody appears one visit late: build it
  with the unheld creature and gate it on custody.
- Decide which creature comes next with a pure function of state. Planning, the effect and replay must
  all agree.
- LAZY starts with no player. Create him at `story_ready`.
- Pass a creature's native `UUID` in a call payload, never `str(uid)`. Do not put UUIDs in a list there
  either; they come back as strings
  ([#731](https://github.com/derekmerck/storytangl/issues/731) is the nearest issue).
- Channels should use a key the world owns (`faie_3`), not a graph id.
- Each individual held adds time to every step: about 0.02 s with none, 0.2 s with thirty. Keep them few.

**Figures**
- **Modiste's figures currently render gray.** The old forge gave every `diffuse` layer
  `mix-blend-mode: hard-light`. Neither the masters nor Modiste's extract says so, and nothing in the
  repository adds it back. Fix that in its own small PR, before milestone 5. It touches the extract or the
  world's loader, so check the hashes in `provenance.json`.
- There are two masters with different coordinate frames: 305 x 494 (older, flat shading) and 496 x 665
  (2024, the one Modiste uses). Never mix parts in one figure. Only the older one has lowered wings.
- The older master names many layers for the thing (`shirt`, `wings`, `hood`) rather than the channel
  (`primary`, `wing`). That mapping belongs to the world. `figure_probe.py` has a partial one; the
  Catcher's coat, for example, is still unmapped.
- Some of its top-level layers are hidden, which hides every part inside them. Clear that when extracting.
- The 2024 collections list parts that are not in the 2024 master, including the cat's tail and ears. Let
  the catalog's diagnostics tell you what exists.
- `FantasticLook` has wing fields, but nothing uses it. Prefer a small world-owned `Look`, as Modiste does.
- Commit a small text SVG extract with provenance, never a master. Leave out restraints and lingerie.

## Ask Derek

1. Has he drawn a lowered dragonfly pair for the 2024 master? That is the suggested route, and it brings in
   the toad and the better shading. Without it, use the older master, which already has one. The art is
   his own work.
2. How large should the pair bonus be? Suggestion: start at double and let the greedy bot answer.

## When you stop, report

What a player can now do; which tests show it; what you had to decide; and anything here that turned out
to be wrong. Update the world's README to claim only what runs.
