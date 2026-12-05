# Salon Season (first slice)

`salon_season` is the first playable proof of the
[Salon Season design](../../docs/src/world-designs/salon-season.md) (#669). It
has one Season week in 1789, a four-year boundary that rereads the record, and
one Section committee session. In that session the player assembles two case
packets out of things that happened in the Season.

The prose is still scaffolding, and the numbers are first guesses (see
[OUTLINE.md](OUTLINE.md) for the beats and cast). The world shows that the flip
happens: one record, read by two regimes, decides who lives. Making the flip
hurt is the next content pass.

## How to run

From the repository root, start `poetry run tangl-cli`, then enter:

```text
create_user salon-reader
run_script worlds/salon_season/cli_witness.txt
```

The script binds Lucien, presents the invoice and the letter, and frees both
accused. Or use `create_story salon_season` and choose freely. Try the prince
with "Power" at the Palais-Royal: the stronger 1789 record leaves you no
standing in 1793.

## What it exercises

- **Favor as history, readings as weights.** Faction favor is counted in the
  player's `AssetWallet`. Each episode's `Reading` weighs the same mass. The
  boundary writes nothing.
- **Evidence with holders.** Season facts are credential tokens held in discrete
  wallets. The landlord and the player hold the same invoice.
- **Character-owned cases.** Each accused owns her case as an episode, offered
  once at the committee session that names her in a Role. Inside it, the session
  is `call.venue`: its reading and examiner judge the packet.
- **Assembly over the credentials kernel.** Each case is a
  `CredentialPacketManager`, and `derive_disposition` rules on what the player
  presents. The truth is a separately derived `ScenarioOffer`.
- **Costs that outlive a case.** Committed influence carries over from one case
  to the next. A caught forgery is struck and raises your suspicion. The crime is yours, so the accused is judged on what remains.
- **Proxy limits and discretion, as data on the suitor.** Lucien won't forge.
  The prince won't present a paper that names your patron. As examiner, Lucien
  accepts a documented excuse for a concealed charge; the prince doesn't.

Taint is shown at the boundary but is only a readout so far.

Everything is world-local, with no engine changes.
[TRANSLATION_NOTE.md](TRANSLATION_NOTE.md) states how the brief maps onto the
engine.

## Witnesses

- `engine/tests/loaders/test_salon_season_world.py` plays the world through
  the Service, with JSON file persistence. It covers:
  - the flip, and that the boundary writes nothing;
  - the truth derived from Season state;
  - presenting and sandbagging under each proxy;
  - forgery, caught and uncaught, including replay from before the forgery
    exists;
  - committed influence across cases;
  - the docket heard in either order;
  - a closed record once a case is ruled;
  - the retrospective reversal, where the winning 1789 answer costs Hélène her
    freedom in 1793.
- `apps/cli/tests/test_world_cli_witnesses.py` runs `cli_witness.txt` through
  the real CLI to the coda.

## Not here yet

Not built yet:
- Challenge;
- invitation letters (A.3);
- calendar scheduling;
- NPC testimony;
- Thermidor;
- endings and NG+;
- refusal reasons shown to the player;
- media.
