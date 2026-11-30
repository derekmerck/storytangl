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

You are the US President, 1989–1996. Each year you set three kinds of policy
toward four contested nations (economic aid to the government, arms to its
insurgents, and treaty ties), then end the year:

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
   few changes each year. At the briefing you may question any of them.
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
   insurgency, and an insurgency wears down the government.
5. **Verdict.** Prestige is a projection over relations, never a stored score.

The prose is written from the American side of the desk. Playing the Soviet side
would need its own scenario, written from Moscow, not a swap of names.

## What is data and what is code

| Part | Lines | What it holds |
| --- | --- | --- |
| `content/` (8 YAML files) | 424 | Prose and turn loop, nations, policy types with their levels, effects and the computer's need, crisis rungs, move and outcome lines, Moscow's reply grammar, the advisors and their lines, headlines, levels of play and tunable constants |
| `codec.py` | 112 | Lowers `content/` into near-native story data: actors, Situation Room roles, policy concepts, the policy choices on the hub and the questions at the briefing, and a check that generated expressions read only declared names |
| `rules.py` | 126 | The formulas, as pure functions over numbers |
| `domain.py` | 582 | Types, the `bop` facade that authored text, conditions and effects call, and the turn and crisis bookkeeping |

Line counts include docstrings and comments. Adding a nation, a crisis rung or a
headline is a data edit only; so is retuning the game. Part 2 added a policy type,
insurgency and questioning Moscow's moves for 35 lines of content and about 110
lines of code, most of it the crisis generalized to either side. Part 3a added
treaties, sphere of influence, anticipation, Crawford's reply grammar, prestige at
risk, interest ratings, accidental war, integrity, tension and nastiness for 78
lines of content and about 140 lines of code. Part 3b added the advisors, the
levels of play and the computer's strategy for 111 lines of content (32 of them
Crawford's advisor lines) and about 90 lines of code, plus four portraits.

## Maintained evidence and limits

- [Service/JSON tests](../../engine/tests/loaders/test_balance_of_power_world.py):
  winning, backing down, a change that slips through, war over Poland, one incident
  record per challenged change, a queued incident waiting for the entered one, war
  with another queued, questioning a Soviet move, two incidents with opposite roles
  sharing the crisis scene across a JSON restore, arms raising insurgency,
  replanning the hub without side effects, mid-crisis JSON restore and a full term.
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
| Part 3b (computer strategy, advisors) | | about 15–20% over 3a | | |
| Crossroads Sponsor First, for scale | 30 ms | 20 ms | | |

A profile puts the cost in the engine, not the world: reopening the ledger for each
choice is about a third, namespace gathering about a quarter, and planning most
of the rest, all growing with graph size. Indexing the facade's lookups made no
measurable difference, and in Part 3a the world's own code is under 1% of the time.
Part 3b was measured against 3a back to back on a busy machine, where both ran
about eight times slower than the quiet figures above; only the ratio is
comparable. Re-measure when adding nations, policy types or long-lived state.

Three stand-ins wait on engine contracts, each named in `domain.py`:

| Stand-in | Waits on |
| --- | --- |
| The crisis block reads the open incident from world state rather than being told which one it serves | Invocation context for scoped donation |
| Moscow's reply is computed inside your move rather than as its own automatic step | Automatic chains within one turn (asked on #719) |
| War jumps to a terminal block; crises are entered by plain jumps, so no call is left open | Run-ending completion (#732) |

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

**Later parts:** coups when an insurgency wins (government rebinds while the
Nation persists); readerless play; doctrines that own crises once custody exposure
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

Crawford also published the Pascal source of *Balance of Power: The 1990 Edition* ([bop2.zip](https://www.erasmatazz.com/library/source-code/bop2.zip), 1988). The code is MIT licensed, copyright 1988 Chris Crawford, as published with Ben Larson's [Free Pascal port](https://github.com/bentlartson/bop1990); the license text is in [`content/CRAWFORD_LICENSE.txt`](content/CRAWFORD_LICENSE.txt). This world uses data extracted from it, each file naming its origin and license in its header: Moscow's reply grammar, the advisors' interest words and their 32 lines of advice (`content/replies.yaml`, `crisis.yaml`, `advisors.yaml`, from `NewResrc.r`), the advisors' biases (from `GImpt`) and portraits (`media/images/`, unchanged from the port, recorded in `media/manifest.json`), and the starting treaties, spheres of influence and superpower tension (`policies.yaml`, `nations.yaml`, from `Init.p`). Its country outlines are the reference for the planned map.
