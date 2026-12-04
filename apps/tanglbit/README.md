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
apps/tanglbit/build.sh
open -a "$HOME/Developer/PlaydateSDK/bin/Playdate Simulator.app" build/TanglBit.pdx
```

Press **A** on the title screen and allow the connection if prompted. The game
creates its own player for this launch and opens at the inn's hearth. Try
**Walk to the table**, then **Ask Aria about the northern road**, then
**Leave with the news**. **B** returns to the title screen during play.
On the title screen, **B** still checks the engine version.

<img src="notes/crossroads-on-sim.png" alt="Crossroads Inn running in the Playdate Simulator, with Return to the hearth highlighted" width="320">

## Set build defaults

`apps/tanglbit/build.sh` reads these environment variables and bakes them
into the `.pdx`. You can export them in your shell or set them for one build.
The script accepts an output path as its first argument.

| Variable | Default | Purpose |
| --- | --- | --- |
| `TANGLBIT_HOST` | `127.0.0.1` | StoryTangl hostname or IPv4 address |
| `TANGLBIT_PORT` | `8000` | StoryTangl HTTP port |
| `TANGLBIT_WORLD` | `crossroads_sponsor` | World ID sent to StoryTangl |

## Reading and choosing

**Up/Down** and the **crank** follow the same order. Down scrolls prose to the
end. The next Down highlights the first choice, and further Down inputs move
through the choices and keep the highlight in view. Up reverses that sequence.
If the whole passage fits, the first choice starts highlighted. **A** submits
the highlighted choice. Movement alone never submits a choice.

Crossroads Inn's passages are short. The demo makes the choice list two rows
tall so that its three opening choices exercise the menu viewport. A longer
passage will exercise the handoff between prose and choices. A page with no
prose is a menu, such as a city map's list of places, so its choices take the
reading area: seven rows, or six under a knowledge line.

Dialog lines (`attributed` fragments) read inline in story order, each as a
paragraph led by the speaker in bold: **Aria:** The northern road... The
speaker is the service's `who`, so learned names arrive already realized.

Pygame models prose and choices as independently scrollable regions. It routes
wheel motion by pointer location and uses Shift with the scroll keys to target
choices. TanglBit keeps the independent positions and instead uses reading
order to hand focus from one region to the other. The potential shared floor
is the distinction between reading position, choice focus, and commitment.
The routing rule and visuals are client policy.

## Text and font coverage

The current client uses the SDK's Asheville 14 baseline. Newsleak Serif was
also tried in the Simulator and was harder to read at this size. The
baseline specimen showed missing-glyph markers for smart quotes, em dashes,
and letters in `déjà vu` and `Æthelred`.

Use straight quotes and apostrophes, hyphens, and three periods as the
Playdate display equivalents of smart punctuation. Preserve letters such as
`é`, `ñ`, and `Æ` in story text and choice labels. The StoryTangl turned G,
`⅁` (U+2141), is also a required glyph for branding and live prompts.
A rasterized wordmark can carry it in artwork. Live text needs it in the
font. Check coverage with real names, passages, and prompts before choosing
or extending a bitmap face. Any punctuation normalization belongs in the
client before text measurement and wrapping.

## Read the Lua

- The HTTP callbacks in `Source/main.lua` collect response chunks and decode
  the JSON when complete. Requests start in `update()`, where Playdate can
  pause to show the connection permission prompt.
- `showPassage()` extracts prose and playable choices from the journal.
  `navigate()` changes the local prose offset or choice highlight.
- Confirming a choice sends its server-issued `edge_id`. StoryTangl resolves
  it and returns the next journal fragments.
- The in-game header uses the title returned when the service opens the world.

## Run the REST contract test

CI runs the shipping `main.lua` in Lua 5.4 with a stubbed Playdate SDK and
routes its requests through the real StoryTangl REST app. The test follows
Aria's conversation and checks the choice IDs, scroll-to-choice handoff,
projected knowledge, and downloaded media bytes. Check drawing, sound, and
network timing in the Simulator or on the handheld.

Run the test from the repository root in the StoryTangl development environment:

```sh
poetry run python -m pip install -r apps/tanglbit/tests/requirements.txt
poetry run pytest apps/server/tests/test_tanglbit_contract.py
```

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

The Crossroads media demo in the standard world catalog serves the
[Crossroads theme](../../worlds/tanglbit_music_probe/media/crossroads_theme.mid).
The regular Crossroads Inn world retains its text-and-choice journal. To try
the probe, set the world for this build:

```sh
TANGLBIT_WORLD=tanglbit_music_probe apps/tanglbit/build.sh build/TanglBitKnowledge.pdx
```

Start the server from the repository root with the standard world catalog.
Use your StoryTangl Python environment as above.

```sh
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

The [score script](notes/crossroads_theme.py) regenerates the MIDI and writes
a WAV preview into `tmp/tanglbit-theme/` when run from the repository root
with NumPy installed. Format negotiation and instrument declarations are
tracked in [#770](https://github.com/derekmerck/storytangl/issues/770).

## Try a downloaded PDI illustration

The media demo also serves a 128 × 96 one-bit
[illustration of the inn](../../worlds/tanglbit_music_probe/media/inn.pdi).
Start it using the same instructions as the MIDI probe above. The hearth
shows the picture beside the prose. Outside, the prose uses the full width.
The device downloads the PDI through the media URL in the passage and reads
it from its data folder. The probe's media is served separately from the
client package.
Verified in Simulator 3.1.2 by leaving and returning to the hearth.

Choose **Ask Aria about the northern road** in the demo to try a
[downloaded one-bit portrait](../../worlds/tanglbit_music_probe/README.md).
TanglBit uses the existing image slot for an `avatar_im` when the current
passage has no Playdate `narrative_im`.
[Reload world scripts while editing](../server/README.md#reload-world-scripts-while-editing).

Pillow can resize and dither artwork to a one-bit PNG. Panic's `pdc`
compiler turns PNG into PDI. To reproduce the probe asset from the repository's
[inn SVG](../../worlds/reference/media/images/tavern.svg), run this with
`rsvg-convert`, Pillow, and the Playdate SDK available:

```sh
asset_dir=$(mktemp -d)
mkdir "$asset_dir/Source"
rsvg-convert -w 128 -h 96 -b white worlds/reference/media/images/tavern.svg > "$asset_dir/inn.png"
python -c 'from PIL import Image; import sys; Image.open(sys.argv[1]).convert("L").convert("1").save(sys.argv[2])' \
  "$asset_dir/inn.png" "$asset_dir/Source/inn.png"
touch "$asset_dir/Source/main.lua"
pdc "$asset_dir/Source" "$asset_dir/AssetCompile.pdx"
```

The output is `AssetCompile.pdx/inn.pdi` inside the temporary directory.
The probe world names that precompiled asset in `script.yaml`. StoryTangl
classifies it as an image with `media_format: pdi` and serves its bytes
through the ordinary world media URL. Serving a prepared PDI requires no
SDK installation on the server.

A future Playdate client profile can request PDI as a derivative of an
authored or generated SVG. For on-demand conversion, the server will
rasterize the SVG, prepare a one-bit PNG with Pillow, and compile it with
Panic's `pdc`. Cache the resulting PDI by source content and conversion
settings. Install the Playdate SDK on servers that generate these
derivatives.
[Media design](../../engine/src/tangl/media/MEDIA_DESIGN.md#client-capability-tiers-and-what-a-payload-declares)

Keep fixed card artwork in SVG and use compiled PDI on the Playdate.
Native drawing is a reasonable option for live labels, counters, or
region highlights. Drawing a whole authored SVG with Playdate geometry
would also require implementing the SVG features that artwork relies on.

## Run the media probe on a Playdate

On December 2, 2026, the media probe ran on a physical Playdate using a
build from SDK 3.1.2. The handheld opened the story over Wi-Fi, played the
downloaded MIDI score, and displayed the downloaded one-bit inn illustration.
The same StoryTangl service resolved choices and served the media. The
client package contained only the compiled Lua and package metadata.
Once the build points to a world, the server can update its text,
choices, and prepared media without rebuilding the client.

1. Put the Playdate and the development machine on the same local network.
   Use the media probe server command above, substituting the machine's LAN
   IPv4 address and your chosen port for `--host` and `--port`.
2. Use the same address and port in the build command. For example:

   ```sh
   TANGLBIT_HOST=192.168.1.10 TANGLBIT_PORT=8000 TANGLBIT_WORLD=tanglbit_music_probe \
     apps/tanglbit/build.sh build/TanglBitHandheld.pdx
   ```

   Open the resulting `.pdx` in the Simulator.
3. Connect and unlock the Playdate over USB, then choose **Device → Upload
   Game to Device** in the Simulator. Press **A** on the title screen and
   allow the network connection if prompted.
   [Panic's SDK 3.1.2 manual](https://sdk.play.date/3.1.2/Inside%20Playdate.html)
4. At the hearth, check for the theme and illustration. Choose **Step
   outside**, then **Return to the hearth**. The picture should clear and
   return with the passage while the music keeps playing. **B** returns to
   the title and stops the music.

Wi-Fi wake after idle, recovery after an interrupted choice, and a handheld
test of replacing the hosted PDI with the same build are tracked in
[#768](https://github.com/derekmerck/storytangl/issues/768).
