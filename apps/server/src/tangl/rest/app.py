"""
FastAPI API, media, and docs server for StoryTangl narrative engine.

```bash
$ tangl-serve
```
or

```bash
$ python -m tangl.rest
```

or

```bash
$ uvicorn tangl.rest.app:app
```

Default mounts:
- api:   `/api/v2`
- spec:  `/api/v2/openapi.json`
- docs:  `/docs`
- media: `/media`

Startup mounts media from discovered bundle manifests without compiling worlds.
Script-only ``ServiceManager.load_world`` does not register a bundle media root.

"""
from contextlib import asynccontextmanager
from pathlib import Path
import logging
from uuid import UUID

from fastapi import FastAPI, APIRouter, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.responses import RedirectResponse

from tangl.config import settings
from tangl.rest.dependencies_gateway import get_service_manager
from tangl.rest.media_mounts import mount_system_media
from tangl.rest.media_server import initialize_media_mounts
from tangl.service import ServiceManager
from tangl.service.exceptions import ServiceError
from tangl.service.response import RuntimeInfo
from tangl.service.world_registry import WorldRegistry

logger = logging.getLogger(__name__)
startup_logger = logging.getLogger("uvicorn.error")


def get_user_credentials(service_manager: ServiceManager) -> UUID:
    """Ensure the configured development client secret has a user id."""
    secret = settings.client.secret
    result = service_manager.create_user(secret=secret)

    user_id: UUID | None = None

    if isinstance(result, RuntimeInfo):
        if result.status != "ok":
            raise RuntimeError("Service manager failed to create dev user")
        details = result.details or {}
        raw_user_id = details.get("user_id")
        try:
            user_id = UUID(str(raw_user_id)) if raw_user_id is not None else None
        except (TypeError, ValueError):
            user_id = None

    if user_id is None:
        raise RuntimeError("Service manager failed to return a user identifier")

    logger.debug("Created dev user via service manager", extra={"user_id": str(user_id)})
    return user_id


@asynccontextmanager
async def _app_lifespan(_: FastAPI):
    """Initialize the REST app and announce the service catalog."""
    try:
        service_manager = get_service_manager()
        get_user_credentials(service_manager)
    except Exception:
        logger.exception("Failed to initialize dev user credentials during startup")
        raise
    initialize_media_mounts(media_server, WorldRegistry())
    try:
        info = service_manager.get_system_info()
        worlds = sorted(world.label for world in service_manager.list_worlds())
        startup_logger.info(
            "%s %s | uptime %s | available worlds (%d): %s",
            info.engine,
            info.version,
            info.uptime,
            len(worlds),
            ", ".join(worlds) or "none",
        )
    except (ServiceError, ValidationError) as exc:
        startup_logger.warning("Could not report StoryTangl startup information: %s", exc)
    yield

app = FastAPI(
    docs_url=None,
    redoc_url=None,
    lifespan=_app_lifespan,
)

DEFAULT_APP_URL = "localhost:8000"
__app_url__ = settings.get("app.url", "localhost:8000")

origins = [
    "http://localhost:5173",    # Vue dev app
    "http://127.0.0.1:5173",
    "http://localhost:8000",    # Docker container
    "http://127.0.0.1:8000",
    __app_url__,  # prod
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

mount_system_media(app)

# @app.exception_handler(StoryAccessError)
# def handle_unavailable(request: Request, exc: StoryAccessError):
#     return JSONResponse(
#         {'message': "Story resources unavailable"},
#         status_code=HTTP_400_BAD_REQUEST
#     )

from tangl.rest.api_server import app as api_server
app.mount("/api/v2", api_server, name="api-server")

from tangl.rest.media_server import app as media_server
app.mount("/media", media_server, name="media-server")

docs_dir = settings.service.paths.docs  # type: Path
try:
    # This captures the case where the path is accessed without a slash,
    # which fails to route to the mount otherwise.
    sphinx_docs_files = StaticFiles(directory=docs_dir, html=True)
    app.mount("/docs", sphinx_docs_files, name="sphinx-docs")

    @app.get("/docs")
    async def redirect_to_docs_with_slash():
        return RedirectResponse(url="/docs/")

except (AssertionError, RuntimeError):
    logger.warning("Could not find sphinx docs at %s", docs_dir)

# This _must_ be mounted last b/c it shadows the root path
client_dist_dir = settings.service.paths.client_dist  # type: Path
try:
    client_dist_files = StaticFiles(directory=client_dist_dir, html=True)
    app.mount("/", client_dist_files, name="client")
except (AssertionError, RuntimeError):
    logger.warning("Could not find client dist at %s", client_dist_dir)

# logger.debug( app.routes )
# logger.debug( api_server.routes )
# logger.debug( media_server.routes )
