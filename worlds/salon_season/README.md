# Salon Season (first slice)

`salon_season` is the first playable proof of the
[Salon Season design](../../docs/src/world-designs/salon-season.md) (#669). It
has one Season week in 1789, a four-year boundary that rereads the record, and
one Section committee session. In that session the player assembles two case
packets out of things that happened in the Season.

It is rough on purpose. The prose is scaffolding, and the numbers are guesses
(see [OUTLINE.md](OUTLINE.md)). Its question is the design's §6 question:
does the player remember what happened, and feel differently about using it now?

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
  to the next. A caught forgery is struck and raises suspicion.
- **Proxy limits and discretion.** Lucien won't forge. The prince won't
  present the invoice. As examiner, Lucien accepts a documented excuse for a
  concealed charge; the prince carries no such weight.

Everything is world-local, with no engine changes.
[TRANSLATION_NOTE.md](TRANSLATION_NOTE.md) lists where the brief's Appendix A
disagrees with main, and what the world does about each case.

## Witness

`engine/tests/loaders/test_salon_season_world.py` plays the world through the
Service with JSON file persistence. It checks every Appendix C item except
Challenge, which is not built. Whether a concealed charge can be excused is
left to the examiner's discretion, and the proxy is the examiner.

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
