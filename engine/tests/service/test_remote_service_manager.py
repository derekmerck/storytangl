"""Tests for the remote REST-backed service manager.

Organized by functionality:
- Transport/auth: request mapping and auth behavior
- Response hydration: runtime envelope and runtime-info decoding
- Bootstrap: local versus remote manager selection
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
import requests

from tangl.core import BaseFragment
from tangl.journal.fragments import BlockFragment, ChoiceFragment
from tangl.persistence import PersistenceManagerFactory
from tangl.presentation.projection import (
    KvListValue,
    ProjectedState,
    StageExtentValue,
    TableValue,
)
from tangl.service import (
    CommandEdgeQuery,
    DirectEdgeRequest,
    FindEdgeRequest,
)
from tangl.service.bootstrap import build_service_manager
from tangl.service.exceptions import AccessDeniedError, InvalidOperationError, ResourceNotFoundError, ServiceError
from tangl.service.response import PreflightReport
from tangl.service.remote_service_manager import RemoteServiceManager
from tangl.service.service_manager import ServiceManager
from pytest_helpers.service_routes import REMOTE_UNSUPPORTED, ROUTES


class StubResponse:
    """Minimal response stub for remote-manager tests."""

    def __init__(
        self,
        status_code: int,
        payload: object,
        *,
        reason: str = "OK",
        json_error: Exception | None = None,
    ) -> None:
        self.status_code = status_code
        self._payload = payload
        self.reason = reason
        self._json_error = json_error

    def json(self) -> object:
        if self._json_error is not None:
            raise self._json_error
        return self._payload


class RecordingSession:
    """Record outbound requests and replay queued responses."""

    def __init__(self, behaviors: list[StubResponse | Exception]) -> None:
        self.behaviors = list(behaviors)
        self.calls: list[dict[str, object]] = []

    def request(
        self,
        *,
        method: str,
        url: str,
        params: dict[str, object] | None = None,
        json: object | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> StubResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": params,
                "json": json,
                "headers": headers,
                "timeout": timeout,
            }
        )
        if not self.behaviors:
            raise AssertionError("Unexpected remote request")
        behavior = self.behaviors.pop(0)
        if isinstance(behavior, Exception):
            raise behavior
        return behavior


def _runtime_envelope_payload() -> dict[str, object]:
    edge_id = uuid4()
    return {
        "cursor_id": str(uuid4()),
        "step": 3,
        "fragments": [
            {
                "fragment_type": "block",
                "content": "Start",
                "choices": [
                    {
                        "fragment_type": "choice",
                        "edge_id": str(edge_id),
                        "text": "Continue",
                        "available": True,
                    }
                ],
            },
            {
                "fragment_type": "mystery",
                "foo": "bar",
            },
        ],
        "last_redirect": None,
        "redirect_trace": [],
        "ux_events": [
            {
                "event_id": str(uuid4()),
                "event_type": "edge_not_found",
                "message": "No available action matched.",
                "presentation": "inline",
                "replay": False,
                "severity": "warning",
                "details": {"command": "wave"},
            }
        ],
        "metadata": {
            "ledger_id": str(uuid4()),
            "world_id": "demo_world",
        },
    }


class TestRemoteTransportAndAuth:
    """Tests for request routing and auth semantics."""

    def test_public_preflight_is_remote_and_preserves_error_diagnostics(self, monkeypatch) -> None:
        payload = {"world_id": "remote-only", "status": "error", "diagnostics": [{
            "phase": "compile", "severity": "error", "code": "bad-script", "message": "bad",
        }]}
        session = RecordingSession([StubResponse(200, payload)])
        manager = RemoteServiceManager("https://example.test/api/v2", session=session)
        def forbidden(*_args, **_kwargs):
            raise AssertionError("local preflight or world lookup was called")
        monkeypatch.setattr(ServiceManager, "preflight_world", forbidden)
        monkeypatch.setattr("tangl.service.service_manager.WorldRegistry", forbidden)
        report = manager.preflight_world(world_id="remote-only")
        assert isinstance(report, PreflightReport)
        assert report.status == "error" and report.diagnostics[0].code == "bad-script"
        assert len(session.calls) == 1
        assert session.calls[0]["method"] == "GET"
        assert session.calls[0]["url"] == "https://example.test/api/v2/world/remote-only/preflight"
        assert session.calls[0]["headers"] is None

    @pytest.mark.parametrize("response,error", [
        (StubResponse(404, {"detail": "missing"}), ResourceNotFoundError),
        (StubResponse(200, {"world_id": "x", "status": "invalid"}), ServiceError),
    ])
    def test_preflight_uses_normal_transport_errors(self, response, error) -> None:
        manager = RemoteServiceManager("https://example.test", session=RecordingSession([response]))
        with pytest.raises(error):
            manager.preflight_world(world_id="x")

    def test_all_canonical_operations_have_matching_explicit_remote_implementations(self) -> None:
        canonical = ServiceManager.get_service_methods()
        remote = RemoteServiceManager.get_service_methods()
        assert {spec.operation_id for spec in canonical.values()} == set(ROUTES) | REMOTE_UNSUPPORTED
        assert len(canonical) == len(ROUTES) + len(REMOTE_UNSUPPORTED)
        assert set(canonical) == set(remote)
        for name, spec in canonical.items():
            assert name in RemoteServiceManager.__dict__
            assert remote[name] == spec

    def test_unsupported_operations_do_not_request_or_open_local_resources(self, monkeypatch) -> None:
        session = RecordingSession([])
        manager = RemoteServiceManager("https://example.test", session=session)
        def forbidden(*_args, **_kwargs):
            raise AssertionError("local resource operation was called")
        monkeypatch.setattr("tangl.service.service_manager.WorldRegistry", forbidden)
        calls = [
            lambda: manager.get_world_media(world_id="x", media="x"),
            lambda: manager.load_world(), lambda: manager.unload_world(world_id="x"),
            lambda: manager.reset_system(), lambda: manager.open_world("x"),
        ]
        for call in calls:
            with pytest.raises(InvalidOperationError):
                call()
        for context in (manager.open_user(uuid4()), manager.open_ledger(uuid4()),
                        manager.open_session(user_id=uuid4())):
            with pytest.raises(InvalidOperationError), context:
                pass
        assert session.calls == []

    def test_public_call_works_without_auth(self) -> None:
        session = RecordingSession(
            [
                StubResponse(
                    200,
                    [{"label": "demo", "title": "Demo", "author": "Tests"}],
                )
            ]
        )
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            session=session,
        )

        worlds = manager.list_worlds()

        assert [world.label for world in worlds] == ["demo"]
        assert session.calls[0]["url"] == "https://example.test/api/v2/system/worlds"
        assert session.calls[0]["headers"] is None
        assert session.calls[0]["params"] == {"render_profile": "raw"}

    def test_public_key_alias_uses_system_route_without_auth(self) -> None:
        session = RecordingSession([StubResponse(200, {"api_key": "key", "user_secret": "secret"})])
        manager = RemoteServiceManager("https://example.test/api/v2", api_key="bound", session=session)
        manager.get_key_for_secret(secret="secret")
        assert session.calls[0]["method"] == "GET"
        assert session.calls[0]["url"] == "https://example.test/api/v2/system/secret"
        assert session.calls[0]["headers"] is None
        assert session.calls[0]["params"] == {"secret": "secret", "render_profile": "raw"}

    def test_protected_call_without_auth_fails_before_request(self) -> None:
        session = RecordingSession([])
        manager = RemoteServiceManager("https://example.test/api/v2", session=session)

        with pytest.raises(AccessDeniedError, match="bound API key"):
            manager.create_story(user_id=uuid4(), world_id="demo_world")

        assert not session.calls

    def test_secret_derived_key_that_cannot_auth_maps_to_access_denied(self) -> None:
        session = RecordingSession(
            [
                StubResponse(200, {"api_key": "derived-key", "user_secret": "bad-secret"}),
                StubResponse(401, {"detail": "Invalid API key"}, reason="Unauthorized"),
            ]
        )
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            secret="bad-secret",
            session=session,
        )

        with pytest.raises(AccessDeniedError, match="Invalid API key"):
            manager.create_story(user_id=uuid4(), world_id="demo_world")

        assert session.calls[0]["url"] == "https://example.test/api/v2/system/secret"
        assert session.calls[1]["headers"] == {
            "X-API-Key": "derived-key",
            "api-key": "derived-key",
        }

    def test_bad_api_key_maps_to_access_denied(self) -> None:
        session = RecordingSession(
            [StubResponse(401, {"detail": "Invalid API key"}, reason="Unauthorized")]
        )
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bad-key",
            session=session,
        )

        with pytest.raises(AccessDeniedError, match="Invalid API key"):
            manager.get_story_update(user_id=uuid4())

        assert session.calls[0]["headers"] == {
            "X-API-Key": "bad-key",
            "api-key": "bad-key",
        }

    def test_create_user_refreshes_auth_and_supports_immediate_story_creation(self) -> None:
        user_id = uuid4()
        session = RecordingSession(
            [
                StubResponse(
                    200,
                    {
                        "api_key": "new-key",
                        "user_secret": "new-secret",
                    },
                ),
                StubResponse(
                    200,
                    {
                        "user_id": str(user_id),
                        "user_secret": "new-secret",
                        "created_dt": "2026-01-01T00:00:00",
                        "worlds_played": [],
                    },
                ),
                StubResponse(200, _runtime_envelope_payload()),
            ]
        )
        manager = RemoteServiceManager("https://example.test/api/v2", session=session)

        created = manager.create_user(secret="new-secret")
        envelope = manager.create_story(user_id=user_id, world_id="demo_world")

        assert created.details == {
            "user_id": str(user_id),
            "user_secret": "new-secret",
        }
        assert envelope.metadata["world_id"] == "demo_world"
        assert manager._bound_secret == "new-secret"
        assert session.calls[2]["url"] == "https://example.test/api/v2/story/create"
        assert manager._bound_api_key == "new-key"
        assert manager._bound_user_id == user_id
        assert session.calls[0]["params"] == {
            "secret": "new-secret",
            "render_profile": "raw",
        }
        assert session.calls[1]["headers"] == {
            "X-API-Key": "new-key",
            "api-key": "new-key",
        }
        assert session.calls[2]["headers"] == {
            "X-API-Key": "new-key",
            "api-key": "new-key",
        }

    def test_create_user_uses_server_generated_secret_and_binds_immediate_auth(self) -> None:
        user_id = uuid4()
        session = RecordingSession(
            [
                StubResponse(
                    200,
                    {
                        "api_key": "generated-key",
                        "user_secret": "server-codename",
                        "user_id": str(user_id),
                    },
                ),
                StubResponse(
                    200,
                    {
                        "user_id": str(user_id),
                        "user_secret": "server-codename",
                        "created_dt": "2026-01-01T00:00:00",
                        "worlds_played": [],
                    },
                ),
                StubResponse(200, _runtime_envelope_payload()),
            ]
        )
        manager = RemoteServiceManager("https://example.test/api/v2", session=session)

        created = manager.create_user()
        envelope = manager.create_story(user_id=user_id, world_id="demo_world")

        assert created.details == {
            "user_id": str(user_id),
            "user_secret": "server-codename",
        }
        assert envelope.metadata["world_id"] == "demo_world"
        assert manager._bound_secret == "server-codename"
        assert manager._bound_api_key == "generated-key"
        assert manager._bound_user_id == user_id
        assert session.calls[0]["params"] == {"render_profile": "raw"}
        assert session.calls[1]["headers"] == {
            "X-API-Key": "generated-key",
            "api-key": "generated-key",
        }
        assert session.calls[2]["headers"] == {
            "X-API-Key": "generated-key",
            "api-key": "generated-key",
        }

    def test_update_user_refreshes_auth_and_does_not_reuse_old_key(self) -> None:
        user_id = uuid4()
        session = RecordingSession(
            [
                StubResponse(
                    200,
                    {
                        "api_key": "new-key",
                        "user_secret": "new-secret",
                        "user_id": str(user_id),
                    },
                ),
                StubResponse(200, _runtime_envelope_payload()),
            ]
        )
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="old-key",
            session=session,
        )
        manager._bound_user_id = user_id

        updated = manager.update_user(user_id=user_id, secret="new-secret")
        manager.create_story(user_id=user_id, world_id="demo_world")

        assert updated.details == {
            "user_id": str(user_id),
            "api_key": "new-key",
        }
        assert session.calls[0]["method"] == "PUT"
        assert session.calls[0]["url"] == "https://example.test/api/v2/user/secret"
        assert session.calls[0]["headers"] == {
            "X-API-Key": "old-key",
            "api-key": "old-key",
        }
        assert session.calls[1]["headers"] == {
            "X-API-Key": "new-key",
            "api-key": "new-key",
        }

    def test_update_user_rejects_non_secret_updates(self) -> None:
        manager = RemoteServiceManager("https://example.test/api/v2", api_key="bound-key")
        manager._bound_user_id = uuid4()

        with pytest.raises(InvalidOperationError, match="does not support arguments"):
            manager.update_user(user_id=manager._bound_user_id, last_played_dt="2026-01-01")

    def test_resolve_choice_serializes_direct_and_find_edge_requests(self) -> None:
        user_id = uuid4()
        edge_id = uuid4()
        session = RecordingSession(
            [
                StubResponse(200, _runtime_envelope_payload()),
                StubResponse(200, _runtime_envelope_payload()),
            ]
        )
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bound-key",
            session=session,
        )
        manager._bound_user_id = user_id

        manager.resolve_choice(
            user_id=user_id,
            request=DirectEdgeRequest(edge_id=edge_id, payload={"quantity": 2}),
        )
        manager.resolve_choice(
            user_id=user_id,
            request=FindEdgeRequest(
                find_edge=CommandEdgeQuery(command="continue"), commit=False,
            ),
        )

        assert session.calls[0]["json"] == {
            "edge_id": str(edge_id),
            "payload": {"quantity": 2},
            "commit": True,
        }
        assert session.calls[1]["json"] == {
            "find_edge": {
                "kind": "command",
                "command": "continue",
            },
            "commit": False,
        }


class TestRemoteResponseHydration:
    """Tests for typed response decoding from REST payloads."""

    def test_story_update_decodes_runtime_envelope_and_fragments(self) -> None:
        user_id = uuid4()
        session = RecordingSession([StubResponse(200, _runtime_envelope_payload())])
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bound-key",
            session=session,
        )
        manager._bound_user_id = user_id

        envelope = manager.get_story_update(user_id=user_id, since_step=2, limit=5)

        assert isinstance(envelope.fragments[0], BlockFragment)
        assert isinstance(envelope.fragments[0].choices[0], ChoiceFragment)
        assert isinstance(envelope.fragments[1], BaseFragment)
        assert envelope.fragments[1].fragment_type == "mystery"
        assert envelope.fragments[1].content == {"fragment_type": "mystery", "foo": "bar"}
        assert envelope.ux_events[0].event_type == "edge_not_found"
        assert envelope.ux_events[0].presentation == "inline"
        assert envelope.ux_events[0].replay is False
        assert session.calls[0]["params"] == {
            "limit": 5,
            "since_step": 2,
            "render_profile": "raw",
        }

    def test_story_update_decodes_choice_payload_contracts(self) -> None:
        user_id = uuid4()
        payload = {
            "cursor_id": str(uuid4()),
            "step": 3,
            "fragments": [
                {
                    "fragment_type": "choice",
                    "edge_id": str(uuid4()),
                    "text": "Buy rations",
                    "available": False,
                    "unavailable_reason": "A valid permit is required.",
                    "blockers": [
                        {
                            "code": "needs_permit",
                            "message": "A valid permit is required.",
                            "refs": ["permit-status"],
                        }
                    ],
                    "accepts": {
                        "kind": "quantity",
                        "required": True,
                        "min": 1,
                        "max": 3,
                        "step": 1,
                        "unit": "ration",
                        "cost_previews": [
                            {
                                "ledger_key": "supplies",
                                "delta": -1,
                                "unit": "ration",
                            }
                        ],
                    },
                    "ui_hints": {
                        "hotkey": "b",
                        "source_kind": "market",
                        "contribution": "purchase",
                        "cost_previews": [
                            {
                                "ledger_key": "purse",
                                "delta": -2,
                                "unit": "coin",
                            }
                        ],
                    },
                }
            ],
            "metadata": {
                "grammar": {
                    "verbs": [
                        {
                            "verb": "buy",
                            "aliases": [],
                            "frames": ["Buy rations"],
                        }
                    ],
                    "nouns": [],
                    "examples": ["Buy rations"],
                }
            },
        }
        session = RecordingSession([StubResponse(200, payload)])
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bound-key",
            session=session,
        )
        manager._bound_user_id = user_id

        envelope = manager.get_story_update(user_id=user_id)

        choice = envelope.fragments[0]
        assert isinstance(choice, ChoiceFragment)
        assert choice.available is False
        assert choice.unavailable_reason == "A valid permit is required."
        assert choice.accepts is not None
        assert choice.accepts.kind == "quantity"
        assert choice.accepts.unit == "ration"
        assert choice.ui_hints is not None
        assert choice.ui_hints.hotkey == "b"
        assert choice.ui_hints.source_kind == "market"
        assert choice.ui_hints.cost_previews[0].ledger_key == "purse"
        assert choice.accepts.cost_previews[0].ledger_key == "supplies"
        assert choice.blockers is not None
        assert choice.blockers[0].code == "needs_permit"
        assert choice.blockers[0].refs == ["permit-status"]
        assert envelope.metadata["grammar"].verbs[0].verb == "buy"

    def test_story_info_decodes_projected_state_contracts(self) -> None:
        user_id = uuid4()
        payload = {
            "sections": [
                {
                    "section_id": "stats",
                    "title": "Stats",
                    "kind": "status",
                    "value": {
                        "value_type": "kv_list",
                        "items": [
                            {
                                "key": "Health",
                                "value": 9,
                                "max": 12,
                                "hint": "bar",
                            }
                        ],
                    },
                },
                {
                    "section_id": "matrix",
                    "title": "Matrix",
                    "kind": "map",
                    "value": {
                        "value_type": "table",
                        "columns": ["Room", "Seen"],
                        "rows": [["Hall", True]],
                    },
                },
            ],
        }
        session = RecordingSession([StubResponse(200, payload)])
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bound-key",
            session=session,
        )
        manager._bound_user_id = user_id

        state = manager.get_story_info(
            user_id=user_id,
            channels=["ui-sidebar", "ui-map", "ui-inventory"],
        )

        assert isinstance(state, ProjectedState)
        assert isinstance(state.sections[0].value, KvListValue)
        assert state.sections[0].value.items[0].key == "Health"
        assert state.sections[0].value.items[0].hint == "bar"
        assert isinstance(state.sections[1].value, TableValue)
        assert state.sections[1].value.rows == [["Hall", True]]
        assert session.calls[0]["url"] == "https://example.test/api/v2/story/info"
        assert session.calls[0]["params"] == {
            "channels": "ui-sidebar,ui-map,ui-inventory",
            "render_profile": "raw",
        }

    def test_world_info_decodes_stage_extent_contract(self) -> None:
        payload = {
            "sections": [
                {
                    "section_id": "ui-stage",
                    "title": "Stage extent",
                    "kind": "stage_extent",
                    "value": {
                        "value_type": "stage_extent",
                        "width": 640,
                        "height": 400,
                    },
                }
            ]
        }
        session = RecordingSession([StubResponse(200, payload)])
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            session=session,
        )

        state = manager.get_world_info(world_id="large-stage", channels=["ui-stage"])

        assert state.sections[0].value == StageExtentValue(width=640, height=400)
        assert session.calls[0]["method"] == "GET" and session.calls[0]["headers"] is None
        assert session.calls[0]["url"] == "https://example.test/api/v2/world/large-stage/info"
        assert session.calls[0]["params"] == {
            "channels": "ui-stage",
            "render_profile": "raw",
        }

    def test_unknown_fragment_payloads_survive_remote_decode(self) -> None:
        user_id = uuid4()
        payload = {
            "cursor_id": str(uuid4()),
            "step": 4,
            "fragments": [
                {
                    "fragment_type": "custom_card",
                    "card_id": "rust-map-card",
                    "content": "Rust map card",
                },
                {
                    "content": {"value": 6},
                },
                "raw-fragment",
            ],
            "metadata": {},
        }
        session = RecordingSession([StubResponse(200, payload)])
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bound-key",
            session=session,
        )
        manager._bound_user_id = user_id

        envelope = manager.get_story_update(user_id=user_id)

        assert len(envelope.fragments) == 3
        assert all(isinstance(fragment, BaseFragment) for fragment in envelope.fragments)
        assert envelope.fragments[0].fragment_type == "custom_card"
        assert envelope.fragments[0].content == {
            "fragment_type": "custom_card",
            "card_id": "rust-map-card",
            "content": "Rust map card",
        }
        assert envelope.fragments[1].fragment_type == "unknown"
        assert envelope.fragments[1].content == {"content": {"value": 6}}
        assert envelope.fragments[2].fragment_type == "unknown"
        assert envelope.fragments[2].content == "raw-fragment"

    def test_drop_story_reassembles_flattened_runtime_info_details(self) -> None:
        user_id = uuid4()
        session = RecordingSession(
            [
                StubResponse(
                    200,
                    {
                        "status": "ok",
                        "message": "Story dropped",
                        "archived": True,
                        "dropped_ledger_id": "ledger-123",
                        "persistence_deleted": False,
                    },
                )
            ]
        )
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bound-key",
            session=session,
        )
        manager._bound_user_id = user_id

        result = manager.drop_story(user_id=user_id, archive=True)

        assert result.status == "ok"
        assert result.details == {
            "archived": True,
            "dropped_ledger_id": "ledger-123",
            "persistence_deleted": False,
        }

    def test_invalid_known_fragment_payload_is_a_decode_error(self) -> None:
        user_id = uuid4()
        session = RecordingSession(
            [
                StubResponse(
                    200,
                    {
                        "cursor_id": str(uuid4()),
                        "step": 1,
                        "fragments": [{"fragment_type": "block", "choices": "not-a-list"}],
                        "metadata": {},
                    },
                )
            ]
        )
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bound-key",
            session=session,
        )
        manager._bound_user_id = user_id

        with pytest.raises(ServiceError, match="invalid block fragment payload"):
            manager.get_story_update(user_id=user_id)

    def test_transport_failure_maps_to_service_error(self) -> None:
        session = RecordingSession([requests.ConnectionError("offline")])
        manager = RemoteServiceManager(
            "https://example.test/api/v2",
            api_key="bound-key",
            session=session,
        )

        with pytest.raises(ServiceError, match="request failed"):
            manager.get_system_info()


class TestRemoteBootstrap:
    """Tests for manager selection in bootstrap."""

    def test_build_service_manager_returns_local_manager_by_default(self) -> None:
        persistence = PersistenceManagerFactory.native_in_mem()

        manager = build_service_manager(persistence)

        assert isinstance(manager, ServiceManager)
        assert not isinstance(manager, RemoteServiceManager)
        assert manager.persistence is persistence

    def test_build_service_manager_returns_remote_manager_when_requested(self) -> None:
        persistence = PersistenceManagerFactory.native_in_mem()

        manager = build_service_manager(
            persistence,
            backend="remote",
            api_url="https://example.test/api/v2",
            api_key="bound-key",
        )

        assert isinstance(manager, RemoteServiceManager)
        assert manager.persistence is persistence
