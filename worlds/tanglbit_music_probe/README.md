# Crossroads Inn media demo

This world in the standard catalog exercises media and layout for Crossroads
Inn. Start at the hearth to see [the inn](media/inn.pdi) and hear
[the theme](media/crossroads_theme.mid). Choose **Ask Aria about the northern
road** to see [Aria's portrait](media/aria.pdi) beside her reply. Both images
use the same Playdate image slot. Returning to the hearth restores the inn.

The **What you know** line below the title starts at **Northern road: Unknown**. Asking Aria
changes it to **Open**, and it stays open when you return to the hearth.
The probe projects this value through the `ui-knowledge` story-info channel.
Aria's reply is long enough to scroll beside her portrait. At the bottom,
one more Down or crank tick focuses the first choice. Up from that choice
returns focus to the prose.

## Play in the CLI

From the repository root, launch `poetry run tangl-cli` and enter:

```text
create_user crossroads-reader
run_script worlds/tanglbit_music_probe/cli_witness.txt
```

The walkthrough checks the prose, numbered choices, media placeholders, and
the `status ui-knowledge` readout before and after speaking to Aria.

Aria's 72 × 72 portrait was made with StoryTangl's DiceBear forge. Pass
`PortraitSpec(label="aria", identity_key="crossroads.aria", explicit_seed="aria")`
through `adapt_portrait_spec` and `DiceBearForge.create_media` to get the
Lorelei SVG. Rasterize it on white at 72 × 72, threshold grayscale at 155,
and compile the one-bit PNG with `pdc`. The
[pack manifest](media/manifest.json) records the source and output hashes.

[Run the demo in TanglBit](../../apps/tanglbit/README.md#try-a-downloaded-midi-score).
