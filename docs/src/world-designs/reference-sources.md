# Reference Sources: classic games with usable code

**Stage:** reference inventory, not a world proposal. Nothing here is scheduled.
**Purpose:** record which historically important games and narrative systems have
readable source, what each would teach StoryTangl, and what its license lets us
copy into this repository.
**Checked:** 2026-12-27, against the license file or notice in each linked
repository unless a row says otherwise. Recheck before importing anything.

Two ports set the pattern. Colossal Cave {cite}`crowther_colossal_1977` became
[Grand Grotto](https://github.com/derekmerck/storytangl/tree/main/worlds/adventure_sandbox_slice),
and Crawford's *Balance of Power* {cite}`crawford_balance_1985,crawford_balance_1986`
became [`worlds/balance_of_power`](https://github.com/derekmerck/storytangl/tree/main/worlds/balance_of_power)
by way of its [design brief](geopolitical-constellations.md). Both worked for the
same reasons: the program matters, its rules can be read, and somebody wrote down
why they are that way. This page lists other works with those properties.

## What the license decides

There are two kinds of reuse, and they need different permission.

- **Reimplementing a mechanism** means learning a rule and expressing it in
  StoryTangl's vocabulary. Copyright generally protects expression rather than
  methods, but the line is not always obvious, and translating source closely can
  still produce a derivative work. For unlicensed code, work from published
  descriptions and observed play, and record which were used.
- **Importing content** means room text, scripts, tables, or art committed here.
  That needs a license compatible with this repository's MIT license, plus the
  notice that license requires.

This is a working rule, not legal advice. Trademarks are separate in every case: a
license to Zork's code is not a license to call a world *Zork*.

| Tier | Meaning | Works |
|---|---|---|
| **Import** | Permissive or public domain; content may be committed with its notice | Zork I–III, MDL Zork, Open Adventure, *Balance of Power* 1990, ELIZA, Curveship-py, Talk of the Town, Rogue, most of *BASIC Computer Games* |
| **Study, keep separate** | Copyleft or share-alike; do not copy into this repository | Micropolis, UMoria, Angband, NetHack, DikuMUD, *A Dark Room*, *Counterfeit Monkey* |
| **Read only** | Source is visible but not openly licensed | *Deadline*, *The Witness*, *Suspect*, *Empire*, *Prom Week* |

## Best candidates

### Curveship-py: narration as parameters

**Source:** [version 0.6.01 for Python 3](https://nickm.com/curveship/py/download.html), ISC.
Montfort's dissertation {cite}`montfort_generating_2007`; system papers
{cite}`montfort_curveship_2009` and {cite}`montfort_curveships_2011`;
software {cite}`montfort_curveship_2011`.

**Why it matters.** It simulates events once and narrates them many ways. A
"spin" is a small dictionary that sets order, speed, frequency, focalizer,
narratee, and time of narrating. The reply planner implements chronicle,
retrograde, achrony, analepsis, and syllepsis as reorderings of one action list.
These are Genette's categories {cite}`genette_narrative_1980` as running code.

**StoryTangl connection.** [Philosophy](../design/story/philosophy.md) lists order,
duration, frequency, and focalization as a *planned* discourse layer. Curveship is
the closest prior implementation to measure that plan against. It bears directly
on row A05 of the [capability matrix](../notes/research/interactive_narrative_capability_matrix.md).

**Limits.** Its analepsis is a demonstration heuristic that recalls an earlier
action on the same object, not a theory of when a flashback is earned. It also generates
sentences from structured actions, while StoryTangl mostly carries authored prose.
Expect the parameters to transfer and the realizer not to.

**First proof.** One six-event journal, rendered chronologically and in reverse
from the same record. If the second reading needs the scene authored twice, the
separation has failed, which is A05's own falsifier.

### Zork I–III: the clock, the parser, and a test world

**Source:** [zork1](https://github.com/historicalsource/zork1),
[zork2](https://github.com/historicalsource/zork2),
[zork3](https://github.com/historicalsource/zork3), in ZIL, MIT since November 2025
{cite}`haffner_preserving_2025`. The grant covers code, not packaging,
marketing material, or trademarks. The 1977 mainframe version in MDL is
[published by MIT](https://github.com/MITDDC/zork) under MIT No Attribution, "to the
extent that MIT holds rights" {cite}`anderson_zork_1977`.
**Documentation:** the authors' own article {cite}`lebling_zork_1979`, the ZIL
course {cite}`blank_zil_1982`, and Meretzky's manual {cite}`meretzky_learning_1989`.

**Why it matters.** `gclock.zil` is a complete event scheduler in about sixty lines.
A routine is queued with a tick count, runs when the count expires, and repeats
every turn if the count is −1. Lamp decay, the thief, and the flooding room all use
it. Rooms and objects also share one handler convention, called at fixed points
such as turn start, entry, look, and turn end.

**StoryTangl connection.** The [sandbox design](https://github.com/derekmerck/storytangl/blob/main/engine/src/tangl/mechanics/sandbox/SANDBOX_DESIGN.md)
already names Zork as an import target and lists a timed process and counter
vocabulary as future work. Zork supplies the test cases for that vocabulary. Its
unwinnable states are also real input for the
[Cruelty Experiment](cruelty-experiment.md).

**Limits.** The parser is out of scope. Extract rooms, objects, exits, and timers,
as the sandbox design already prescribes for Colossal Cave.

### *Deadline*, *The Witness*, *Suspect*: people with somewhere to be

**Source:** [deadline](https://github.com/historicalsource/deadline),
[witness](https://github.com/historicalsource/witness),
[suspect](https://github.com/historicalsource/suspect). **Not openly licensed.** Each
README says so explicitly, and the 2025 Zork grant does not extend to them.
**Citations:** {cite}`blank_deadline_1982`, {cite}`galley_witness_1983`,
{cite}`lebling_suspect_1984`.

**Why it matters.** This is the most relevant mechanism on the page and the one we
cannot copy. In *Deadline* each character has a timetable of delay, random
variation, and destination. Characters walk there room by room, so the player can
meet them on the way. A priority goal can interrupt the timetable and queue a
return. Arrival and transit each trigger character-specific behavior.

**StoryTangl connection.** `SandboxMob.scheduled_location` answers "where is this
actor now?" from the first matching schedule entry. That covers the timetable. It
does not cover transit, interruption with resumption, or replay-safe variation.
Those three gaps are the useful finding for row A09,
{ref}`The Unobserved Day <wd-unobserved-day>`, and scheduling worlds generally.

**First proof.** Three original characters and five rooms. One of them is
intercepted in a corridor, is delayed, and then resumes. Write it from this
description; do not transcribe the game's tables, routes, or text.

### Talk of the Town: routines, beliefs, and gossip

**Source:** [talktown](https://github.com/james-owen-ryan/talktown), Python 2, MIT
{cite}`ryan_talktown_2016`. Literature:
{cite}`ryan_characters_2016,ryan_curating_2018`.

**Why it matters.** It simulates a town in which people work, go on errands, visit
one another, and hold fallible beliefs about each other. It is permissively
licensed, unlike *Prom Week* {cite}`mccoy_prom_2012`, whose repository declares no
license.

**StoryTangl connection.** Row A09 asks for knowledge that spreads when characters
meet. This is a worked model of it, and a source of event histories for sifting
experiments {cite}`kreminski_felt_2019`.

**Limits.** Its routines draw from the global random generator, so any port must
move those draws into recorded, replayable history. The README is one line; the
dissertation is the real documentation.

### ELIZA: dialogue as a swappable script

**Source:** the original MAD-SLIP listing, recovered from Weizenbaum's papers
{cite}`weizenbaum_computer_1965`. The estate
[released it under CC0](https://sites.google.com/view/elizagen-org/original-eliza);
MIT's archive copy carries an MIT license. Anthony Hay's
[C++ reconstruction](https://github.com/anthay/ELIZA) is CC0 and includes several
period scripts.
**Documentation:** {cite}`weizenbaum_eliza_1966`, {cite}`lane_eliza_2025`,
and {cite}`shrager_eliza_2024`.

**Why it matters.** DOCTOR is data. The interpreter ranks keywords, decomposes the
input, and reassembles a reply from rules in a script file. Other scripts run on
the same interpreter unchanged.

**StoryTangl connection.** Row A06 claims that a lexicon can grow without editing a
tree. An ELIZA script is a small, famous, public-domain test: load it through a
codec, then add a rule by changing data only.

**Limits.** It has almost no state and no goals. It tests response selection, not
conversation design.

### *BASIC Computer Games*: small complete systems

**Source:** Ahl's 1978 collection {cite}`ahl_basic_1978`, with modern ports in
[basic-computer-games](https://github.com/coding-horror/basic-computer-games) under
the Unlicense. Ahl placed everything he wrote or edited in the public domain in June
2022 {cite}`barela_david_2022`.

**Why it matters.** *Hamurabi* is a ten-year resource economy with a closing verdict
on the player's rule. *Super Star Trek* is a sector map with a deadline. Each is
small enough to read in one sitting, and each has ports to compare against.

**StoryTangl connection.** *Hamurabi* is a compact second example beside
[Coronate the Regent](https://github.com/derekmerck/storytangl/tree/main/worlds/coronate_the_regent):
finite turns, wallet costs, and a judgment computed from what happened.

**Limits.** Many games were submitted by readers or predate Ahl. The *Hamurabi* notes
say it began as a FOCAL program at DEC with an unknown author. Ahl can dedicate only
his own rights, so prefer reimplementing the arithmetic and writing new text.

## Already in use

| Work | License | Status here |
|---|---|---|
| Colossal Cave, as Open Adventure {cite}`crowther_open_2017` | BSD 2-clause, released with the authors' approval (from secondary sources; the GitLab repository was not reachable when checked) | Inspiration for Grand Grotto. Its rooms, objects, and travel table are kept in YAML, which makes a fuller import a codec task |
| *Balance of Power: The 1990 Edition* {cite}`crawford_balance_1988` | MIT, copyright 1988 Chris Crawford | Data, advisor lines, portraits, and map outlines are in the world bundle with their notice |

## Study, but keep separate

These are good references for simulation and procedural generation. Their terms
would reach beyond the copied file or conflict with MIT distribution.

| Work | License | Worth reading for |
|---|---|---|
| [Micropolis](https://github.com/SimHacker/micropolis) {cite}`wright_micropolis_2008` | GPLv3; separate terms for the name | Coupled map layers, in which local rules produce city-wide change |
| [UMoria](https://github.com/dungeons-of-moria/umoria) {cite}`koeneke_moria_1983` | GPLv3 | A compact town-and-dungeon loop |
| [Angband](https://github.com/angband/angband) {cite}`cutler_angband_1990` | GPLv2, or the older non-commercial Angband license | Monsters and items defined as data |
| [NetHack](https://github.com/NetHack/NetHack) {cite}`nethack_devteam_nethack_1987` | NetHack General Public License, a copyleft license | Object interactions that hold up in unplanned combinations |
| [DikuMUD](https://github.com/Seifert69/DikuMUD) {cite}`hammer_dikumud_1991` | LGPL 2.1 or the original license since 2020. One of five authors could not be reached, and derivatives such as CircleMUD are not covered | Zone resets and shared-world mobiles |
| [*A Dark Room*](https://github.com/doublespeakgames/adarkroom) {cite}`townsend_dark_2013` | MPL 2.0, copyleft per file | An interface that discloses the game gradually |
| [*Counterfeit Monkey*](https://github.com/i7/counterfeit-monkey) {cite}`short_counterfeit_2012` | CC BY-SA 4.0 | A large modern Inform 7 world with one transformative verb |

[Rogue](https://github.com/Davidslv/rogue) {cite}`toy_rogue_1980` belongs with
these by genre, but its license is BSD-style and permits import.

Inform is a tool rather than a world, but its source is open as well:
[Inform 7](https://github.com/ganelson/inform) {cite}`nelson_inform_nodate` under the
Artistic License 2.0, and [Inform 6](https://github.com/DavidKinder/Inform6)
{cite}`nelson_inform_2001` under that or its original license.

## Considered and set aside

- **The rest of the Infocom catalog.** Source for other titles is online, but only
  Zork I–III are known to carry the 2025 grant. Do not generalize from them.
- **Walter Bright's *Empire*** {cite}`bright_empire_1977`. Often assumed to be
  public domain. [The D source](https://github.com/DigitalMars/Empire-D) says
  personal use only, with commercial use by arrangement.
- ***Façade*** {cite}`mateas_facade_2005`. The game is a free download, but no openly
  licensed source was found. UCSC's
  [ABL tutorial](https://eis-blog.soe.ucsc.edu/?p=3299) says the language's binaries
  are for non-commercial use and its source has no assigned license. Work from the
  papers {cite}`mateas_structuring_2005`.
- ***Prom Week* content.** See the licensing note in
  [Geopolitical Constellations](geopolitical-constellations.md).

## Suggested order

1. **Transit and interruption for scheduled actors**, prompted by *Deadline*. It is
   the clearest gap in shipped code and serves more than one world.
2. **Two orderings of one journal**, prompted by Curveship. It has the strongest
   claim on the research agenda and needs no new content.
3. **An ELIZA script codec.** Small, and a sharp test of dialogue as data.

A fuller Zork import can wait. It would mostly repeat what Colossal Cave already
tests until the timed-process vocabulary exists.

## Adding a work

Record the source location, the license as its own file states it, the date
checked, the mechanism worth learning, the StoryTangl seam or matrix row it
pressures, and its limits. If a work is chosen for a port, give it a brief of its
own using the common record in the [collection index](index.rst), and leave a link
here.
