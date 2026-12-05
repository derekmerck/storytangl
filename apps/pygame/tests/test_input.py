"""Event-loop tests: real events through `main()`, asserting what got committed.

These drive the loop rather than probing the renderer. Events are queued before
`main()` runs, so the loop drains them in order and the trailing QUIT ends it.
"""

from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

pygame = pytest.importorskip("pygame", reason="pygame-ce is an optional client runtime")

from tangl.pygame_client import __main__ as client  # noqa: E402
from tangl.pygame_client.bridge import PygameSessionBridge  # noqa: E402
from tangl.presentation.projection import BrandingValue  # noqa: E402
from tangl.presentation.intent import (  # noqa: E402
    PieceConstraints,
    PiecesAccepts,
    QuantityAccepts,
)
from tangl.pygame_client.models import (  # noqa: E402
    CancelSelection,
    Choice,
    Line,
    PendingSelection,
    Piece,
    PickPiece,
    ScrollText,
    StageImage,
    Turn,
    Zone,
)
from tangl.service import JsonValue, RuntimeEnvelope  # noqa: E402

WORLD = "repartee_loop"


@pytest.fixture(autouse=True, params=[False, True], ids=["no-status", "empty-status"])
def status_shell(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> bool:
    """Exercise the event loop with absent and advertised-but-empty rows."""
    monkeypatch.setattr(PygameSessionBridge, "status_available", property(lambda self: request.param))
    return request.param


@pytest.fixture
def committed(monkeypatch: pytest.MonkeyPatch) -> list[tuple[UUID, JsonValue | None]]:
    """Record every choice the loop commits, without changing behaviour."""

    seen: list[tuple[UUID, JsonValue | None]] = []

    def _record(
        _self: PygameSessionBridge,
        edge_id: UUID,
        payload: JsonValue | None = None,
    ) -> RuntimeEnvelope:
        # The frame is frozen to synthetic choices, so these edges are not in
        # the ledger. What is under test is the loop's dispatch, not traversal.
        seen.append((edge_id, payload))
        return RuntimeEnvelope()

    monkeypatch.setattr(PygameSessionBridge, "choose", _record)
    return seen


@pytest.fixture
def gated(monkeypatch: pytest.MonkeyPatch) -> list[Choice]:
    """Freeze the frame to one unavailable choice followed by an available one."""

    choices = [
        Choice(edge_id=uuid4(), text="Locked", available=False, unavailable_reason="not yet"),
        Choice(edge_id=uuid4(), text="Open"),
    ]
    frame = Turn(step=1, lines=[Line(text="hub")], choices=choices)
    monkeypatch.setattr(client, "_merge", lambda _turns: frame)
    monkeypatch.setattr(client, "_turns", lambda _bridge, _envelope: [frame])
    return choices


def _key(code: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, {"key": code, "mod": 0, "unicode": ""})


def _click(position: tuple[int, int]) -> list[pygame.event.Event]:
    return [
        pygame.event.Event(kind, button=1, pos=position)
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)
    ]


def _run(events: list[pygame.event.Event]) -> None:
    pygame.init()
    for event in [*events, pygame.event.Event(pygame.QUIT)]:
        pygame.event.post(event)
    client.main(["--world", WORLD])


def test_number_key_uses_displayed_numbering(
    gated: list[Choice], committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """Key 2 commits the second *displayed* choice, not the second available one."""

    _run([_key(pygame.K_2)])

    assert [edge for edge, _payload in committed] == [gated[1].edge_id]


def test_number_key_on_an_unavailable_choice_commits_nothing(
    gated: list[Choice], committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    _run([_key(pygame.K_1)])

    assert committed == []


def test_quit_event_ends_the_loop(
    gated: list[Choice], committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """A bare QUIT returns from main() without committing anything."""

    _run([])

    assert committed == []


@pytest.mark.parametrize("logo_kind", ["valid", "absent", "missing", "unreadable"])
def test_initial_icon_is_installed_before_the_window_opens(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, logo_kind: str,
) -> None:
    """Exercise normal startup without a display to hide load-order errors."""

    pygame.quit()
    logo = tmp_path / "logo.png"
    if logo_kind == "valid":
        image = pygame.Surface((40, 20), pygame.SRCALPHA)
        image.fill((200, 30, 60, 255))
        pygame.image.save(image, str(logo))
    elif logo_kind == "unreadable":
        logo.write_text("not image bytes", encoding="utf-8")
    source = None if logo_kind == "absent" else str(logo)
    start = PygameSessionBridge.start

    def start_with_logo(self: PygameSessionBridge, world_id: str) -> RuntimeEnvelope:
        envelope = start(self, world_id)
        self.logo_source = source
        return envelope

    events: list[tuple[str, tuple[int, int]]] = []
    set_icon = pygame.display.set_icon
    set_mode = pygame.display.set_mode

    def record_icon(surface: pygame.Surface) -> None:
        events.append(("icon", surface.get_size()))
        set_icon(surface)

    def record_window(size: tuple[int, int]) -> pygame.Surface:
        events.append(("window", size))
        return set_mode(size)

    monkeypatch.setattr(PygameSessionBridge, "start", start_with_logo)
    monkeypatch.setattr(pygame.display, "set_icon", record_icon)
    monkeypatch.setattr(pygame.display, "set_mode", record_window)

    assert client.main(["--world", WORLD, "--screenshot", str(tmp_path / "frame.png")]) == 0

    expected_size = (40, 20) if logo_kind == "valid" else (64, 64)
    assert events[0] == ("icon", expected_size)
    assert events[1][0] == "window"
    assert [event for event in events if event[0] == "icon"] == [("icon", expected_size)]


@pytest.mark.parametrize("name", ["An Authored Title", "", None])
def test_window_title_uses_branding_and_stays_clear_of_audio_controls(
    monkeypatch: pytest.MonkeyPatch, name: str | None,
    gated: list[Choice], committed: list[tuple[UUID, JsonValue | None]],
) -> None:
    start = PygameSessionBridge.start

    def start_with_branding(self: PygameSessionBridge, world_id: str) -> RuntimeEnvelope:
        envelope = start(self, world_id)
        self.branding = BrandingValue(name=name) if name is not None else None
        return envelope

    captions: list[str] = []
    monkeypatch.setattr(PygameSessionBridge, "start", start_with_branding)
    monkeypatch.setattr(pygame.display, "set_caption", captions.append)
    _run([
        pygame.event.Event(pygame.KEYDOWN, key=key, mod=pygame.KMOD_CTRL, unicode="")
        for key in (pygame.K_m, pygame.K_RIGHTBRACKET, pygame.K_LEFTBRACKET)
    ] + [_key(pygame.K_2)])

    assert captions == [name or WORLD, name or WORLD]
    assert [edge for edge, _payload in committed] == [gated[1].edge_id]


def test_window_title_uses_the_real_world_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    captions: list[str] = []
    monkeypatch.setattr(pygame.display, "set_caption", captions.append)

    _run([])

    assert captions == ["Marmoset Island"]


def test_mouse_click_commits_the_choice_under_the_cursor(
    gated: list[Choice], committed: list[tuple[UUID, JsonValue | None]], status_shell: bool,
) -> None:
    pygame.init()
    from tangl.pygame_client.stage import Stage

    stage = Stage(chrome=status_shell)
    stage.draw(Turn(step=1, choices=gated))
    rect, action = stage.hitboxes[0]
    position = stage.window_point(rect.center)
    pygame.quit()

    _run(_click(position))

    assert [edge for edge, _payload in committed] == [action.edge_id]
    assert action.edge_id == gated[1].edge_id, "only the available choice is clickable"


@pytest.mark.parametrize("ending", ["release-only", "press-only", "drag-off", "focus-loss"])
def test_mouse_needs_a_matching_press_and_release(
    gated, committed, monkeypatch, ending,
) -> None:
    def events(stage):
        rect, _ = stage.hitboxes[0]
        point = stage.window_point(rect.center)
        down, up = _click(point)
        off = stage.window_point((stage.logical_size[0] - 1, stage.logical_size[1] - 1))
        sequences = {
            "release-only": [up],
            "press-only": [down],
            "drag-off": [down, pygame.event.Event(pygame.MOUSEMOTION, pos=off),
                         pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=off)],
            "focus-loss": [down, pygame.event.Event(pygame.WINDOWFOCUSLOST), up],
        }
        return [*sequences[ending], pygame.event.Event(pygame.QUIT)]

    monkeypatch.setattr(client, "_next_events", events)
    client.main(["--world", WORLD])
    assert committed == []


def test_scroll_keys_move_the_view_without_committing(
    monkeypatch: pytest.MonkeyPatch,
    committed: list[tuple[UUID, JsonValue | None]],
) -> None:
    """Arrows scroll prose. They must move the view and commit nothing."""

    frame = Turn(
        step=1,
        lines=[Line(text=f"line {index}") for index in range(60)],
        choices=[Choice(edge_id=uuid4(), text="continue")],
    )
    monkeypatch.setattr(client, "_merge", lambda _turns: frame)
    monkeypatch.setattr(client, "_turns", lambda _bridge, _envelope: [frame])

    seen: list[int] = []
    from tangl.pygame_client.stage import Stage

    original = Stage.scroll_by

    def _record(self, delta: int) -> None:
        original(self, delta)
        seen.append(self.scroll)

    monkeypatch.setattr(Stage, "scroll_by", _record)
    _run([_key(pygame.K_UP), _key(pygame.K_UP), _key(pygame.K_PAGEDOWN)])

    assert seen, "scroll keys never reached the loop"
    assert seen[0] < seen[-1] or len(set(seen)) > 1, "the view never moved"
    assert committed == []


@pytest.mark.parametrize("size", [(320, 200), (640, 400)])
def test_viewport_events_are_independent_and_never_commit(
    monkeypatch: pytest.MonkeyPatch,
    committed: list[tuple[UUID, JsonValue | None]],
    size: tuple[int, int],
) -> None:
    from tangl.pygame_client.stage import Stage

    frame = Turn(
        step=1,
        lines=[Line(text=f"row {index}") for index in range(112)],
        choices=[Choice(edge_id=uuid4(), text=f"choice {index}") for index in range(45)],
    )
    monkeypatch.setattr(client, "_merge", lambda _: frame)
    monkeypatch.setattr(PygameSessionBridge, "stage_extent", lambda *_: size)
    seen = []
    original = Stage.scroll_text

    def record(stage, action):
        before = (stage.scroll, stage.choice_scroll)
        original(stage, action)
        seen.append((action, before, (stage.scroll, stage.choice_scroll),
                     stage.prose_capacity, stage.choice_capacity))

    monkeypatch.setattr(Stage, "scroll_text", record)
    batches = iter(["line", "page", "shift-line", "shift-page", "wheel", "prose-click", "choice-click", "quit"])

    def events(stage):
        kind = next(batches)
        if kind == "quit":
            return [pygame.event.Event(pygame.QUIT)]
        if kind == "wheel":
            point = stage.window_point(stage.choice_rect.center)
            monkeypatch.setattr(pygame.mouse, "get_pos", lambda: point)
            return [pygame.event.Event(pygame.MOUSEWHEEL, {"y": -1})]
        if kind.endswith("click"):
            region = "prose" if kind == "prose-click" else "choices"
            box = next(box for box, action in stage.hitboxes
                       if isinstance(action, ScrollText) and action.region == region and action.delta == 1)
            point = stage.window_point(box.center)
            return _click(point)
        return [pygame.event.Event(pygame.KEYDOWN, {
            "key": pygame.K_PAGEDOWN if "page" in kind else pygame.K_DOWN,
            "mod": pygame.KMOD_SHIFT if kind.startswith("shift") else 0,
            "unicode": "",
        })]

    monkeypatch.setattr(client, "_next_events", events)
    client.main(["--world", WORLD])
    assert len(seen) == 7
    for action, before, after, prose_capacity, choice_capacity in seen:
        target = 0 if action.region == "prose" else 1
        capacity = prose_capacity if target == 0 else choice_capacity
        assert after[target] == before[target] + (capacity if action.page else 1)
        assert after[1 - target] == before[1 - target]
    assert committed == []


@pytest.mark.parametrize("letter", ["a", "A", "Z", "x", "X"])
def test_global_letter_shortcuts_keep_case_even_off_page(
    monkeypatch: pytest.MonkeyPatch,
    committed: list[tuple[UUID, JsonValue | None]],
    letter: str,
) -> None:
    from tangl.pygame_client.stage import position_for_key

    choices = [Choice(edge_id=uuid4(), text=f"Choice {i}") for i in range(65)]
    frame = Turn(step=1, choices=choices)
    monkeypatch.setattr(client, "_merge", lambda _: frame)
    _run([pygame.event.Event(pygame.KEYDOWN, {
        "key": ord(letter.lower()), "unicode": letter,
        "mod": pygame.KMOD_SHIFT if letter.isupper() else 0,
    })])
    position = position_for_key(letter)
    assert committed == ([] if position is None else [(choices[position - 1].edge_id, {})])


@pytest.mark.parametrize("blocked", ["unavailable", "unsupported"])
def test_uppercase_shortcut_does_not_bypass_refusal(
    monkeypatch: pytest.MonkeyPatch,
    committed: list[tuple[UUID, JsonValue | None]],
    blocked: str,
) -> None:
    choices = [Choice(edge_id=uuid4(), text=f"Choice {i}") for i in range(34)]
    choices.append(Choice(
        edge_id=uuid4(), text="Refused uppercase action",
        available=blocked != "unavailable",
        accepts=QuantityAccepts() if blocked == "unsupported" else None,
    ))
    monkeypatch.setattr(client, "_merge", lambda _: Turn(step=1, choices=choices))
    _run([pygame.event.Event(pygame.KEYDOWN, {
        "key": pygame.K_a, "unicode": "A", "mod": pygame.KMOD_SHIFT,
    })])
    assert committed == []


# ── typed accepts through the loop ───────────────────────────────────────────


ZONE = uuid4()


@pytest.fixture
def packet(monkeypatch: pytest.MonkeyPatch) -> Choice:
    """Freeze the frame to one `pieces` choice over a two-document packet."""

    choice = Choice(
        edge_id=uuid4(),
        text="Inspect a document",
        accepts=PiecesAccepts(
            min=1, max=1, constraints=PieceConstraints(target_zone_ref=str(ZONE))
        ),
    )
    frame = Turn(
        step=1,
        lines=[Line(text="Tomas Vey steps forward.")],
        choices=[choice],
        zones=[Zone(uid=ZONE, role="packet")],
        pieces=[
            Piece(piece_id="0:passport", kind="id_card", text="crisp", zone_ref=ZONE),
            Piece(piece_id="0:permit", kind="permit", text="unsealed", zone_ref=ZONE),
        ],
    )
    monkeypatch.setattr(client, "_merge", lambda _turns: frame)
    monkeypatch.setattr(client, "_turns", lambda _bridge, _envelope: [frame])
    return choice


def test_a_pieces_choice_needs_two_keys_and_commits_the_piece_payload(
    packet: Choice, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """The first key opens the selection; the second names the piece.

    One key alone must not commit -- that is the whole difference between a
    `pick` and a typed choice.
    """

    _run([_key(pygame.K_1)])
    assert committed == [], "opening a selection commits nothing"

    committed.clear()
    _run([_key(pygame.K_1), _key(pygame.K_2)])

    assert committed == [(packet.edge_id, {"piece_ids": ["0:permit"]})]


def test_the_selection_list_is_numbered_independently_of_the_choices(
    packet: Choice, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    _run([_key(pygame.K_1), _key(pygame.K_1)])

    assert committed == [(packet.edge_id, {"piece_ids": ["0:passport"]})]


def test_escape_leaves_a_selection_without_leaving_the_game(
    packet: Choice, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """Escape cancels the selection, then the choice is selectable again."""

    _run([_key(pygame.K_1), _key(pygame.K_ESCAPE), _key(pygame.K_1), _key(pygame.K_2)])

    assert committed == [(packet.edge_id, {"piece_ids": ["0:permit"]})]


def test_zero_cancels_a_selection(
    packet: Choice, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    _run([_key(pygame.K_1), _key(pygame.K_0)])

    assert committed == []


def test_a_click_on_a_piece_commits_what_its_number_commits(
    packet: Choice, committed: list[tuple[UUID, JsonValue | None]], status_shell: bool,
) -> None:
    """Input Parity: the hitbox and the key produce the same payload."""

    pygame.init()
    from tangl.pygame_client.stage import Stage

    stage = Stage(chrome=status_shell)
    frame = client._merge([])
    pending = PendingSelection(choice=packet)
    stage.draw(frame, pending)
    rect, action = stage.hitboxes[0]
    position = stage.window_point(rect.center)
    pygame.quit()

    _run([_key(pygame.K_1), *_click(position)])

    assert action == PickPiece(piece_id="0:passport")
    assert committed == [(packet.edge_id, {"piece_ids": ["0:passport"]})]


def test_a_choice_this_port_cannot_collect_renders_inert(
    monkeypatch: pytest.MonkeyPatch,
    committed: list[tuple[UUID, JsonValue | None]],
) -> None:
    """No guessed payload, no crash: the row is drawn and does nothing.

    The CLI refuses the same kinds unless handed an explicit `--payload`.
    """

    choice = Choice(edge_id=uuid4(), text="Choose an amount", accepts=QuantityAccepts())
    frame = Turn(step=1, choices=[choice])
    monkeypatch.setattr(client, "_merge", lambda _turns: frame)
    monkeypatch.setattr(client, "_turns", lambda _bridge, _envelope: [frame])

    _run([_key(pygame.K_1)])

    assert committed == []


# ── variable-size selections, paging, and --advance ──────────────────────────


def _packet_frame(monkeypatch, accepts, count: int = 2) -> Choice:
    choice = Choice(edge_id=uuid4(), text="Inspect", accepts=accepts)
    frame = Turn(
        step=1,
        choices=[choice],
        zones=[Zone(uid=ZONE, role="packet")],
        pieces=[
            Piece(piece_id=f"0:doc{n}", kind="id_card", text="x",
                  label=f"doc {n}", zone_ref=ZONE)
            for n in range(count)
        ],
    )
    monkeypatch.setattr(client, "_merge", lambda _turns: frame)
    monkeypatch.setattr(client, "_turns", lambda _bridge, _envelope: [frame])
    return choice


def test_a_range_selection_waits_for_confirmation(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """min=1 max=2 must not commit on the first pick.

    Between the minimum and the maximum there is no moment the client can infer,
    so the player says when they are done.
    """

    choice = _packet_frame(monkeypatch, PiecesAccepts(min=1, max=2))

    _run([_key(pygame.K_1), _key(pygame.K_1)])
    assert committed == [], "one of a possible two must not auto-commit"

    committed.clear()
    _run([_key(pygame.K_1), _key(pygame.K_1), _key(pygame.K_8)])

    assert committed == [(choice.edge_id, {"piece_ids": ["0:doc0"]})]


def test_a_range_selection_commits_itself_at_the_maximum(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """At max there is nothing left to decide, so no confirmation is required."""

    choice = _packet_frame(monkeypatch, PiecesAccepts(min=1, max=2))

    _run([_key(pygame.K_1), _key(pygame.K_1), _key(pygame.K_1)])

    assert committed == [(choice.edge_id, {"piece_ids": ["0:doc0", "0:doc1"]})]


def test_an_optional_selection_can_be_submitted_empty(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """min=0 is satisfied before anything is picked."""

    choice = _packet_frame(monkeypatch, PiecesAccepts(min=0, max=2))

    _run([_key(pygame.K_1), _key(pygame.K_8)])

    assert committed == [(choice.edge_id, {"piece_ids": []})]


def test_confirm_does_nothing_below_the_minimum(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    _packet_frame(monkeypatch, PiecesAccepts(min=2, max=2))

    _run([_key(pygame.K_1), _key(pygame.K_8)])

    assert committed == []


def test_a_long_candidate_list_pages_and_the_numbers_follow(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """Twenty documents must stay on screen and stay selectable.

    Laying them all out put the first rows above the top of the surface, where
    they were neither readable nor clickable.
    """

    choice = _packet_frame(monkeypatch, PiecesAccepts(min=1, max=1), count=20)

    # Page once, then take the first row of page two.
    _run([_key(pygame.K_1), _key(pygame.K_9), _key(pygame.K_1)])

    assert committed == [(choice.edge_id, {"piece_ids": ["0:doc7"]})]


def test_the_last_candidate_on_a_page_is_reachable_by_key(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """The bottom row of a full page must not collide with a control key.

    Drawing eight candidates while reserving 8 for Confirm made the last row
    clickable but unreachable by keyboard -- and once the minimum was met, that
    key committed instead of picking the row under it.
    """

    choice = _packet_frame(monkeypatch, PiecesAccepts(min=1, max=1), count=20)

    _run([_key(pygame.K_1), _key(pygame.K_7)])
    assert committed == [(choice.edge_id, {"piece_ids": ["0:doc6"]})]

    committed.clear()
    _run([_key(pygame.K_1), _key(pygame.K_9), _key(pygame.K_7)])

    assert committed == [(choice.edge_id, {"piece_ids": ["0:doc13"]})]


def test_paging_keeps_cycling_past_the_first_wrap(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """Repeated paging returns to page one and keeps going.

    The label wrapped with modulo while the slice clamped separately, so twenty
    candidates walked 0, 7, 14 and then stuck on the first page while the label
    carried on counting.
    """

    choice = _packet_frame(monkeypatch, PiecesAccepts(min=1, max=1), count=20)
    page = [_key(pygame.K_9)]

    # Three pages, so four advances wrap back onto page two.
    _run([_key(pygame.K_1), *page * 4, _key(pygame.K_1)])

    assert committed == [(choice.edge_id, {"piece_ids": ["0:doc7"]})]


def test_advance_refuses_a_choice_it_cannot_supply_a_value_for(
    capsys: pytest.CaptureFixture[str], tmp_path
) -> None:
    """`--advance` must not send a typed choice's bare activation payload.

    credential_gate's second turn is a `pieces` choice, so a headless walk has
    to stop and say so rather than commit a move the backend will reject.
    """

    client.main(["--world", "credential_gate", "--advance", "4",
                 "--screenshot", str(tmp_path / "frame.png")])
    message = capsys.readouterr().err

    assert "--advance stopped" in message
    assert "Inspect a document" in message


def test_the_cancel_row_stays_on_the_surface_below_the_minimum(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """The hint row is drawn whether or not the minimum is met, so it is reserved.

    Counting Confirm only when satisfied left the unsatisfied layout one row
    short, pushing Cancel to y=196 where it clipped off the bottom.
    """

    pygame.init()
    from tangl.pygame_client.stage import Stage

    choice = _packet_frame(monkeypatch, PiecesAccepts(min=2, max=2), count=7)
    frame = client._merge([])
    stage = Stage()

    for picked in ([], ["0:doc0"], ["0:doc0", "0:doc1"]):
        stage.hitboxes.clear()
        pending = PendingSelection(choice=choice, picked=list(picked))
        stage.draw(frame, pending)
        cancels = [
            rect
            for rect, action in stage.hitboxes
            if isinstance(action, CancelSelection)
        ]
        assert cancels, f"cancel must be actionable with {len(picked)} picked"
        assert cancels[0].bottom <= stage.logical_size[1], (
            f"cancel clipped off the surface with {len(picked)} picked"
        )
    pygame.quit()


def test_every_panel_page_is_reachable_from_the_keyboard(
    monkeypatch: pytest.MonkeyPatch, committed: list[tuple[UUID, JsonValue | None]]
) -> None:
    """The panel advertises a tab binding; it has to actually be bound.

    `PagePanel` was emitted only by the pager hitbox, so the state a mouse could
    reach was unreachable by keyboard.
    """

    frame = Turn(
        step=1,
        choices=[Choice(edge_id=uuid4(), text="wait")],
        zones=[Zone(uid=ZONE, role="packet")],
        pieces=[
            Piece(piece_id=f"0:doc{n}", kind="id_card", text="x",
                  label=f"a rather long document name {n}", zone_ref=ZONE)
            for n in range(10)
        ],
    )
    monkeypatch.setattr(client, "_merge", lambda _turns: frame)
    monkeypatch.setattr(client, "_turns", lambda _bridge, _envelope: [frame])

    seen: list[int] = []
    original = client.Stage.draw

    def record(self, turn, pending=None, **kwargs):
        seen.append(self.panel_scroll)
        return original(self, turn, pending, **kwargs)

    monkeypatch.setattr(client.Stage, "draw", record)

    _run([_key(pygame.K_TAB), _key(pygame.K_TAB)])

    assert seen[-1] > seen[0], "tab must advance the panel page"
    assert committed == [], "paging the panel commits nothing"


def test_advance_does_not_blame_an_unavailable_choice(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path
) -> None:
    """An unavailable choice is not what stopped `--advance`.

    `A and B or C` binds as `(A and B) or C`, so an unavailable `pieces` choice
    was reported as needing a value it was never going to be asked for.
    """

    frame = Turn(
        step=1,
        choices=[
            Choice(
                edge_id=uuid4(),
                text="Inspect a document",
                available=False,
                unavailable_reason="the counter is closed",
                accepts=PiecesAccepts(min=1, max=1),
            )
        ],
    )
    monkeypatch.setattr(client, "_merge", lambda _turns: frame)
    monkeypatch.setattr(client, "_turns", lambda _bridge, _envelope: [frame])

    client.main(["--world", WORLD, "--advance", "2",
                 "--screenshot", str(tmp_path / "frame.png")])

    assert "Inspect a document" not in capsys.readouterr().err


def _staging(step: int, *images: tuple[str, str]) -> Turn:
    return Turn(step=step, images=[StageImage(role=role, source=source) for role, source in images])


def test_a_turn_that_stages_the_room_replaces_the_figures_before_it() -> None:
    """A batch that walks through two rooms shows only the second one's figures.

    The batch is merged into one frame, so the first room's figures used to be
    drawn in the second room alongside its own.
    """

    frame = client._merge([
        _staging(1, ("narrative_im", "station.png"), ("staged_im", "guide@station.png")),
        _staging(2, ("narrative_im", "clinic.png"), ("staged_im", "nurse@clinic.png")),
        _staging(3),
    ])

    assert [image.source for image in frame.images] == ["clinic.png", "nurse@clinic.png"]


def test_a_figure_restated_where_it_stands_is_drawn_once() -> None:
    """Restating the room keeps one copy of a figure that has not moved."""

    room = (("narrative_im", "room.png"), ("staged_im", "guide.png"))
    frame = client._merge([_staging(1, *room), _staging(2, *room)])

    assert [image.source for image in frame.images] == ["room.png", "guide.png"]


def test_a_cover_is_chrome_and_keeps_the_room_figures() -> None:
    """A cover or logo is persistent chrome, not a room: figures stay."""

    frame = client._merge([
        _staging(1, ("narrative_im", "room.png"), ("staged_im", "guide.png")),
        _staging(2, ("cover_im", "logo.png")),
    ])

    assert [image.source for image in frame.images] == ["logo.png", "guide.png"]


class _Replies:
    """A bridge that answers a response with prepared turns and no geometry."""

    def __init__(self, *turns: Turn) -> None:
        self.turns = list(turns)

    def build_turns(self, _fragments) -> list[Turn]:
        return self.turns

    def map_plate(self) -> None:
        return None

    def surface(self) -> None:
        return None


def test_the_room_carries_into_a_response_that_stages_nothing() -> None:
    """The next response keeps the room as a turn inside one batch would.

    The frame was rebuilt from the latest response alone, so the same text-only
    turn kept the art inside a batch and lost it in the next response.
    """

    first = client._frame(_Replies(_staging(1, ("narrative_im", "room.png"),
                                              ("staged_im", "guide.png"))), None)
    then = client._frame(_Replies(_staging(2)), None, first)

    assert [image.source for image in then.images] == ["room.png", "guide.png"]


def test_a_response_that_restates_the_room_retires_the_figures_it_omits() -> None:
    first = client._frame(_Replies(_staging(1, ("narrative_im", "station.png"),
                                              ("staged_im", "guide.png"))), None)
    then = client._frame(_Replies(_staging(2, ("narrative_im", "clinic.png"))), None, first)

    assert [image.source for image in then.images] == ["clinic.png"]


def _paged_input(monkeypatch: pytest.MonkeyPatch) -> None:
    discover = PygameSessionBridge.discover_preferences

    def paged(bridge, world_id):
        result = discover(bridge, world_id)
        bridge.preferences["pacing"] = "paged"
        return result

    monkeypatch.setattr(PygameSessionBridge, "discover_preferences", paged)
    monkeypatch.setattr(client, "visual_passages", lambda *_: [
        Turn(step=index, lines=[Line(f"Passage {index}")]) for index in (1, 2, 3)
    ])


def test_paged_navigation_gates_hotkeys_and_never_submits_without_a_choice_event(
    monkeypatch: pytest.MonkeyPatch, gated: list[Choice],
    committed: list[tuple[UUID, JsonValue | None]],
) -> None:
    _paged_input(monkeypatch)
    _run([_key(pygame.K_2), _key(pygame.K_DOWN), _key(pygame.K_2),
          _key(pygame.K_UP), _key(pygame.K_END), _key(pygame.K_2)])
    assert committed == [(gated[1].edge_id, {})]


def test_page_advance_click_does_not_also_activate_a_newly_revealed_choice(
    monkeypatch: pytest.MonkeyPatch, gated: list[Choice],
    committed: list[tuple[UUID, JsonValue | None]],
) -> None:
    from tangl.pygame_client.models import PassagePage

    _paged_input(monkeypatch)
    count = 0

    def events(stage):
        nonlocal count
        count += 1
        if count > 2:
            return [pygame.event.Event(pygame.QUIT)]
        rect = next(rect for rect, action in stage.hitboxes
                    if isinstance(action, PassagePage) and action.end)
        return _click(stage.window_point(rect.center))

    monkeypatch.setattr(client, "_next_events", events)
    client.main(["--world", WORLD])
    assert committed == []


def test_paged_editor_keeps_focus_and_page_keys_do_not_submit_or_navigate(
    monkeypatch: pytest.MonkeyPatch, gated: list[Choice],
    committed: list[tuple[UUID, JsonValue | None]],
) -> None:
    from tangl.presentation.intent import TextAccepts

    _paged_input(monkeypatch)
    gated[1] = Choice(gated[1].edge_id, "Speak", accepts=TextAccepts())
    _run([_key(pygame.K_2), _key(pygame.K_END), _key(pygame.K_2),
          pygame.event.Event(pygame.TEXTINPUT, text="Hello"),
          _key(pygame.K_UP), _key(pygame.K_DOWN), _key(pygame.K_END),
          pygame.event.Event(pygame.TEXTINPUT, text=" there"), _key(pygame.K_RETURN)])
    assert committed == [(gated[1].edge_id, {"text": "Hello there"})]
