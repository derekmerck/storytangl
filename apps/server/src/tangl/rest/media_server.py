"""FastAPI sub-application for serving world media assets."""

from __future__ import annotations

import logging
from mimetypes import add_type
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse

from tangl.config import get_story_media_dir, settings
from tangl.info import __author__, __author_email__, __desc__, __title__, __url__, __version__
from tangl.media.media_data_type import AUDIO_MIME_TYPES
from tangl.rest.media_mounts import mount_system_media
from tangl.service.world_registry import WorldRegistry

logger = logging.getLogger(__name__)

# Keep HTTP file responses consistent with the journal on every OS.
for extension in ("mid", "midi"):
    add_type(AUDIO_MIME_TYPES[extension], f".{extension}")

description = f"Media server for {__desc__.lower()}"

__app_url__ = settings.get("app.url", "localhost:8000")

app = FastAPI(
    title=f"{__title__} Media Server",
    description=description,
    version=__version__,
    servers=[
        {"url": f"{__app_url__}/media", "description": "Reference Media"},
    ],
    contact={
        "name": __author__,
        "url": __url__,
        "email": __author_email__,
    },
    docs_url=None,
    redoc_url=None,
)


def mount_world_media(app: FastAPI, world_id: str, media_dir: Path) -> None:
    """Mount static files for a world's media directory."""

    if not media_dir.exists():
        logger.warning("Media directory %s does not exist", media_dir)
        return

    mount_path = f"/world/{world_id}"
    for route in app.router.routes:
        if getattr(route, "path", None) == mount_path or getattr(route, "prefix", None) == mount_path:
            logger.info("Media already mounted for world '%s'", world_id)
            return

    app.mount(
        mount_path,
        StaticFiles(directory=str(media_dir)),
        name=f"media-world-{world_id}",
    )
    logger.info("Mounted media for world '%s' at /media/world/%s", world_id, world_id)

def initialize_media_mounts(app: FastAPI, world_registry: WorldRegistry) -> None:
    """Mount media directories for every openable world at startup.

    Each book mounts its anthology's shared media under its own world id, the
    id its media URLs carry. The conventional media directory is optional.
    """

    for world_id, (bundle, _story_key) in world_registry.openable.items():
        media_dir = bundle.media_dir
        if "media_dir" not in bundle.manifest.model_fields_set and not media_dir.exists():
            continue
        mount_world_media(app, world_id, media_dir)


def _is_within_root(root: Path, candidate: Path) -> bool:
    return candidate == root or root in candidate.parents


def _resolve_safe_story_media_path(story_id: str, filename: str) -> Path:
    global_root = get_story_media_dir()
    story_root = get_story_media_dir(story_id)
    if global_root is None or story_root is None:
        raise HTTPException(status_code=404, detail="Story media not configured")

    global_root = global_root.resolve()
    root = story_root.resolve()
    if not _is_within_root(global_root, root):
        raise HTTPException(status_code=404, detail="Story media not configured")

    candidate = (root / filename).resolve()
    if not _is_within_root(root, candidate):
        raise HTTPException(status_code=404, detail="Media not found")
    if not candidate.exists() or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Media not found")
    return candidate


@app.get("/story/{story_id}/{filename:path}")
def get_story_media_file(story_id: str, filename: str) -> FileResponse:
    """Serve story-scoped media files via a path-safe lookup."""
    return FileResponse(_resolve_safe_story_media_path(story_id, filename))


mount_system_media(app, mount_path="/sys")
