from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from fastapi.routing import APIRoute
from functools import wraps
from pytest_helpers.service_routes import REST_STUB_ROUTES, ROUTES

from tangl.config import settings
from tangl.core import Selector
from tangl.rest.app import app
from tangl.rest.api_server import app as api_app
from tangl.rest.dependencies import reset_service_state_for_testing
from tangl.rest.dependencies_gateway import (
    get_service_manager,
    reset_service_manager_for_testing,
)
from tangl.service import ServiceAccess
from tangl.service.service_method import get_service_method_spec
from tangl.service.user.user import User
from tangl.story.fabula.world import World
from tangl.story.episode import Action
from tangl.utils.hash_secret import key_for_secret, uuid_for_secret
from tangl.vm.runtime.ledger import Ledger
from tangl.service.remote_service_manager import RemoteServiceManager
from tangl.service.service_manager import ServiceManager


def _write_story_bundle(
    root: Path,
    *,
    with_projector: bool = False,
    with_choice_payload_hints: bool = False,
    with_choice_blocker: bool = False,
) -> str:
    world_dir = root / "story_demo"
    world_dir.mkdir()
    action_lines = [
        "          - text: Continue",
        "            successor: end",
    ]
    if with_choice_payload_hints:
        action_lines.extend(
            [
                "            accepts:",
                "              kind: quantity",
                "              min: 1",
                "              max: 3",
                "              unit: ration",
                "              cost_previews:",
                "                - ledger_key: supplies",
                "                  delta: -1",
                "                  unit: ration",
                "            ui_hints:",
                "              hotkey: b",
                "              source_kind: market",
                "              contribution: purchase",
                "              cost_previews:",
                "                - ledger_key: purse",
                "                  delta: -2",
                "                  unit: coin",
            ]
        )
    if with_choice_blocker:
        action_lines.extend(
            [
                "            conditions:",
                "              - \"False\"",
                "            blockers:",
                "              - code: needs_permit",
                "                message: A valid permit is required.",
                "                refs:",
                "                  - permit-status",
            ]
        )
    (world_dir / "world.yaml").write_text(
        "\n".join(
            [
                "label: story_demo",
                "scripts: script.yaml",
            ]
        ),
        encoding="utf-8",
    )
    (world_dir / "script.yaml").write_text(
        "\n".join(
            [
                "label: story_demo",
                "metadata:",
                "  title: Story Demo",
                "  author: Tests",
                "  start_at: intro.start",
                "scenes:",
                "  intro:",
                "    blocks:",
                "      start:",
                "        content: Start",
                "        actions:",
                *action_lines,
                "      end:",
                "        content: End",
            ]
        ),
        encoding="utf-8",
    )
    if with_projector:
        (world_dir / "domain").mkdir()
        package_dir = world_dir / "story_demo"
        package_dir.mkdir()
        (package_dir / "__init__.py").write_text("", encoding="utf-8")
        (package_dir / "domain.py").write_text(
            "\n".join(
                [
                    "from tangl.core import BehaviorRegistry",
                    "from tangl.presentation.projection import (",
                    "    InfoAffordance, KvListValue, ProjectedSection,",
                    ")",
                    "from tangl.presentation.values import KvRow",
                    "",
                    "world_dispatch = BehaviorRegistry(label='story_demo.presentation')",
                    "",
                    "def advertise_world_state(**_kw):",
                    "    return InfoAffordance(channel_id='ui-mystery', label='Mystery')",
                    "",
                    "def project_world_state(*, ctx, request, **_kw):",
                    "    if 'ui-mystery' not in request.requested_channels():",
                    "        return None",
                    "    return ProjectedSection(",
                    '        section_id="world_state",',
                    '        title="World State",',
                    '        kind="mystery",',
                    "        value=KvListValue(",
                    "            items=[",
                    '                KvRow(key="Mood", value="tense"),',
                    '                KvRow(key="Step Seen", value=ctx.step),',
                    "            ]",
                    "        ),",
                    "    )",
                    "",
                    "world_dispatch.register(",
                    "    advertise_world_state, task='advertise_story_info_channels',",
                    ")",
                    "world_dispatch.register(project_world_state, task='get_story_info')",
                    "",
                    "def get_authorities():",
                    "    return [world_dispatch]",
                ]
            ),
            encoding="utf-8",
        )
    return "story_demo"


def _write_lossy_story_bundle(root: Path) -> str:
    world_dir = root / "lossy_story"
    world_dir.mkdir()
    (world_dir / "world.yaml").write_text(
        "\n".join(
            [
                "label: lossy_story",
                "codec: twine",
                "scripts: story.twee",
            ]
        ),
        encoding="utf-8",
    )
    (world_dir / "story.twee").write_text(
        "\n".join(
            [
                ":: StoryTitle",
                "Lossy Story",
                "",
                ":: StoryData",
                '{"start":"Begin","format":"Twine 2","format-version":"2.0"}',
                "",
                ":: Begin",
                '<<display "End">>',
                "<<if $torch>>Lit<<endif>>",
                "[[Go->End]]",
                "",
                ":: End",
                "Done.",
            ]
        ),
        encoding="utf-8",
    )
    return "lossy_story"


def _session_value(payload: dict[str, object], key: str) -> object | None:
    sections = payload.get("sections")
    if not isinstance(sections, list):
        return None

    for section in sections:
        if not isinstance(section, dict):
            continue
        if section.get("section_id") != "session":
            continue
        value = section.get("value")
        if not isinstance(value, dict) or value.get("value_type") != "kv_list":
            continue
        items = value.get("items")
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("key") == key:
                return item.get("value")
    return None


def _first_choice_fragment(payload: dict[str, object]) -> dict[str, object]:
    fragments = payload.get("fragments")
    assert isinstance(fragments, list)
    for fragment in fragments:
        if isinstance(fragment, dict) and fragment.get("fragment_type") == "choice":
            return fragment
    raise AssertionError(f"No choice fragment found in {fragments}")


@pytest.fixture()
def story_client(tmp_path: Path, monkeypatch) -> tuple[TestClient, dict[str, str], str]:
    world_label = _write_story_bundle(tmp_path)
    monkeypatch.setattr("tangl.service.world_registry.get_world_dirs", lambda: [tmp_path])

    reset_service_state_for_testing()
    reset_service_manager_for_testing()
    World.clear_instances()
    service_manager = get_service_manager()
    secret = settings.client.secret
    user_id = uuid_for_secret(secret)
    user = User(uid=user_id)
    user.set_secret(secret)
    service_manager.persistence.save(user)

    client = TestClient(app, base_url="http://test/api/v2/")
    headers = {"X-API-Key": key_for_secret(secret)}
    try:
        yield client, headers, world_label
    finally:
        client.close()
        World.clear_instances()
        reset_service_manager_for_testing()
        reset_service_state_for_testing()


@pytest.fixture()
def payload_story_client(tmp_path: Path, monkeypatch) -> tuple[TestClient, dict[str, str], str]:
    world_label = _write_story_bundle(
        tmp_path,
        with_choice_payload_hints=True,
        with_choice_blocker=True,
    )
    monkeypatch.setattr("tangl.service.world_registry.get_world_dirs", lambda: [tmp_path])

    reset_service_state_for_testing()
    reset_service_manager_for_testing()
    World.clear_instances()
    service_manager = get_service_manager()
    secret = settings.client.secret
    user_id = uuid_for_secret(secret)
    user = User(uid=user_id)
    user.set_secret(secret)
    service_manager.persistence.save(user)

    client = TestClient(app, base_url="http://test/api/v2/")
    headers = {"X-API-Key": key_for_secret(secret)}
    try:
        yield client, headers, world_label
    finally:
        client.close()
        World.clear_instances()
        reset_service_manager_for_testing()
        reset_service_state_for_testing()


def test_world_preflight_rest_returns_clean_report(
    story_client: tuple[TestClient, dict[str, str], str],
) -> None:
    client, _headers, world_label = story_client

    response = client.get(f"world/{world_label}/preflight")

    assert response.status_code == 200
    payload = response.json()
    assert payload["world_id"] == world_label
    assert payload["status"] == "ok"
    assert payload["diagnostics"] == []


def test_world_preflight_rest_returns_decode_diagnostics(tmp_path: Path, monkeypatch) -> None:
    world_label = _write_lossy_story_bundle(tmp_path)
    monkeypatch.setattr("tangl.service.world_registry.get_world_dirs", lambda: [tmp_path])

    reset_service_state_for_testing()
    reset_service_manager_for_testing()
    World.clear_instances()
    client = TestClient(app, base_url="http://test/api/v2/")
    try:
        response = client.get(f"world/{world_label}/preflight")

        assert response.status_code == 200
        payload = response.json()
        assert payload["world_id"] == world_label
        assert payload["status"] == "ok"
        diagnostics = payload["diagnostics"]
        assert diagnostics
        assert {item["phase"] for item in diagnostics} == {"decode"}
        assert {item["severity"] for item in diagnostics} == {"warning"}
        assert any(item["code"].startswith("decode:unsupported_feature") for item in diagnostics)
    finally:
        client.close()
        World.clear_instances()
        reset_service_manager_for_testing()
        reset_service_state_for_testing()


def test_canonical_service_route_inventory_is_mounted() -> None:
    mounted = {(method, route.path) for route in api_app.routes if isinstance(route, APIRoute)
               for method in route.methods}
    expected = set().union(*ROUTES.values())
    assert expected <= mounted
    assert REST_STUB_ROUTES == {("PUT", "/user/world")}
    with TestClient(api_app) as client:
        assert client.put("/user/world").status_code == 501


def test_remote_preflight_through_world_router(tmp_path: Path, monkeypatch) -> None:
    world_label = _write_lossy_story_bundle(tmp_path)
    monkeypatch.setattr("tangl.service.world_registry.get_world_dirs", lambda: [tmp_path])
    calls = []
    original = ServiceManager.preflight_world

    @wraps(original)
    def record_preflight(self, *, world_id):
        calls.append(world_id)
        return original(self, world_id=world_id)

    monkeypatch.setattr(ServiceManager, "preflight_world", record_preflight)
    reset_service_state_for_testing()
    reset_service_manager_for_testing()
    World.clear_instances()
    client = TestClient(app, base_url="http://test/api/v2/")

    class Session:
        def request(self, *, method, url, params, json, headers, timeout):
            assert headers is None
            return client.request(method, url, params=params, json=json, headers=headers)

    try:
        manager = RemoteServiceManager("http://test/api/v2", session=Session())
        report = manager.preflight_world(world_id=world_label)
        assert calls == [world_label]
        assert report.world_id == world_label and report.status == "ok"
        assert any(item.code.startswith("decode:unsupported_feature") for item in report.diagnostics)
    finally:
        client.close()
        World.clear_instances()
        reset_service_manager_for_testing()
        reset_service_state_for_testing()


def test_world_preflight_rest_returns_404_for_unknown_world(
    story_client: tuple[TestClient, dict[str, str], str],
) -> None:
    client, _headers, _world_label = story_client

    response = client.get("world/missing_world/preflight")

    assert response.status_code == 404


def test_canonical_creation_route_walkthrough(
    story_client: tuple[TestClient, dict[str, str], str],
) -> None:
    client, _headers, world_label = story_client
    with client:
        registered = client.post("user/create", params={"secret": str(uuid4())})
        assert registered.status_code == 200
        credentials = registered.json()
        headers = {"X-API-Key": credentials["api_key"]}
        assert client.get("user/info", headers=headers).json()["current_ledger_id"] is None

        created = client.post(
            "story/create",
            params={"world_id": world_label, "init_mode": "EAGER"},
            headers=headers,
        )
        assert created.status_code == 200
        initial = created.json()
        assert initial["metadata"]["world_id"] == world_label
        assert initial["metadata"]["world_title"] == "Story Demo"
        assert _first_choice_fragment(initial)["edge_id"]
        user = get_service_manager().persistence.get(UUID(credentials["user_id"]))
        assert user.current_ledger_id is not None
        assert client.get("user/info", headers=headers).json()["current_ledger_id"] == str(
            user.current_ledger_id
        )

        update = client.get("story/update", headers=headers)
        assert update.status_code == 200
        current = update.json()
        assert current["metadata"]["world_title"] == initial["metadata"]["world_title"]
        assert current["step"] == initial["step"]
        choice = _first_choice_fragment(current)
        advanced = client.post("story/do", json={"edge_id": choice["edge_id"]}, headers=headers)
        assert advanced.status_code == 200
        assert advanced.json()["step"] > initial["step"]
        assert any(
            fragment.get("content") == "End"
            for fragment in advanced.json()["fragments"]
        )

        obsolete = client.post(
            "story/story/create", params={"world_id": world_label}, headers=headers
        )
        assert obsolete.status_code == 404
        schema = client.get("openapi.json").json()
        assert "/story/story/create" not in schema["paths"]
        assert "post" in schema["paths"]["/story/create"]
        assert client.delete("story/drop", headers=headers).status_code == 200
        assert client.get("user/info", headers=headers).json()["current_ledger_id"] is None


def test_story_rest_envelope_flow(
    story_client: tuple[TestClient, dict[str, str], str],
    monkeypatch,
) -> None:
    client, headers, world_label = story_client

    create = client.post(
        "story/create",
        params={"world_id": world_label, "init_mode": "EAGER"},
        headers=headers,
    )
    assert create.status_code == 200
    created = create.json()
    assert isinstance(created.get("fragments"), list)
    create_fragments = created.get("fragments", [])
    assert isinstance(create_fragments, list)

    service_manager = get_service_manager()
    user_id = uuid_for_secret(settings.client.secret)
    user = service_manager.persistence.get(user_id)
    assert user is not None
    assert user.current_ledger_id is not None
    ledger = service_manager.persistence.get(user.current_ledger_id)
    assert ledger is not None
    start = ledger.cursor
    choice = next(start.edges_out(Selector(has_kind=Action, trigger_phase=None)))
    edge_id = str(choice.uid)

    update = client.get("story/update", headers=headers)
    assert update.status_code == 200
    envelope = update.json()
    assert isinstance(envelope.get("fragments"), list)

    captured: dict[str, object] = {}
    original_resolve = Ledger.resolve_choice

    def _capture_resolve(self, edge_id, *, choice_payload=None, **kwargs):
        captured["edge_id"] = edge_id
        captured["choice_payload"] = choice_payload
        return original_resolve(self, edge_id, choice_payload=choice_payload, **kwargs)

    monkeypatch.setattr(Ledger, "resolve_choice", _capture_resolve)

    payload = {"move": "knight", "to": "b6"}
    do = client.post(
        "story/do",
        json={"edge_id": edge_id, "payload": payload},
        headers=headers,
    )
    assert do.status_code == 200
    post_do_envelope = do.json()
    assert isinstance(post_do_envelope.get("fragments"), list)
    assert post_do_envelope.get("step", 0) >= envelope.get("step", 0)
    assert captured.get("edge_id") == choice.uid
    assert captured.get("choice_payload") == payload

    catalog = client.get("story/info", headers=headers)
    assert catalog.status_code == 200
    assert catalog.json()["channels"][0]["channel_id"] == "ui-sidebar"
    status = client.get(
        "story/info",
        params={"channels": "ui-sidebar"},
        headers=headers,
    )
    assert status.status_code == 200
    status_payload = status.json()
    assert status_payload.get("sections")
    step_value = _session_value(status_payload, "Step")
    assert isinstance(step_value, int)
    assert step_value >= post_do_envelope.get("step", 0)

    drop = client.delete("story/drop", headers=headers)
    assert drop.status_code == 200
    dropped = drop.json()
    assert dropped.get("status") == "ok"
    assert dropped.get("dropped_ledger_id")


def test_story_update_preserves_choice_fragment_uid_and_edge_id(
    story_client: tuple[TestClient, dict[str, str], str],
) -> None:
    client, headers, world_label = story_client

    create = client.post(
        "story/create",
        params={"world_id": world_label, "init_mode": "EAGER"},
        headers=headers,
    )
    assert create.status_code == 200

    update = client.get("story/update", headers=headers)
    assert update.status_code == 200
    choice = _first_choice_fragment(update.json())

    assert isinstance(choice.get("uid"), str)
    assert isinstance(choice.get("edge_id"), str)
    assert choice["uid"] != choice["edge_id"]
    assert choice["label"] == "Continue"
    assert "seq" not in choice
    assert choice["step"] == update.json()["step"]

    resolved = client.post(
        "story/do",
        json={"edge_id": choice["edge_id"]},
        headers=headers,
    )
    assert resolved.status_code == 200


def test_story_do_accepts_find_edge_command_requests(
    story_client: tuple[TestClient, dict[str, str], str],
) -> None:
    client, headers, world_label = story_client

    create = client.post(
        "story/create",
        params={"world_id": world_label, "init_mode": "EAGER"},
        headers=headers,
    )
    assert create.status_code == 200
    created = create.json()

    unknown = client.post(
        "story/do",
        json={
            "find_edge": {
                "kind": "command",
                "command": "dance sideways",
            }
        },
        headers=headers,
    )
    assert unknown.status_code == 200
    unknown_payload = unknown.json()
    assert unknown_payload["step"] == created["step"]
    assert unknown_payload["fragments"] == []
    assert unknown_payload["ux_events"][0]["event_type"] == "edge_not_found"

    resolved = client.post(
        "story/do",
        json={
            "find_edge": {
                "kind": "command",
                "command": "continue",
            }
        },
        headers=headers,
    )
    assert resolved.status_code == 200
    assert resolved.json()["step"] > created["step"]


def test_story_jump_moves_the_cursor_and_refuses_unknown_nodes(
    story_client: tuple[TestClient, dict[str, str], str],
) -> None:
    client, headers, world_label = story_client
    create = client.post(
        "story/create",
        params={"world_id": world_label, "init_mode": "EAGER"},
        headers=headers,
    )
    assert create.status_code == 200
    created = create.json()

    jumped = client.post("story/jump", params={"node_id": created["cursor_id"]}, headers=headers)
    assert jumped.status_code == 200
    assert jumped.json()["step"] > created["step"]

    missing = client.post("story/jump", params={"node_id": str(uuid4())}, headers=headers)
    assert missing.status_code == 400


def test_story_update_preserves_choice_payload_contracts(
    payload_story_client: tuple[TestClient, dict[str, str], str],
) -> None:
    client, headers, world_label = payload_story_client

    create = client.post(
        "story/create",
        params={"world_id": world_label, "init_mode": "EAGER"},
        headers=headers,
    )
    assert create.status_code == 200

    update = client.get("story/update", headers=headers)
    assert update.status_code == 200
    choice = _first_choice_fragment(update.json())

    assert choice["accepts"] == {
        "kind": "quantity",
        "required": True,
        "min": 1,
        "max": 3,
        "step": 1,
        "unit": "ration",
        "cost_previews": [
            {"ledger_key": "supplies", "delta": -1, "unit": "ration"},
        ],
    }
    assert choice["ui_hints"] == {
        "hotkey": "b",
        "source_kind": "market",
        "contribution": "purchase",
        "cost_previews": [
            {"ledger_key": "purse", "delta": -2, "unit": "coin"},
        ],
    }
    assert choice["blockers"] == [
        {
            "code": "needs_permit",
            "message": "A valid permit is required.",
            "refs": ["permit-status"],
            "replaces_text": False,
        }
    ]
    grammar = update.json()["metadata"]["grammar"]
    assert grammar["examples"] == ["Continue"]
    assert grammar["verbs"] == [
        {
            "verb": "continue",
            "aliases": [],
            "frames": ["Continue"],
        }
    ]


def test_story_runtime_endpoints_publish_envelope_payload_schema() -> None:
    schema = api_app.openapi()

    for path, method in (
        ("/story/create", "post"),
        ("/story/update", "get"),
        ("/story/do", "post"),
        ("/story/jump", "post"),
    ):
        response_schema = schema["paths"][path][method]["responses"]["200"]["content"][
            "application/json"
        ]["schema"]
        assert response_schema["$ref"].endswith("/RuntimeEnvelopePayload")

    payload_schema = schema["components"]["schemas"]["RuntimeEnvelopePayload"]
    assert payload_schema["properties"]["fragments"]["items"]["type"] == "object"
    metadata_ref = payload_schema["properties"]["metadata"]["$ref"]
    assert metadata_ref.endswith("/RuntimeMetadata")


def test_info_endpoints_publish_only_the_channels_selector() -> None:
    schema = api_app.openapi()

    for path in ("/story/info", "/world/{world_id}/info"):
        parameters = schema["paths"][path]["get"]["parameters"]
        query_names = {
            parameter["name"]
            for parameter in parameters
            if parameter["in"] == "query"
        }
        assert "channels" in query_names
        assert {"kind", "kinds", "query"}.isdisjoint(query_names)
        response_schema = schema["paths"][path]["get"]["responses"]["200"]["content"][
            "application/json"
        ]["schema"]
        assert response_schema["$ref"].endswith("/ProjectedState")


def test_story_info_returns_403_when_endpoint_is_restricted_for_non_privileged_user(
    story_client: tuple[TestClient, dict[str, str], str],
) -> None:
    from dataclasses import replace

    client, headers, world_label = story_client
    create = client.post(
        "story/create",
        params={"world_id": world_label, "init_mode": "EAGER"},
        headers=headers,
    )
    assert create.status_code == 200

    service_manager = get_service_manager()
    method = service_manager.get_story_info.__func__
    previous_spec = get_service_method_spec(method)
    assert previous_spec is not None
    setattr(
        method,
        "_service_method_spec",
        replace(previous_spec, access=ServiceAccess.DEV),
    )
    try:
        response = client.get("story/info", headers=headers)
        assert response.status_code == 403
        detail = response.json().get("detail", "")
        assert "Access denied" in detail
    finally:
        setattr(method, "_service_method_spec", previous_spec)


def test_story_info_returns_world_authored_projected_sections(
    projected_story_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = projected_story_client

    discovery = client.get("story/info", headers=headers)
    assert discovery.status_code == 200
    assert [channel["channel_id"] for channel in discovery.json()["channels"]] == [
        "ui-sidebar",
        "ui-mystery",
    ]
    response = client.get(
        "story/info",
        params={"channels": "ui-mystery"},
        headers=headers,
    )
    assert response.status_code == 200
    payload = response.json()
    sections = payload.get("sections")
    assert isinstance(sections, list)
    assert sections[0]["section_id"] == "world_state"
    assert sections[0]["kind"] == "mystery"
    assert sections[0]["value"]["items"][0]["key"] == "Mood"
    assert sections[0]["value"]["items"][0]["value"] == "tense"


def test_story_info_selects_exact_channels_and_rejects_unknown_ids(
    projected_story_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = projected_story_client

    filtered = client.get(
        "story/info",
        params={"channels": "ui-mystery"},
        headers=headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["sections"][0]["section_id"] == "world_state"

    unknown = client.get("story/info", params={"channels": "ui-map"}, headers=headers)
    assert unknown.status_code == 400
    assert "Unknown info channel" in unknown.json()["detail"]


def test_world_info_excludes_story_only_channel_advertisers(
    projected_story_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, _headers = projected_story_client

    discovery = client.get("world/story_demo/info")
    assert discovery.status_code == 200
    assert [channel["channel_id"] for channel in discovery.json()["channels"]] == [
        "ui-style-hints-html",
        "ui-branding",
    ]

    for channel_id in ("ui-style-hints-html", "ui-branding"):
        selected = client.get(
            "world/story_demo/info",
            params={"channels": channel_id},
        )
        assert selected.status_code == 200
        assert selected.json()["sections"][0]["section_id"] == channel_id

    story_only = client.get(
        "world/story_demo/info",
        params={"channels": "ui-mystery"},
    )
    assert story_only.status_code == 400
    assert "Unknown info channel" in story_only.json()["detail"]


@pytest.fixture()
def projected_story_client(
    tmp_path: Path,
    monkeypatch,
) -> Iterator[tuple[TestClient, dict[str, str]]]:
    world_label = _write_story_bundle(tmp_path, with_projector=True)
    monkeypatch.setattr("tangl.service.world_registry.get_world_dirs", lambda: [tmp_path])

    reset_service_state_for_testing()
    reset_service_manager_for_testing()
    World.clear_instances()
    secret = settings.client.secret
    user_id = uuid_for_secret(secret)
    service_manager = get_service_manager()
    user = User(uid=user_id)
    user.set_secret(secret)
    service_manager.persistence.save(user)

    client = TestClient(app, base_url="http://test/api/v2/")
    headers = {"X-API-Key": key_for_secret(secret)}
    try:
        create = client.post(
            "story/create",
            params={"world_id": world_label, "init_mode": "EAGER"},
            headers=headers,
        )
        assert create.status_code == 200

        yield client, headers
    finally:
        client.close()
        World.clear_instances()
        reset_service_manager_for_testing()
        reset_service_state_for_testing()
