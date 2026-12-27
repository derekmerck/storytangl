from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

import cmd2
import pytest

from tangl.cli.controllers.story_controller import StoryController, _CachedChoice
from tangl.cli.rendering import PlainTerminalRenderer
from tangl.journal.fragments import ChoiceFragment, ContentFragment, PieceFragment, fragment_from_dto
from tangl.presentation.intent import Blocker, CostPreview, UIHints
from tangl.presentation.events import UxEvent
from tangl.presentation.projection import (
    BadgeListValue,
    InfoAffordance,
    KvListValue,
    ProjectedSection,
    ProjectedState,
)
from tangl.presentation.values import KvRow
from tangl.service.response import (
    DirectEdgeRequest,
    FindEdgeRequest,
    RuntimeEnvelope,
)


# This uses a test-app to focus on the StoryController


class RecordingCLI(cmd2.Cmd):
    def __init__(self) -> None:
        super().__init__(allow_cli_args=False, auto_load_commands=False)
        self.user_id = uuid4()
        self.ledger_id = uuid4()
        self.outputs: list[str] = []
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.edge_id = uuid4()
        self.terminal_renderer = PlainTerminalRenderer()
        self.story_controller = StoryController()
        self.register_command_set(self.story_controller)

    def poutput(self, message: object, *, end: str = "\n", **_: object) -> None:  # noqa: ARG002
        self.outputs.append(str(message))

    def emit_terminal(self, renderables: list[object]) -> None:
        self.terminal_renderer.emit(self, renderables)

    def set_ledger(self, ledger_id: UUID | None) -> None:  # type: ignore[override]
        self.ledger_id = ledger_id

    def call_service(self, method_name: str, /, **params: object) -> object:
        self.calls.append((method_name, params))
        if method_name in {"create_story", "get_story_update"}:
            return RuntimeEnvelope(
                metadata={"ledger_id": str(self.ledger_id)},
                fragments=[
                    ContentFragment(content="start"),
                    ChoiceFragment(
                        edge_id=self.edge_id,
                        text="Go",
                    ),
                ],
            )
        if method_name == "resolve_choice":
            return RuntimeEnvelope(
                metadata={"ledger_id": str(self.ledger_id)},
                fragments=[ContentFragment(content="moved")],
            )
        if method_name == "get_story_info":
            if not params.get("channels"):
                return ProjectedState(
                    channels=[InfoAffordance(channel_id="ui-sidebar", label="Status")]
                )
            return ProjectedState(
                sections=[
                    ProjectedSection(
                        section_id="session",
                        title="Session",
                        kind="stats",
                        value=KvListValue(
                            items=[
                                KvRow(key="Cursor", value="Dark Forest"),
                                KvRow(key="Step", value=0),
                            ]
                        ),
                    ),
                    ProjectedSection(
                        section_id="flags",
                        title="Flags",
                        kind="custom_metrics",
                        value=BadgeListValue(items=["torch_lit", "met_guide"]),
                    ),
                ]
            )
        if method_name == "drop_story":
            return {
                "status": "dropped",
                "dropped_ledger_id": str(self.ledger_id),
                "archived": bool(params.get("archive", False)),
                "persistence_deleted": not bool(params.get("archive", False)),
            }
        return {}


@pytest.fixture()
def story_controller() -> StoryController:
    cli = RecordingCLI()
    return cli.story_controller


def test_story_command_fetches_journal_and_choices(story_controller: StoryController) -> None:
    story_controller.do_story()
    cli = story_controller._cmd
    assert cli.calls[0][0] == "get_story_update"
    assert any("Choices:" in line for line in cli.outputs)


def test_do_command_resolves_choice(story_controller: StoryController) -> None:
    story_controller.do_story()
    story_controller.do_do("1")
    cli = story_controller._cmd
    resolve_calls = [call for call in cli.calls if call[0] == "resolve_choice"]
    assert resolve_calls
    _, params = resolve_calls[-1]
    assert params["request"] == DirectEdgeRequest(edge_id=cli.edge_id, payload={})


def test_command_text_submits_find_edge_request(story_controller: StoryController) -> None:
    story_controller.do_command("go north")
    cli = story_controller._cmd

    _, params = [call for call in cli.calls if call[0] == "resolve_choice"][-1]
    request = params["request"]

    assert isinstance(request, FindEdgeRequest)
    assert request.find_edge.command == "go north"


def test_cli_applies_runtime_envelope_dto_projection(
    story_controller: StoryController,
) -> None:
    cli = story_controller._cmd
    edge_id = uuid4()
    fragment_uid = uuid4()
    envelope = RuntimeEnvelope(
        metadata={"ledger_id": str(cli.ledger_id)},
        fragments=[
            ContentFragment(content="start", step=3),
            ChoiceFragment(
                uid=fragment_uid,
                edge_id=edge_id,
                text="Go north",
                step=3,
            ),
        ],
    )

    story_controller._apply_runtime_envelope(envelope)

    assert story_controller._current_story_update[0]["content"] == "start"
    assert "seq" not in story_controller._current_story_update[0]
    assert story_controller._current_story_update[0]["step"] == 3
    assert story_controller._current_story_update[1]["uid"] == str(fragment_uid)
    assert story_controller._current_choices[0].edge_id == edge_id
    assert story_controller._current_choices[0].label == "Go north"


def test_cli_preserves_choices_for_same_turn_guidance_envelope(
    story_controller: StoryController,
) -> None:
    cursor_id = uuid4()
    edge_id = uuid4()
    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            cursor_id=cursor_id,
            step=3,
            fragments=[
                ContentFragment(content="start"),
                ChoiceFragment(edge_id=edge_id, text="Go north"),
            ],
        )
    )

    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            cursor_id=cursor_id,
            step=3,
            fragments=[],
            ux_events=[
                UxEvent(
                    event_type="edge_not_found",
                    message="I couldn't match that command.",
                    severity="warning",
                )
            ],
        )
    )

    assert story_controller._current_story_update[0]["content"] == "start"
    assert story_controller._current_choices[0].edge_id == edge_id
    assert story_controller._current_ux_events[0]["event_type"] == "edge_not_found"


def test_cli_shows_locked_choices_with_reason(story_controller: StoryController) -> None:
    cli = story_controller._cmd
    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            fragments=[
                ChoiceFragment(
                    edge_id=uuid4(),
                    text="Open vault",
                    available=False,
                    unavailable_reason="Requires keycard",
                    blockers=[
                        Blocker(
                            code="needs_keycard",
                            message="The security keycard is required.",
                        )
                    ],
                ),
                ChoiceFragment(
                    edge_id=uuid4(),
                    text="Go north",
                    ui_hints=UIHints(
                        cost_previews=[
                            CostPreview(ledger_key="time", delta=-1, unit="minute"),
                        ]
                    ),
                ),
            ]
        )
    )

    cli.outputs.clear()
    story_controller._render_current_story_update()

    output = "\n".join(cli.outputs)
    # Positional: the vault is choice one and keeps its number out of
    # circulation, so "Go north" is two rather than sliding up to one.
    assert "2. Go north [cost: time -1 minute]" in output
    assert (
        "x) Open vault [locked: Requires keycard] "
        "[blockers: The security keycard is required.]"
        in output
    )


def test_typing_a_refused_number_refuses_it(
    story_controller: StoryController,
) -> None:
    """The number beside a refused row belongs to that row.

    Numbering only the live choices meant this number named whichever live
    choice happened to be first, so a reader aiming at the vault silently went
    north instead.
    """

    cli = story_controller._cmd
    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            fragments=[
                ChoiceFragment(
                    edge_id=uuid4(),
                    text="Open vault",
                    available=False,
                    unavailable_reason="needs_keycard",
                    blockers=[
                        Blocker(
                            code="needs_keycard",
                            message="The security keycard is required.",
                        )
                    ],
                ),
                ChoiceFragment(edge_id=uuid4(), text="Go north"),
            ]
        )
    )

    cli.outputs.clear()
    story_controller.do_do("1")

    output = "\n".join(cli.outputs)
    assert "1 is not available: The security keycard is required." in output
    # Nothing was committed on the reader's behalf.
    assert not [name for name, _payload in cli.calls if name == "resolve_choice"]


def test_cli_combines_action_and_input_cost_previews(
    story_controller: StoryController,
) -> None:
    cli = story_controller._cmd
    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            fragments=[
                ChoiceFragment(
                    edge_id=cli.edge_id,
                    text="Buy rations",
                    accepts={
                        "kind": "quantity",
                        "min": 1,
                        "max": 3,
                        "cost_previews": [
                            {"ledger_key": "supplies", "delta": 1, "unit": "ration"},
                        ],
                    },
                    ui_hints={
                        "cost_previews": [
                            {"ledger_key": "purse", "delta": -2, "unit": "coin"},
                        ],
                    },
                )
            ]
        )
    )

    cli.outputs.clear()
    story_controller._render_current_story_update()

    assert (
        "1. Buy rations <quantity 1-3> "
        "[cost: purse -2 coin; supplies +1 ration]"
    ) in "\n".join(cli.outputs)


def test_do_command_submits_quantity_payload(story_controller: StoryController) -> None:
    cli = story_controller._cmd
    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            fragments=[
                ChoiceFragment(
                    edge_id=cli.edge_id,
                    text="Take tokens",
                    accepts={"kind": "quantity", "min": 1, "max": 3},
                )
            ]
        )
    )

    story_controller.do_do("1 2")

    _, params = [call for call in cli.calls if call[0] == "resolve_choice"][-1]
    assert params["request"].payload == {"quantity": 2}


def test_do_command_submits_piece_payload(story_controller: StoryController) -> None:
    cli = story_controller._cmd
    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            fragments=[
                PieceFragment(
                    piece_id="permit-7",
                    piece_kind="document",
                    content="Gate permit",
                ),
                ChoiceFragment(
                    edge_id=cli.edge_id,
                    text="Inspect a document",
                    accepts={"kind": "pieces", "min": 1, "max": 1},
                ),
            ]
        )
    )

    story_controller.do_do("1 permit-7")

    _, params = [call for call in cli.calls if call[0] == "resolve_choice"][-1]
    assert params["request"].payload == {"piece_ids": ["permit-7"]}


def test_do_command_rejects_invalid_quantity(story_controller: StoryController) -> None:
    cli = story_controller._cmd
    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            fragments=[
                ChoiceFragment(
                    edge_id=cli.edge_id,
                    text="Take tokens",
                    accepts={"kind": "quantity", "min": 1, "max": 3},
                )
            ]
        )
    )
    calls_before = len(cli.calls)

    story_controller.do_do("1 4")

    assert len(cli.calls) == calls_before
    assert cli.outputs[-1] == "Quantity must be at most 3."


def test_do_command_accepts_explicit_compose_payload(
    story_controller: StoryController,
) -> None:
    cli = story_controller._cmd
    story_controller._apply_runtime_envelope(
        RuntimeEnvelope(
            fragments=[
                ChoiceFragment(
                    edge_id=cli.edge_id,
                    text="Give coins",
                    accepts={
                        "kind": "compose",
                        "parts": [
                            {
                                "role": "amount",
                                "accepts": {"kind": "quantity", "min": 1},
                            }
                        ],
                    },
                )
            ]
        )
    )

    story_controller.do_do("""1 --payload '{"parts":{"amount":{"quantity":2}}}'""")

    _, params = [call for call in cli.calls if call[0] == "resolve_choice"][-1]
    assert params["request"].payload == {"parts": {"amount": {"quantity": 2}}}


@pytest.fixture
def portable_cli(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], RecordingCLI]:
    """Return a real controller with a recording Service boundary for fixture envelopes."""
    def load(name: str) -> RecordingCLI:
        directory = Path(__file__).resolve().parents[3] / "engine/contrib/conformance/fixtures"
        wire = json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
        cli = RecordingCLI()
        envelope = RuntimeEnvelope(
            cursor_id=UUID(wire["cursor_id"]), step=wire["step"],
            fragments=[fragment_from_dto(fragment) for fragment in wire["fragments"]],
            ux_events=wire.get("ux_events", []), metadata=wire.get("metadata", {}),
        )
        original = cli.call_service

        def call_service(method_name: str, /, **params: object) -> object:
            if method_name == "get_story_update":
                cli.calls.append((method_name, params))
                return envelope
            return original(method_name, **params)

        monkeypatch.setattr(cli, "call_service", call_service)
        cli.story_controller.do_story()
        return cli
    return load


def test_portable_crossroads_visible_and_refused_pick(portable_cli: Callable[[str], RecordingCLI]) -> None:
    cli = portable_cli("crossroads_inn")
    output = "\n".join(cli.outputs)
    prose = "Rain drums on the thatch. Inside the Crossroads Inn the air is smoke and peat."
    spoken = "STRANGER (low, confidential): They say you're headed north."
    assert output.count(prose) == output.count(spoken) == 1
    assert output.index(prose) < output.index(spoken) < output.index("Choices:")
    assert all(text in output for text in ("time: late evening", "coin: 63 s", "weather: rain"))
    assert "1. Pay the forty silver." in output
    assert "x) Lift the map while he drinks." in output
    assert "Sleight of Hand 1, need 2." in output
    assert [(c.edge_id, c.available) for c in cli.story_controller._current_choices] == [
        (UUID("00000000-0000-4000-8000-000000001108"), True),
        (UUID("00000000-0000-4000-8000-000000001109"), False),
    ]
    cli.story_controller.do_story()
    assert not [call for call in cli.calls if call[0] == "resolve_choice"]
    cli.story_controller.do_do("2")
    assert "Sleight of Hand 1, need 2." in cli.outputs[-1]
    assert not [call for call in cli.calls if call[0] == "resolve_choice"]
    cli.story_controller.do_do("1")
    request = [params["request"] for name, params in cli.calls if name == "resolve_choice"]
    assert request == [DirectEdgeRequest(
        edge_id=UUID("00000000-0000-4000-8000-000000001108"), payload={}, as_of=47,
    )], "the pick echoes the step of the page it answers"


def test_pick_sends_back_its_offered_payload_for_frame_to_merge(
    story_controller: StoryController,
) -> None:
    cli = story_controller._cmd
    fragment = fragment_from_dto({
        "fragment_type": "choice", "edge_id": str(cli.edge_id), "text": "Choose",
        "accepts": {"kind": "pick"}, "payload": {"verdict": "pass"},
    })
    story_controller._apply_runtime_envelope(RuntimeEnvelope(fragments=[fragment]))
    story_controller.do_do("1")
    request = [params["request"] for name, params in cli.calls if name == "resolve_choice"]
    assert request == [DirectEdgeRequest(edge_id=cli.edge_id, payload={"verdict": "pass"})]


def test_portable_credentials_document_selection(portable_cli: Callable[[str], RecordingCLI]) -> None:
    cli = portable_cli("credentials_shift")
    output = "\n".join(cli.outputs)
    prose = "You unfold the work permit. The seal is sound, but the date stamp shows expiry months past."
    assert output.count(prose) == 1
    assert (output.index("[Credentials packet]") < output.index("[0:passport]")
            < output.index("[0:work permit]"))
    assert "[candidate-0] Bek Tarsus" in output
    assert "The permit's issue stamp has expired." in output
    assert "An expired permit does not satisfy the work rule." in output
    labels = ["Inspect a document.", "Choose pass.", "Choose deny.",
              "Request reissue of work permit.", "Verify identity.", "Request search."]
    assert [c.label for c in cli.story_controller._current_choices] == labels
    assert [str(c.edge_id) for c in cli.story_controller._current_choices] == [
        f"00000000-0000-4000-8000-0000000006e{i}" for i in range(6)
    ]
    assert "Inspect a document. <piece ids: 1>" in output
    assert "0:work permit" in output
    cli.story_controller.do_do('1 "0:work permit"')
    request = [params["request"] for name, params in cli.calls if name == "resolve_choice"]
    assert request == [DirectEdgeRequest(
        edge_id=UUID("00000000-0000-4000-8000-0000000006e0"),
        payload={"piece_ids": ["0:work permit"]}, as_of=4,
    )]


def test_portable_quantity_validation_and_submission(portable_cli: Callable[[str], RecordingCLI]) -> None:
    cli = portable_cli("quantity_payload")
    output = "\n".join(cli.outputs)
    assert "The quartermaster taps the crate." in output
    assert "wallet: 7 coin" in output and "rations: 0" in output
    assert "Buy rations. <quantity 1-3 ration>" in output
    for command, message in (("1 4", "Quantity must be at most 3."),
                             ("1 nope", "Quantity must be an integer.")):
        cli.story_controller.do_do(command)
        assert cli.outputs[-1] == message
        assert not [call for call in cli.calls if call[0] == "resolve_choice"]
    cli.story_controller.do_do("1 2")
    request = [params["request"] for name, params in cli.calls if name == "resolve_choice"]
    assert request == [DirectEdgeRequest(
        edge_id=UUID("00000000-0000-4000-8000-000000001404"), payload={"quantity": 2}, as_of=50,
    )]


def test_portable_compose_requires_and_forwards_explicit_payload(
    portable_cli: Callable[[str], RecordingCLI],
) -> None:
    cli = portable_cli("compose_payload")
    output = "\n".join(cli.outputs)
    assert "The guard waits by the gate, palm open." in output
    assert "[People nearby]" in output and "[guard] gate guard" in output
    assert "Give coins. <compose: --payload JSON>" in output
    cli.story_controller.do_do("1")
    assert "compose input requires an explicit JSON object via --payload." in cli.outputs[-1]
    assert not [call for call in cli.calls if call[0] == "resolve_choice"]
    cli.story_controller.do_do(
        '''1 --payload '{"parts":{"amount":{"quantity":2},"target":{"piece_ids":["guard"]}}}' '''
    )
    request = [params["request"] for name, params in cli.calls if name == "resolve_choice"]
    assert request == [DirectEdgeRequest(
        edge_id=UUID("00000000-0000-4000-8000-000000001805"),
        payload={"parts": {"amount": {"quantity": 2}, "target": {"piece_ids": ["guard"]}}},
        as_of=81,
    )]


def test_drop_story_invokes_service_and_clears_context(story_controller: StoryController) -> None:
    cli = story_controller._cmd
    story_controller.do_story()
    cli.outputs.clear()

    story_controller.do_drop_story("--archive")

    drop_calls = [call for call in cli.calls if call[0] == "drop_story"]
    assert drop_calls
    _, params = drop_calls[-1]
    assert params["archive"] is True
    assert cli.ledger_id is None
    assert not story_controller._current_story_update
    assert not story_controller._current_choices
    assert not story_controller._current_ux_events
    assert not story_controller._current_metadata
    assert story_controller._current_cursor_id is None
    assert story_controller._current_step is None
    assert cli.outputs[0] == "Story dropped."
    assert cli.outputs[1].startswith("Dropped ledger:")
    assert cli.outputs[2] == "Archived: True"
    assert cli.outputs[3] == "Persistence deleted: False"


def test_status_renders_projected_sections_generically(story_controller: StoryController) -> None:
    cli = story_controller._cmd
    cli.outputs.clear()

    story_controller.do_status()

    output = "\n".join(cli.outputs)
    assert "Session:" in output
    assert "Cursor: Dark Forest" in output
    assert "Flags:" in output
    assert "torch_lit, met_guide" in output


def test_status_uses_projected_state_dto(
    story_controller: StoryController,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli = story_controller._cmd
    state = ProjectedState(
        sections=[
            ProjectedSection(
                section_id="session",
                title="Session",
                kind="stats",
                value=KvListValue(items=[KvRow(key="Step", value=4)]),
            )
        ]
    )
    monkeypatch.setattr(
        cli,
        "call_service",
        lambda *_args, **kwargs: (
            state
            if kwargs.get("channels")
            else ProjectedState(
                channels=[InfoAffordance(channel_id="ui-sidebar", label="Status")]
            )
        ),
    )
    cli.outputs.clear()

    story_controller.do_status()

    output = "\n".join(cli.outputs)
    assert "Session:" in output
    assert "Step: 4" in output


def test_status_reports_unknown_channel_before_backend_selection(
    story_controller: StoryController,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli = story_controller._cmd
    selected_requests: list[list[str]] = []

    def get_story_info(*_args: object, **kwargs: object) -> ProjectedState:
        channels = kwargs.get("channels")
        if isinstance(channels, list):
            selected_requests.append(channels)
            raise AssertionError("unknown channels must not reach the backend")
        return ProjectedState(
            channels=[InfoAffordance(channel_id="ui-sidebar", label="Status")]
        )

    monkeypatch.setattr(cli, "call_service", get_story_info)
    cli.outputs.clear()

    story_controller.do_status("missing")

    assert cli.outputs == ["Unknown info channel(s): missing"]
    assert selected_requests == []


def test_a_pick_choice_sends_back_the_payload_it_was_offered_with() -> None:
    # A shared page offers one Action for many subjects and names the subject in
    # the offered payload; the server refuses a choice sent for another one.
    from uuid import uuid4

    from tangl.cli.controllers.story_controller import StoryController, _CachedChoice

    def choice(payload):
        return _CachedChoice(edge_id=uuid4(), label="Set to modest", available=True,
                             unavailable_reason=None, accepts=None, blockers=(),
                             cost_previews=(), payload=payload)

    subject = {"active_nation": "angola", "active_policy": "economic_aid"}
    assert StoryController._choice_payload(choice(subject), [], None) == subject
    assert StoryController._choice_payload(choice(None), [], None) == {}


def test_adjust_takes_the_level_typed_and_asks_when_it_could_be_two() -> None:
    cli = RecordingCLI()
    knob = {"key": "lamp", "text": "Lamp", "value": "auto", "levels": [
        {"value": "auto", "text": "Auto"}, {"value": "AUTO", "text": "AUTO"},
        {"value": "off", "text": "Off"}]}
    choice = _CachedChoice(
        edge_id=cli.edge_id, label="Set it", available=True, unavailable_reason=None,
        accepts={"kind": "settings", "knobs": [knob]}, blockers=(), cost_previews=())
    cli.story_controller._current_choices = [choice]

    cli.onecmd("adjust a AUTO")
    assert choice.changes == {"lamp": "AUTO"}
    cli.onecmd("adjust a OFF")
    assert choice.changes == {"lamp": "off"}
    cli.onecmd("adjust a aUTO")
    assert choice.changes == {"lamp": "off"}
    assert cli.outputs[-1] == "'aUTO' could mean: Auto, AUTO."
