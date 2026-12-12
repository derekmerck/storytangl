# Balance of Power

**Intent:** recreate the core of Chris Crawford's *Balance of Power* (1985) as a
StoryTangl world. The point is not a faithful remake. It is to show that most of
its interest (policy as provocation, brinkmanship, a world that answers back) comes
from a small amount of domain code and a lot of plain content as data. Design
provenance: the [geopolitical constellations brief](../../docs/src/world-designs/geopolitical-constellations.md)
and [#654](https://github.com/derekmerck/storytangl/issues/654).

## How to run

From the repository root, start `poetry run tangl-cli`, then:

```text
create_user bop-reader
create_story balance_of_power
```

Or replay the maintained witness: `run_script worlds/balance_of_power/cli_witness.txt`.

## What you play

You are the US President, 1989–1996. Each year you set Crawford's eight kinds of
policy toward four contested nations (economic and military aid to the government,
arms to its insurgents, treaty ties, destabilization, diplomatic pressure, and
troops for the government or for its rebels), then end the year. Destabilization and pressure
are this year's work, as in Crawford: they lapse to nothing when the year closes,
so they must be renewed.

Troops come in Crawford's strengths, from 1,000 to 500,000 men, and count twice
what aid or arms do. They need something to carry them:
- **for a government,** a treaty: military bases carry 5,000 men, a conventional
  defense treaty 100,000, a nuclear one 500,000;
- **for rebels,** a border: across one, up to 500,000; otherwise 5,000;
- **in all,** no more than 600,000 men per superpower.

Military aid comes in Crawford's dollars, from $20 million to $2 billion, and a
government takes only as much as its lean allows: none for one leaning hard the
other way, everything for a friend. When a government cools, the aid is cut back.

The setting page offers only the levels you can carry, and Moscow plays by the
same caps.

1. **Objections.** Moscow weighs what each change is worth to Moscow against what
   it is worth to you, as Crawford's computer does: the size of the change, the
   country's importance and leaning, whose sphere of influence it lies in, and
   each side's treaty obligation to it. It objects only when it cares more.
2. **Moscow's move.** The Soviets play Crawford's computer strategy: for every
   country and policy they want the level its situation calls for (aid for
   friends, more where they are unstable; arms for the rebels of countries leaning
   your way; treaties for important friends), scaled by how friendly the country
   is and capped by a budget per policy. They hold back from any raise you would
   care about more than they do, never give up a treaty, and make their largest
   few changes each year. At the briefing you may question any raise; a cut needs
   no protest.
3. **Crisis.** A nine-rung ladder from a diplomatic note to nuclear war, played
   the same way whether Moscow challenged you or you challenged Moscow. Whoever
   holds the ball stands firm or backs down. Moscow decides by how much more it
   cares than you do, a bluff that fades as the crisis worsens, a dread that
   grows, and a little seeded doubt. **Read it**:
   - Moscow speaks in Crawford's own phrase grammar, and its words grow harsher
     the more firmly it means them ("deplores this activity", "requires us to take
     unambiguous steps").
   - Each rung shows the prestige you would lose by backing down now, and your
     advisors' word for each side's interest.
   - From DEFCON 4 down, every escalation risks an accidental war, likelier as
     superpower tension rises.
   - Four advisors, each with Crawford's portrait, read the crisis through a
     bias: the Secretary of State inflates diplomatic affinity, the Ambassador
     treaty obligations, the National Security Adviser spheres of influence, the
     Secretary of Defense nerve. Each speaks one of Crawford's 32 lines, from
     "They will ream us on this one!" to "Nuke 'em!".
   - Taking the oath as a beginner makes the advisors faithful and Moscow
     milder; as an expert they wander and Moscow is nastier and busier.

   The respondent's contested change stands if the respondent wins; otherwise it
   is withdrawn. The winner gains sphere of influence over the country. Standing
   firm for a treaty partner raises your integrity and backing down costs twice
   as much; every escalation raises tension and the world's nastiness, which
   makes Moscow bolder. Tension and nastiness fade each year and integrity
   recovers.
4. **World processes.** When you leave the briefing, settled policies move each
   country's stability, insurgency and leaning. A stable government wears down an
   insurgency, and an insurgency wears down the government. Then governments can
   fall, after Crawford's `DevelopC` and `DoFinliz`:
   - **Coup d'état** when destabilization outweighs the government's grip.
   - **Revolution** when the rebels are strong and far stronger than the government.
   - **Finlandization** when one superpower's pressure outweighs the country's will
     to resist: its own grip plus its protector's treaty, as far as the protector's
     integrity makes that treaty believable.

   A new government leans toward whoever backed it; plotters and rebels nobody
   backed still turn the country against its old camp. After a coup or revolution
   the losing side's treaty and aid end and its integrity suffers in proportion to
   the treaty it failed to keep; a Finlandized country moves a quarter of the way
   toward the presser. After a revolution the troops change sides, as in
   Crawford: the winners' troops for the rebels now guard the government, under a
   treaty raised to carry them, and the losers' troops now back the old regime.
   Troops a treaty no longer carries come home. If one superpower's troops guard a
   government while the other's back its rebels, American and Soviet troops are
   fighting: tension and nastiness go to the limit. Every government weighs its protector's integrity as it stood
   when the year closed, so one fall cannot decide another that year. Each change of
   government is recorded in the country's history, shown in its hub. Prestige
   follows from the new leanings.
5. **Verdict.** Prestige is a projection over relations, never a stored score.

**Pages and turns.** The Situation Room leads to each contested country's hub,
which shows the country and its five policies; "Set policies" leads to a hub per
policy type, which shows that policy toward every country. Both lead to the same
page for one policy toward one country, where you pick its level, and back to
either hub. Every choice is a step of the story, but only one is a turn of the
world:
- Moving between pages changes nothing.
- Picking a level only proposes this year's policy (`pending` on the policy).
- **End the year** is the turn: Moscow moves, the briefing and any crises follow,
  and only then does the world change.

The codec builds these pages two ways (`navigation` in `rules.yaml`):
- **`sponsored`** (the default): one generic page of each kind. A page is a
  `Profiled` block that binds its subject (`active_nation`, `active_policy` or
  both) when it is entered: from the entering choice's authored payload, or else
  from the namespace of the page it was entered from. A self-loop keeps the subject
  it has, whatever a client sends with the choice. So "Back to economic aid" from the
  Angola page lands on the economic aid hub. Three pages serve every country, policy
  and pair, and their level choices are self-loops that keep the subject.
- **`stamped`**: the expanded form, and the first approach that worked: a page
  per country, per policy type and per pair (4 + 5 + 20), tied together by menu
  fanout over tags.

Neither is better in every circumstance. The expanded graph names every setting as
a node, so graphing, coverage and analysis tools can enumerate and visit each one.
The generic pages are the runtime form, because every turn reopens and recommits
the whole graph (see Responsiveness below). Three nodes or m + n + m·n is a choice
about who reads the graph.

**Stamped**, drawn for 2 countries × 2 policy types. Every hub and every pair is
its own page, and each hub finds its pages by menu fanout over tags. BoP's 4 × 5
makes 4 + 5 + 20 = 29 pages, and the pairs grow as the product.

```mermaid
flowchart LR
  room["Situation Room<br/>menu over tag country"]
  pols["Set policies<br/>menu over tag policy"]
  cA["country_angola<br/>menu over setting + country:angola"]
  cN["country_nicaragua"]
  pE["policy_economic_aid<br/>menu over setting + policy:economic_aid"]
  pT["policy_treaty"]
  sEA["set_economic_aid_angola"]
  sEN["set_economic_aid_nicaragua"]
  sTA["set_treaty_angola"]
  sTN["set_treaty_nicaragua"]
  room --> cA & cN
  room --> pols
  pols --> pE & pT
  cA --> sEA & sTA
  cN --> sEN & sTN
  pE --> sEA & sEN
  pT --> sTA & sTN
  sEA -- "Set to level" --> sEA
  sEN -- "Set to level" --> sEN
  sTA -- "Set to level" --> sTA
  sTN -- "Set to level" --> sTN
```

**Sponsored**: the same space as three pages, whatever n and m are. The subject
travels on the choices. Each page takes the keys it binds from the entering
choice's payload, or else from the namespace of the page it was entered from.
Choices grow with n + m; pages do not grow at all.

```mermaid
flowchart LR
  room["Situation Room"]
  pols["Set policies"]
  country["country<br/>binds active_nation"]
  policy["policy<br/>binds active_policy"]
  setting["setting<br/>binds active_nation, active_policy"]
  room -- "Visit Angola<br/>active_nation: angola" --> country
  room --> pols
  pols -- "Economic aid<br/>active_policy: economic_aid" --> policy
  country -- "Economic aid: Angola<br/>active_policy: economic_aid<br/>(active_nation inherited)" --> setting
  policy -- "Economic aid: Angola<br/>active_nation: angola<br/>(active_policy inherited)" --> setting
  setting -- "Set to modest<br/>(both kept)" --> setting
  setting -- "Back to economic aid<br/>(active_policy inherited)" --> policy
  setting -- "Back to Angola<br/>(active_nation inherited)" --> country
```

| | Stamped | Sponsored |
| --- | --- | --- |
| Pages | n + m + n·m (29) | 3 |
| Where the subject lives | in each page's identity | bound on entry, in the page's locals |
| Reads well for | graphing, coverage, analysis | runtime |

**The map.** "Study the map" shows Crawford's world map, drawn from his own chain
codes, with the contested nations under one of four views (relations, sphere of
influence, insurgency, stability). Choosing a country on it enters that country's hub.

The chain codes are preserved exactly as Crawford typed them in 1984: each
country is an origin and a string of steps such as `NE2N3E`. He traced a world
map onto graph paper, redrew and rescaled it by hand, read every border into a
tape recorder, and typed the steps back in. Chapter 8 of his book,
["How Balance of Power Was Created"](https://www.erasmatazz.com/library/my-books/balance-of-power-the-book/chapter-8-how-balance-of.html),
tells the story and defends doing it the hard way: "He who would climb the
remote peaks must forsake the comfort of the freeway." `content/map.yaml` keeps
his steps as data, and `worldmap.py` only decodes them, so the plate can always
be redrawn from the original.

The world *curates* the map and does not *present* it:
- The plate (`media/images/world_map.svg`) is a static SVG with one group per
  country, whose `id` is the country's map label and whose class is its role
  (`principal`, `contested` or `backdrop`). It also defines five fill patterns
  after QuickDraw's (`qd-white` to `qd-black`).
- Each view is emitted as key/value rows. Every row carries `region` (the SVG
  `id`) and a semantic `label` such as `leans-moscow` or `near-revolution`; the
  CLI shows them as text.
- Each country's choice is tagged `ui:plate:world:<region>`, the convention
  sandbox map plates use, so a click on a country can choose it.

A client's SVG controller styles each `id` by its label: allied, contested,
near revolution, whatever its stylesheet says. The world never names a colour.
Restyling is a client change; the Crawford look belongs to a client slice.

The prose is written from the American side of the desk. Playing the Soviet side
would need its own scenario, written from Moscow, not a swap of names.

## What is data and what is code

| Part | Lines | What it holds |
| --- | --- | --- |
| `content/` (10 YAML files) | 968 | Prose and turn loop, nations, policy types with their levels, effects and the computer's need, crisis rungs, move and outcome lines, Moscow's reply grammar, the advisors and their lines, the map's chain codes (351 lines) and views, headlines, levels of play and tunable constants |
| `codec.py` | 222 | Lowers `content/` into near-native story data: actors, Situation Room roles, policy concepts, the country, policy and setting pages (generic or stamped), and a check that generated expressions read only declared names |
| `rules.py` | 170 | The formulas, as pure functions over numbers |
| `domain.py` | 961 | Types, the `bop` facade that authored text, conditions and effects call, the turn and crisis bookkeeping, and the crisis offers each nation makes at the briefing |
| `worldmap.py` | 114 | Draws the map plate from the chain codes (`python -m balance_of_power.worldmap` rewrites it) |

Line counts include docstrings and comments. Adding a nation, a crisis rung or a
headline is a data edit only; so is retuning the game. Part 2 added a policy type,
insurgency and questioning Moscow's moves for 35 lines of content and about 110
lines of code, most of it the crisis generalized to either side. Part 3a added
treaties, sphere of influence, anticipation, Crawford's reply grammar, prestige at
risk, interest ratings, accidental war, integrity, tension and nastiness for 78
lines of content and about 140 lines of code. Part 3b added the advisors, the
levels of play and the computer's strategy for 111 lines of content (32 of them
Crawford's advisor lines) and about 90 lines of code, plus four portraits. Part 3c added the
map, its four views and the close-ups for 398 lines of content (351 of them
Crawford's chain codes) and about 210 lines of code, including the plate generator.
Part 4 added governments that fall (coups, revolutions and Finlandization) and the
two levers that topple them, destabilization and pressure, for 41 lines of content
and about 100 lines of code: three pure rule functions, two computer needs and the
bookkeeping of a change of government. The new policy types needed no codec code.
The navigation slice split the hub into country and policy hubs and a setting page,
for 35 lines of content and about 95 lines of code: both ways of lowering the
pages, and the ten-line `Profiled` page that binds its subject. Part 4b added
military intervention for 41 lines of content and about 80 lines of code: the
caps and the troop ceiling, two computer needs, the clash, the withdrawals and the
revolution's change of sides. The pages needed nothing: both new policy types
appeared in every hub and on the setting page, with their caps hiding what cannot
be carried. Part 4c added military aid, the eighth type, for 29 lines of content
and about 30 lines of code: the cap by lean, a computer need, and military aid and
arms trading places in a revolution, as in Crawford. It also gave each policy type
the preposition its prose needs ("treaty ties with Poland", "destabilization of
Angola", "troops for the government in the Philippines").

## Maintained evidence and limits

- [Service/JSON tests](../../engine/tests/loaders/test_balance_of_power_world.py):
  winning, backing down, a change that slips through, war over Poland, one incident
  record per challenged change, a queued incident waiting for the entered one, war
  with another queued, questioning a Soviet move, two incidents with opposite roles
  sharing the crisis scene across a JSON restore, arms raising insurgency,
  replanning the hub without side effects, mid-crisis JSON restore, a full term,
  the three ways a government falls, both indexes reaching one setting page in
  either navigation mode, and intervention: the caps and the ceiling, troops
  holding off rebels, a superpower clash, troops coming home, troops changing sides
  after a revolution, and Moscow defending a friend; military aid capped by lean,
  cut when a government cools, and trading places with arms in a revolution; and
  each policy read with its own preposition.
- [CLI witness](../../apps/cli/tests/test_world_cli_witnesses.py): one full year
  through the real CLI, answering an objection and questioning a Soviet move.

This is local Service, JSON and CLI evidence only.

**Responsiveness** (2026-11-29, one M-series laptop, Service with JSON file
persistence, warm process):

| Version | Create | Choice, median over a full term | First → eighth year | Worst |
| --- | --- | --- | --- | --- |
| Part 1 (one policy type, 8 policies) | 45 ms | 55 ms | 35 → 60 ms | 94 ms |
| Part 2 (two policy types, 16 policies) | 55 ms | 77 ms | 42 → 77 ms | 116 ms |
| Part 3a (three policy types, 24 policies) | 78 ms | 112 ms | 55 → 106 ms | 164 ms |
| Part 3b (computer strategy, advisors) | 89 ms | 120 ms | | 171 ms |
| Part 3c (map, views, close-ups) | 119 ms | 137 ms | | 199 ms |
| Part 4 (five policy types, 40 policies, governments) | 170 ms | 207 ms | | 259 ms |
| Navigation, `sponsored` (3 generic pages) | 142 ms | 148 ms | | 220 ms |
| Navigation, `stamped` (29 pages) | 246 ms | 369 ms | | 563 ms |
| Part 4b (seven policy types, 56 policies, `sponsored`) | 154 ms | 167 ms | | 240 ms |
| Part 4c (eight policy types, 64 policies, `sponsored`) | 174 ms | 188 ms | | 262 ms |
| Crossroads Sponsor First, for scale | 30 ms | 20 ms | | |

A profile puts the cost in the engine, not the world: reopening the ledger for each
choice is about a third, namespace gathering about a quarter, and planning most
of the rest, all growing with graph size. Indexing the facade's lookups made no
measurable difference, and in Part 3a the world's own code is under 1% of the time.
Part 3b measured 15–20% slower than 3a back to back under heavy load, and
7% slower (112 → 120 ms) on a quiet machine. Part 4 measured 50% slower than 3c
back to back (137 → 207 ms). A profile again puts the world's own code near 1%: the
growth is the engine's, with 40 policy nodes and 40 policy choices on the hub
instead of 24 of each. The navigation slice was measured back to back with Part 4
(2026-11-30) over the same three years of aid to Angola, now 32 choices instead of
20 because each setting takes five clicks. The three generic pages are faster than
Part 4's flat hub of 40 choices; the 29 stamped pages are slower than either, at
every kind of choice, ending the year included. Part 4b measured 18% slower than
the navigation slice back to back (141 → 167 ms), from 16 more policy concepts on
the graph; its pages are unchanged. Part 4c measured 9% slower than 4b back to back
(173 → 188 ms), from 8 more. Re-measure when adding nations, policy types or
long-lived state.

**Crises are calls.** Each contested nation offers one crisis call at the briefing
per cause it is party to this year: an objection to receive, or a Soviet raise to
question. A cause is a policy change, the policy and the year it was raised, and
it travels as the call's payload. The one crisis scene reads it as `call.args`, so
the same rungs serve every crisis (storytangl #255). When the crisis is decided no
move is left, and the call returns to the briefing, which offers the next.

Three stand-ins wait on engine contracts, each named in `domain.py`:

| Stand-in | Waits on |
| --- | --- |
| Moscow's reply is computed inside your move rather than as its own automatic step | Automatic chains within one turn (asked on #719) |
| War is reached from the briefing after the crisis call returns, not from inside the call | Run-ending completion (#732) |
| A generic page writes its subject to its own locals when entered | The visit's arrival edge and payload on the phase context (#754) |

Policies are graph concepts with a standing level and a provisional change. They
are not yet tokens over singleton policy types held in a sponsor's wallet: nothing
in this first part needs custody, so that waits for doctrine-owned crises.

## How long it took

The first pass (content, codec, rules, glue, tests, CLI witness and this README) took
about 27 minutes to implement and test with Claude Opus 5.5. That figure is a little
misleading: it rests on weeks of prior design work on scoped offers, the assembly
contract and this world's brief, and on Crawford having written his model down in
full. Even so, his first pass very likely took hundreds of hours rather than tens of
minutes, and most of the difference is that the engine already had the seams this
world needed.

**Later parts:** readerless play; Crawford's starting troops (Moscow's in Poland
and Angola); wars between minor countries and projected
military power in Finlandization (Crawford's level 4); doctrines that own crises once custody exposure
lands. *Balance of Power Plus* will be a sibling
world with its own rules module and its own contemporary events content, while
this world keeps its 1980s setting.

## References

Crawford published his design notes, formulas and algorithms in the companion book
and encouraged others to use them; it is the primary source for this world. The
[design brief](../../docs/src/world-designs/geopolitical-constellations.md) records
how each of his mechanisms maps onto StoryTangl, and the Erasmatron and *Interactive
Storytelling* entries describe where his later work, and this world's direction,
went next.

- Chris Crawford. Balance of Power. November 1985. URL: [https://en.wikipedia.org/wiki/Balance\_of\_Power\_(video\_game)](https://en.wikipedia.org/wiki/Balance_of_Power_(video_game)).
- Chris Crawford. *Balance of Power: International Politics as the Ultimate Global Game*. Microsoft Press, Redmond, Wash., 1986. ISBN 0-914845-97-7. URL: [https://erasmatazz.com/library/my-books/balance-of-power-the-book/index.html](https://erasmatazz.com/library/my-books/balance-of-power-the-book/index.html).
- Chris Crawford. Assumptions Underlying the Erasmatron Interactive Storytelling Engine. In Michael Mateas and Phoebe Sengers, editors, *Narrative Intelligence: Papers from the 1999 AAAI Fall Symposium*, number FS-99-01 in AAAI Technical Report, 112–114. North Falmouth, MA, November 1999. AAAI Press. URL: [https://aaai.org/papers/0019-FS99-01-019-assumptions-underlying-the-erasmatron-interactive-storytelling-engine/](https://aaai.org/papers/0019-FS99-01-019-assumptions-underlying-the-erasmatron-interactive-storytelling-engine/).
- Chris Crawford. *Chris Crawford on Interactive Storytelling*. New Riders, Berkeley, CA, 2005. ISBN 978-0-321-27890-6.

Crawford also published the Pascal source of *Balance of Power: The 1990 Edition* ([bop2.zip](https://www.erasmatazz.com/library/source-code/bop2.zip), 1988). The code is MIT licensed, copyright 1988 Chris Crawford, as published with Ben Larson's [Free Pascal port](https://github.com/bentlartson/bop1990); the license text is in [`content/CRAWFORD_LICENSE.txt`](content/CRAWFORD_LICENSE.txt). This world uses data extracted from it, each file naming its origin and license in its header: Moscow's reply grammar, the advisors' interest words and their 32 lines of advice (`content/replies.yaml`, `crisis.yaml`, `advisors.yaml`, from `NewResrc.r`), the advisors' biases (from `GImpt`) and portraits (`media/images/`, unchanged from the port, recorded in `media/manifest.json`), and the starting treaties, spheres of influence and superpower tension (`policies.yaml`, `nations.yaml`, from `Init.p`). The world map is his too: the outlines of all 80 countries are his chain codes from `Init.p` (`content/map.yaml`), drawn into the plate by `worldmap.py`. On 2026-12-09 Crawford confirmed by email that this
project may use the *Balance of Power* code in any manner, and any other material
on his website as well.
