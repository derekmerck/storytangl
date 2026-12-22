"""Serve the built client and real REST app in one isolated smoke-test process."""

import argparse
import os
import wave
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

import uvicorn

from tangl.config import settings

WITNESSED_WORLDS = ("reference", "concept_naming_demo", "repartee_loop")
"""The worlds the browser witnesses play; each is copied from the checkout."""


def write_music_probe(world: Path) -> None:
    """Give Chromium actual decodable audio independent of Git LFS."""
    media = world / "media"
    media.mkdir(parents=True)
    cues = (("opening", 20, 48000), ("closing", 32, 48000),
            ("call", 16, 16000), ("response", 24, 15840))
    for name, cycle, samples in cues:
        with wave.open(str(media / f"{name}.wav"), "wb") as audio:
            audio.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
            audio.writeframes(bytes([112] * cycle + [144] * cycle) * (samples // (2 * cycle)))
    (world / "world.yaml").write_text(
        "label: browser_music_probe\nmetadata:\n  title: Browser Music Probe\n"
    )
    (world / "script.yaml").write_text("""\
label: browser_music_probe
scenes:
  inn:
    blocks:
      start:
        content: The music starts here.
        media:
          - name: opening.wav
            media_type: AUDIO
            media_role: music
            staging_hints: {media_timing: loop}
        actions:
          - {text: Keep listening, successor: next}
      next:
        content: The same tune continues.
        media:
          - {name: call.wav, media_type: AUDIO, media_role: character_vox}
          - {name: response.wav, media_type: AUDIO, media_role: character_vox}
        actions:
          - {text: Hear them again, successor: next}
          - {text: Change the tune, successor: end}
      end:
        content: A new tune begins.
        media:
          - name: closing.wav
            media_type: AUDIO
            media_role: music
            staging_hints: {media_timing: loop}
""")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path)
    parser.add_argument("--profile", choices=("native_in_mem", "json_file"), default="native_in_mem")
    parser.add_argument("--log-name", default="server.log")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[3]
    owner = nullcontext(args.root) if args.root else TemporaryDirectory(prefix="storytangl-browser-")
    with owner as temporary:
        root = Path(temporary)
        if args.root is None:
            for world in WITNESSED_WORLDS:
                copytree(repo / "worlds" / world, root / "worlds" / world)
            write_music_probe(root / "worlds" / "browser_music_probe")
        settings.set("service.paths.worlds", [root / "worlds"])
        settings.set("service.paths.client_dist", repo / "apps/web/dist")
        for key in ("user_data", "story_media", "cache_data"):
            directory = root / key
            directory.mkdir(exist_ok=True)
            settings.set(f"service.paths.{key}", directory)
        settings.set("service.persistence", args.profile)
        os.environ["TANGL_SERVICE__PATHS__CACHE_DATA"] = f"@path {root / 'cache_data'}"
        settings.set("service.caches.shelved", True)
        settings.set("client.secret", "browser-server-bootstrap")

        from tangl.rest.app import app

        logs = repo / "apps/web/e2e-artifacts"
        logs.mkdir(exist_ok=True)
        config = deepcopy(uvicorn.config.LOGGING_CONFIG)
        config["handlers"]["file"] = {
            "class": "logging.FileHandler",
            "filename": str(logs / args.log_name),
            "mode": "w",
            "formatter": "default",
        }
        for logger in ("uvicorn", "uvicorn.access"):
            config["loggers"][logger]["handlers"].append("file")
        uvicorn.run(app, host="127.0.0.1", port=4173, log_config=config)
