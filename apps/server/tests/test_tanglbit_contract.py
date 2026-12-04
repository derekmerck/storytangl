"""Drive the shipping TanglBit Lua client against the real REST app."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tangl.core import Registry
from tangl.persistence import PersistenceManagerFactory
from tangl.rest import dependencies, dependencies_gateway, media_server
from tangl.rest.app import app
from tangl.service import world_registry
from tangl.story import World

TANGLBIT = Path(__file__).resolve().parents[2] / "tanglbit"
WORLD_ID = "tanglbit_music_probe"
WORLD_ROOT = TANGLBIT.parents[1] / "worlds"


def test_tanglbit_crossroads_choice_and_knowledge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lua54 = pytest.importorskip("lupa.lua54", reason="Install apps/tanglbit/tests/requirements.txt")
    monkeypatch.setattr(world_registry, "get_world_dirs", lambda: [WORLD_ROOT])
    monkeypatch.setattr(world_registry, "_MANUAL_WORLDS", {})
    monkeypatch.setattr(world_registry, "_DISCOVERED_REGISTRIES", {})
    monkeypatch.setattr(World, "_instances", Registry())
    persistence = PersistenceManagerFactory.json_file(base_path=tmp_path / "users")
    monkeypatch.setattr(dependencies, "_persistence", persistence)
    monkeypatch.setattr(dependencies_gateway, "_service_manager", None)
    monkeypatch.setattr(dependencies_gateway, "_api_key_index", {})
    monkeypatch.setattr(media_server.app.router, "routes", list(media_server.app.router.routes))

    lua = lua54.LuaRuntime(unpack_returned_tuples=True)
    globals_ = lua.globals()
    globals_.tanglbitConfig = lua.table(world=WORLD_ID)
    globals_.json = lua.table(
        decode=lambda body: lua.table_from(json.loads(body), recursive=True),
        encode=lambda payload: json.dumps(dict(payload.items())),
    )
    posts: list[dict[str, str]] = []
    downloaded: set[str] = set()
    offered_edges: dict[str, str] = {}

    with TestClient(app) as client:
        def send(method: str, path: str, api_key: str | None, body: str) -> tuple[int, bytes]:
            headers = {"X-API-Key": api_key} if api_key else {}
            if body:
                headers["Content-Type"] = "application/json"
            if method == "POST" and path == "/api/v2/story/do":
                posts.append(json.loads(body))
            response = client.request(method, path, headers=headers, content=body)
            response.raise_for_status()
            if path.startswith("/media/"):
                asset = Path(path).name
                assert response.content == (WORLD_ROOT / WORLD_ID / "media" / asset).read_bytes()
                downloaded.add(asset)
            if path.startswith(("/api/v2/story/create", "/api/v2/story/do")):
                envelope = response.json()
                offered_edges.clear()
                offered_edges.update(
                    (fragment["label"], fragment["edge_id"])
                    for fragment in envelope["fragments"]
                    if fragment["fragment_type"] == "choice" and fragment["step"] == envelope["step"]
                )
            return response.status_code, response.content

        globals_.sendRequest = send
        lua.execute((TANGLBIT / "tests" / "playdate_stub.lua").read_text())
        lua.execute((TANGLBIT / "Source" / "main.lua").read_text())
        play = globals_.input

        def visible(text: str) -> bool:
            return any(text in line for line in globals_.screen)

        play("A")
        assert visible("The Crossroads Inn")
        assert visible("Northern road: Unknown")
        assert visible("A jig drifts from the inn")
        ask = offered_edges["Ask Aria about the northern road"]

        play("A")
        assert posts == [{"edge_id": ask}]
        assert visible("Aria lowers her voice")
        assert visible("*Aria:* The northern road to Fnord is open again")
        assert visible("Northern road: Open")
        assert not visible("A Choose")
        assert not visible("Down to choices")
        return_edge = offered_edges["Return to the hearth"]

        play("A")
        for _ in range(40):
            if visible("Down to choices"):
                break
            play(None, 1)
        assert visible("Down to choices")
        play(None, 1)
        assert visible("A Choose")
        play("Up")
        assert visible("Down to choices")
        play("A")
        assert posts == [{"edge_id": ask}]

        play("Down")
        play("A")
        assert posts == [{"edge_id": ask}, {"edge_id": return_edge}]
        assert visible("A jig drifts from the inn")
        assert visible("Northern road: Open")
        assert downloaded == {"inn.pdi", "aria.pdi", "crossroads_theme.mid"}
