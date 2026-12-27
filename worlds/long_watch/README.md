# The Long Watch

A small ship, five bars of power, two hands, and a raider astern. Every watch is
one choice, "Hold the watch", and that choice carries a whole control panel.

It is the smallest world that needs a panel (`accepts.kind: settings`), and it
exists to show four things:

- **Adjusting is not story.** The reader can move anything as often as they like.
  Nothing is a step until the watch is held, and an empty answer means everything
  stands.
- **The panel says only what one setting can be.** The rules across settings live
  in the world: five bars in all, one hand to a station, and nobody runs the
  engines past two bars without someone at the helm. Each part of the ship speaks
  for its own side (the reactor, a station, the engines), and a `PolicyManager`
  asks them all about where the whole answer would leave things. A refusal is in
  words and names the settings involved.
- **Asking and doing are one submission.** With `commit: false` the same rules
  give the same answer and nothing moves. The text client asks after every
  `adjust`.
- **What stands has to be possible.** When a bar burns out under a standing
  setting, the watch lowers the setting and says so. The panel never does.

There are two ways to start. Take the watch, and the raider reads the settings you
commit before it picks a side. Put a lookout up first, and it picks from the
settings that already stood, says so, and can't change its mind.

## Files

- `ship.yaml` is the ship: systems, bars, hands, stations and the raider.
- `script.yaml` is all of the prose.
- `long_watch/domain.py` is the rules of a watch, on the ordinary game loop.
- `cli_witness.txt` plays the lookout's start and runs for it.

In the text client, `adjust e 3` moves a setting and `do 1` holds the watch.
The web client can't draw a panel yet, so it offers the watch disabled and says so.
