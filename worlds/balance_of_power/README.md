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

You are the US President, 1989–1996. Each year you raise or cut economic aid to
four contested nations, then end the year:

1. **Objections.** Moscow weighs each change by how much it hurts (the size of
   the change, the country's importance, and how far it sits in the Soviet camp).
   Small changes slip through. Large ones draw a challenge.
2. **Crisis.** A nine-rung ladder from a diplomatic note to nuclear war. You
   stand firm or back down; Moscow answers by its resolve, a bluff that fades as
   the crisis worsens, and a dread that grows. Backing down countermands your
   policy and emboldens Moscow. Winning lets it stand and costs the Soviets nerve.
3. **World processes.** Settled aid moves each country's stability and leaning,
   and Moscow raises its own aid where yours most threatens it.
4. **Verdict.** Prestige is a projection over relations, never a stored score.

## What is data and what is code

| Part | Lines | What it holds |
| --- | --- | --- |
| `content/` (6 YAML files) | 200 | Prose and turn loop, nations, policy levels and effects, crisis rungs, headlines, tunable constants |
| `codec.py` | 96 | Lowers `content/` into near-native story data: actors, Situation Room roles, policy concepts, one pair of policy choices per minor, and a check that generated expressions read only declared names |
| `rules.py` | 59 | The formulas, as pure functions over numbers |
| `domain.py` | 327 | Types, the `bop` facade that authored text, conditions and effects call, and the turn and crisis bookkeeping |

Line counts include docstrings and comments. Adding a nation, a crisis rung or a
headline is a data edit only; so is retuning the game.

## Maintained evidence and limits

- [Service/JSON tests](../../engine/tests/loaders/test_balance_of_power_world.py):
  winning, backing down, a change that slips through, war over Poland, one incident
  record per challenged change, replanning the hub without side effects, and JSON
  restore in the middle of a crisis.
- [CLI witness](../../apps/cli/tests/test_world_cli_witnesses.py): one full year
  through the real CLI.

This is local Service, JSON and CLI evidence only.

**Responsiveness** (2026-11-29, one M-series laptop, Service with JSON file
persistence, warm process): creating the story takes about 45 ms; a choice takes a
median of about 50 ms, rising slowly from about 35 ms in the first year to about
60 ms by the eighth (worst seen 94 ms). Crossroads Sponsor First measures about
20 ms per choice the same way. Re-measure when adding nations, policy types or
long-lived state.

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

**Later parts:** a second policy type and Soviet policies you can question;
insurgency and coups; readerless play. *Balance of Power Plus* will be a sibling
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

Crawford also published the Pascal source of *Balance of Power: The 1990 Edition* ([bop2.zip](https://www.erasmatazz.com/library/source-code/bop2.zip), 1988). Its country outlines and reply phrase grammar are the reference for this world's planned map and graded replies.
