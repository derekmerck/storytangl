# Repartee sprite animation experiment

This September 2026 experiment tested whether Flux.2 Klein could make a short
idle loop for Repartee's spaceport salon master while keeping his feet, cane,
and silhouette steady. The proof produced a readable blink at game scale.
Breathing remained subtle. The results below describe one character and one
workflow.

## Generating a board versus generating frames

The first pass adapted a contributed ComfyUI canvas workflow into an API graph
using Flux.2 Klein 9B KV, the Qwen text encoder, and BiRefNet for background
removal. When Klein drew all four frames on one canvas, a 2×2 board held the
character together better than a 1×4 strip. Adding a second image as a spatial
guide helped keep the feet in place. The model still drew literal breath puffs,
and the blink held too long in the preview.

The more consistent pass generated each frame independently at 1024×1024.
Every request started from the same slightly noised identity latent, with the
same seed, sampler settings, and reference images. A short prompt described
each change, such as closing both eyelids while leaving the mouth alone.
DWPose did not detect the master's crouched, non-human pose, so a hand-drawn
OpenPose-style guide went into the Klein RefControl LoRA as the first reference,
followed by the identity image. The guide kept the character in place while the
prompts supplied the motion.

At eight scheduler steps, `denoise=0.25` gave identical alpha bounds but only
narrowed the eyes. The `0.40` pass also gave the blink a more explicit prompt
and produced a readable closure with at most one pixel of variation in the
bottom alpha bound at source scale. Both changes were made together, so the
comparison cannot isolate the effect of denoise. Treat the settings as a
starting point for this setup.

## Conforming the result

After background removal, we cropped all four frames to the same union alpha
rectangle and resized them together with nearest-neighbor sampling. Cropping
each frame to its own bounds could have shifted the sprite between poses. The
four 91×112 RGBA cells yielded a 364×112 strip and an equivalent 182×224 grid.
The review WebP held neutral, inhale, blink, and exhale for 380, 130, 100, and
250 ms respectively. The same accepted frames could be packed into either
layout. Inspect the eyes, feet, and cutout edges at the intended display size
before packing.

The shipped spaceport sheets now use localized edits composited onto the
original source and downsampled on the still's sampling grid. That preserves
the shipped still pixel for pixel as frame zero. See the
[Repartee authoring notes](https://github.com/derekmerck/storytangl/blob/main/worlds/repartee_loop/AGENTS.md#sprite-sheets)
for the workflow and provenance, and the
[pygame client guide](https://github.com/derekmerck/storytangl/blob/main/apps/pygame/README.md)
for how the client selects and plays clips.
