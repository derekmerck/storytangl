# TanglBit media probe

This opt-in world exercises media and layout for Crossroads Inn. Start at
the hearth to see [the inn](media/inn.pdi) and hear
[the theme](media/crossroads_theme.mid). Choose **Ask Aria about the northern
road** to see [Aria's portrait](media/aria.pdi) beside her reply. Both images
use the same Playdate image slot. Returning to the hearth restores the inn.

Aria's 72 × 72 portrait was made with StoryTangl's DiceBear forge. Pass
`PortraitSpec(label="aria", identity_key="crossroads.aria", explicit_seed="aria")`
through `adapt_portrait_spec` and `DiceBearForge.create_media` to get the
Lorelei SVG. Rasterize it on white at 72 × 72, threshold grayscale at 155,
and compile the one-bit PNG with `pdc`. The
[pack manifest](media/manifest.json) records the source and output hashes.

[Run the probe in TanglBit](../../../README.md#try-a-downloaded-midi-score).
