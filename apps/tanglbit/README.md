# TanglBit

TanglBit is a Lua client for StoryTangl on Playdate. A 400 × 240, one-bit
display and a handful of controls make it a good test of what a reader needs
to understand a scene and make a choice.

The first playable demo runs **Crossroads Inn (Sponsor First)** through the
existing StoryTangl HTTP service. The service runs the story and returns its
journal. TanglBit lays out the prose and choices for the handheld and sends
back the selected action. The same world can be played through another
StoryTangl client, with the same choices and consequences.

The original mockups sketch two uses for this interface. The
[illustrated gamebook](notes/playdate-crossroad-mock.svg) pairs prose with a
short choice list. The [geopolitical simulation](notes/playdate-bop-mock.svg)
pairs a map and state indicators with reports and decisions. A self-contained
game is a possible follow-up once the
[portable story appliance](https://github.com/derekmerck/storytangl/issues/468)
can provide a local backend. [TanglBit tracking issue #768](https://github.com/derekmerck/storytangl/issues/768)

## Run in the Simulator

Install the [Playdate SDK from Panic](https://play.date/dev/). TanglBit was
built and tested with **SDK 3.1.2**. It includes the Simulator and the `pdc`
compiler. Run `pdc --version` to check your installation.
[Playdate Lua reference for 3.1.2](https://sdk.play.date/3.1.2/)

Start StoryTangl from the same checkout as the client so it serves the
bundled Crossroads Inn world and matching REST routes. With an installed Poetry
environment in that checkout, use `poetry run python` in place of `python`.

```sh
PYTHONPATH=engine/src:apps/server/src python -m uvicorn tangl.rest.app:app --host 127.0.0.1 --port 8000
```

For the separate checkout at `tmp/tanglbit-checkout`, you can use
`../../.venv/bin/python` to share the original repository's environment.
Warnings about missing docs or web assets are expected in a fresh checkout.
Text-only worlds can omit the media directory. Wait for Uvicorn to report
that it is running on `http://127.0.0.1:8000`. Leave that terminal
open. From a second terminal, check readiness with:

```sh
curl -fsS --max-time 3 http://127.0.0.1:8000/api/v2/system/info
```

Once that returns JSON, run these commands from the same TanglBit checkout.
Adjust the Simulator path if installed elsewhere.

```sh
mkdir -p build
pdc apps/tanglbit/Source build/TanglBit.pdx
open -a "$HOME/Developer/PlaydateSDK/bin/Playdate Simulator.app" build/TanglBit.pdx
```

Press **A** on the title screen and allow the connection if prompted. The game
creates its own player for this launch and opens at the inn's hearth. Try
**Walk to the table**, then **Ask Aria about the northern road**, then
**Leave with the news**. **B** returns to the title screen during play.
On the title screen, **B** still checks the engine version.

<img src="notes/crossroads-on-sim.png" alt="Crossroads Inn running in the Playdate Simulator, with Return to the hearth highlighted" width="320">

## Reading and choosing

**Up/Down** and the **crank** follow the same order. Down scrolls prose to the
end. The next Down highlights the first choice, and further Down inputs move
through the choices and keep the highlight in view. Up reverses that sequence.
If the whole passage fits, the first choice starts highlighted. **A** submits
the highlighted choice. Movement alone never submits a choice.

Crossroads Inn's passages are short. The demo makes the choice list two rows
tall so that its three opening choices exercise the menu viewport. A longer
passage will exercise the handoff between prose and choices.

Pygame models prose and choices as independently scrollable regions. It routes
wheel motion by pointer location and uses Shift with the scroll keys to target
choices. TanglBit keeps the independent positions and instead uses reading
order to hand focus from one region to the other. The potential shared floor
is the distinction between reading position, choice focus, and commitment.
The routing rule and visuals are client policy.

## Read the Lua

- The HTTP callbacks in `Source/main.lua` collect response chunks and decode
  the JSON when complete. Requests start in `update()`, where Playdate can
  pause to show the connection permission prompt.
- `showPassage()` extracts prose and playable choices from the journal.
  `navigate()` changes the local prose offset or choice highlight.
- Confirming a choice sends its server-issued `edge_id`. StoryTangl resolves
  it and returns the next journal fragments.
- The service host, port, and demo world ID are at the top of `main.lua`.

## Try a downloaded MIDI score

TanglBit can play one MIDI cue from the opening envelope's `presentation.music`.
It saves the download in the game's data folder and reads the MIDI events in
Lua. The SDK's file-based MIDI loader returned an empty sequence for the
downloaded file in the Simulator. The probe supports a fixed-tempo score
with square, square, triangle, and noise voices on MIDI channels 1, 2, 3,
and 10. It hands those notes to the native sequencer and honors the opening
cue's loop hint. The track keeps playing across choices, and B stops it on
the way back to the title screen. A failed download or load reports to the
Simulator console and leaves the story playable.

The opt-in **TanglBit Music Probe** serves the
[Crossroads theme](notes/worlds/tanglbit_music_probe/media/crossroads_theme.mid).
The regular Crossroads Inn world retains its text-and-choice journal. To try
the probe, set `worldId` to `"tanglbit_music_probe"` at the top of
`Source/main.lua` and rebuild with the commands above. The compiled package
contains no score.

Start the server from the repository root with both world roots. Use your
StoryTangl Python environment as above.

```sh
TANGL_SERVICE__PATHS__WORLDS='["@path ./worlds/", "@path ./apps/tanglbit/notes/worlds/"]' \
  PYTHONPATH=engine/src:apps/server/src \
  python -m uvicorn tangl.rest.app:app --host 127.0.0.1 --port 8000
```

Press A at the title. The opening passage should appear and the downloaded
jig should begin. Walk outside and back to check that it keeps playing.
Press B to return home. To test replacement, serve a second four-part MIDI
file at the same URL, reopen the same `.pdx`, and press A. The probe downloads
the score again on story entry. In Simulator 3.1.2, the saved
`story-theme.mid` matched the replacement bytes and the sequencer started
with the same compiled package.
For a handheld test, set `serviceHost` to the Mac's LAN address and bind
Uvicorn to that address.

The [score script](notes/crossroads_theme.py) regenerates the MIDI and writes
a WAV preview into `tmp/tanglbit-theme/` when run from the repository root
with NumPy installed. Format negotiation and instrument declarations are
tracked in [#770](https://github.com/derekmerck/storytangl/issues/770).


## Try a downloaded PDI illustration

TanglBit can show one PDI illustration from the current passage beside the
prose, including on revisits. The probe accepts images up to 128 × 112
pixels. Simulator 3.1.2
displayed a 128 × 96 illustration fetched from the server and saved in the
game's data folder. The client package contained no bitmap.

Use Pillow or an image editor to resize and dither your source to a one-bit
PNG. The Playdate SDK's `pdc` compiler makes the PDI. For an asset-only
compile, put `plate.png` in a temporary source folder beside a `main.lua`
containing `function playdate.update() end`, then run
`pdc path/to/source path/to/AssetCompile.pdx`.

Copy the music probe world to a separate world root. Put the resulting
`AssetCompile.pdx/plate.pdi` in that world's `media/` directory, then add
this entry to the opening block's existing `media` list:

```yaml
- name: plate.pdi
  media_role: narrative_im
```

Point `TANGL_SERVICE__PATHS__WORLDS` at that separate world root and use the
same TanglBit probe build. StoryTangl serves the authored PDI through the
ordinary world media URL. Automatic selection of an image variant by client
profile is a separate step.
