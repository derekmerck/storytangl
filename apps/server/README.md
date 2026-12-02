# StoryTangl REST server

From the repository root, start the server with `poetry run tangl-serve`.
The OpenAPI explorer is at `http://localhost:8000/docs`.

## Reload world scripts while editing

Install [watchfiles](https://pypi.org/project/watchfiles/) into the Python
environment that runs Uvicorn. It enables
[Uvicorn's reload filters](https://uvicorn.dev/settings/#reloading-with-watchfiles)
for YAML files.

```sh
poetry run python -m pip install watchfiles
```

From the repository root, start the development server with these flags:

```sh
PYTHONPATH=engine/src:apps/server/src \
  poetry run python -m uvicorn tangl.rest.app:app \
  --host 127.0.0.1 --port 8000 \
  --reload --reload-dir worlds \
  --reload-include '*.yaml' --reload-include '*.yml'
```

For a separate world root, set `TANGL_SERVICE__PATHS__WORLDS` to the
search roots you want to load and point `--reload-dir` at the data you are
editing. For example, to work on the opt-in TanglBit media probe, run:

```sh
TANGL_SERVICE__PATHS__WORLDS='["@path ./apps/tanglbit/notes/worlds/"]' \
  PYTHONPATH=engine/src:apps/server/src \
  poetry run python -m uvicorn tangl.rest.app:app \
  --host 127.0.0.1 --port 8000 \
  --reload --reload-dir apps/tanglbit/notes/worlds \
  --reload-include '*.yaml' --reload-include '*.yml'
```

Saving a matching file restarts the server worker. The next story uses the
updated world data. The default in-memory backend loses its players and
sessions on each restart. Relaunch TanglBit in the Simulator to create a
fresh player and replay the scene with the same `.pdx`.
