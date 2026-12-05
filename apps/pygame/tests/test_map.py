"""Map-view rendering and the Input Parity floor it has to honour.

The claim under test is the one the whole map design rests on: a hotspot is a
presentation of a choice, never a second way to act. Clicking a region must
commit exactly what selecting its numbered entry commits.
"""

from __future__ import annotations

import os
from pathlib import Path
from dataclasses import replace
from uuid import uuid4

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

pygame = pytest.importorskip("pygame", reason="pygame-ce is an optional client runtime")

from tangl.pygame_client.models import (  # noqa: E402
    Commit,
    Choice,
    Line,
    MapPlate,
    MapRegion,
    StageImage,
    Turn,
)
from tangl.pygame_client.stage import (  # noqa: E402
    MAP_FOOTER_ROWS,
    Stage,
)

PLATE = MapPlate(
    name="quay",
    image="quay_map.png",
    regions=(
        MapRegion(name="quayside", x=0.03, y=0.13, w=0.25, h=0.30),
        MapRegion(name="salon", x=0.75, y=0.43, w=0.21, h=0.28),
        MapRegion(name="lighthouse", x=0.60, y=0.05, w=0.10, h=0.10),
    ),
)


def _plate_file(tmp_path, logical_size=(320, 200)):
    """A stand-in plate. The renderer only needs something it can load."""

    path = tmp_path / "quay_map.png"
    pygame.image.save(pygame.Surface(logical_size), str(path))
    return path


@pytest.fixture(params=[False, True, "removed", "returned"],
                ids=["stage", "chrome", "status-removed", "status-returned"])
def stage(tmp_path, request):
    _plate_file(tmp_path)
    made = Stage(asset_dir=tmp_path, title="map test", chrome=request.param is True)
    if isinstance(request.param, str):
        for available in ([True, False] if request.param == "removed" else [True, False, True]):
            made.set_info(None, [], None, status_available=available)
    yield made
    pygame.quit()


@pytest.fixture
def frame() -> Turn:
    """A map turn: two claimed regions, one of them guarded, one region loose."""

    return Turn(
        step=1,
        images=[StageImage(role="map_im", source="quay_map.png")],
        lines=[Line(text="The district runs from the water to the salon steps.")],
        choices=[
            Choice(
                edge_id=uuid4(),
                text="Go to The Quayside",
                payload={"move": "quayside"},
                tags=frozenset({"ui:plate:quay:quayside"}),
            ),
            Choice(
                edge_id=uuid4(),
                text="Go to The Salon",
                available=False,
                unavailable_reason="guard_failed_or_unavailable",
                tags=frozenset({"ui:plate:quay:salon"}),
            ),
        ],
        plate=PLATE,
    )


def _centre(stage: Stage, region: MapRegion) -> tuple[int, int]:
    """Window coordinates at the middle of a region."""

    x = (region.x + region.w / 2) * stage.logical_size[0]
    y = (region.y + region.h / 2) * stage.logical_size[1]
    return stage.window_point((round(x), round(y)))


def test_a_region_click_commits_what_its_numbered_entry_commits(stage, frame) -> None:
    stage.draw(frame)
    quayside = next(r for r in PLATE.regions if r.name == "quayside")
    choice = frame.choices[0]

    # The authored activation payload rides along; a hotspot commits exactly
    # what the numbered row commits, payload included.
    assert stage.hit(_centre(stage, quayside)) == Commit(
        edge_id=choice.edge_id, payload={"move": "quayside"}
    )


@pytest.mark.parametrize("size", [(320, 200), (640, 400)])
def test_live_status_allocation_preserves_map_actions_and_wheel_targets(
    tmp_path: Path, frame: Turn, size: tuple[int, int],
) -> None:
    _plate_file(tmp_path, size)
    stage = Stage(asset_dir=tmp_path, logical_size=size, display_scale=2)
    try:
        expected = Commit(edge_id=frame.choices[0].edge_id, payload={"move": "quayside"})
        region = PLATE.regions[0]
        for available in (False, True, False, True):
            stage.set_info(None, [], None, status_available=available)
            stage.draw(frame)
            assert stage.hit(_centre(stage, region)) == expected
            assert stage.wheel(stage.window_point(stage.prose_rect.center), 1).region == "prose"
            # Map narration and numbered choices share the established footer;
            # they do not create the ordinary split choice viewport.
            assert stage.choice_rect.height == 0
            assert stage.wheel(_centre(stage, region), 1) is None
    finally:
        pygame.quit()


def test_a_guarded_region_is_drawn_but_refuses_the_click(stage, frame) -> None:
    """Dimmed and present, not absent — and still not actionable."""

    stage.draw(frame)
    salon = next(r for r in PLATE.regions if r.name == "salon")

    assert stage.hit(_centre(stage, salon)) is None


def test_a_refused_region_pins_x_where_a_live_one_pins_its_number(
    stage, frame
) -> None:
    """The pin is the key, and a refused box has no key.

    Dimmed box, `x` pin and `x)` legend row are the same refusal said three
    times in the same vocabulary; a number there would be a press that does
    nothing.
    """

    live, guarded = frame.choices[0], frame.choices[1]

    # The plate's pin and the legend's marker come from one function, so a
    # box cannot end up numbered while its row is not.
    assert stage._pin(1, live) == "1"
    assert stage._pin(2, guarded) == "X"  # legible at 11px; `x` is not
    assert stage._marker(1, live) == "1."
    assert stage._marker(2, guarded) == "x)"
    assert stage._choice_label(2, guarded).startswith("x) ")


def test_a_legend_row_is_clipped_like_any_other_row(stage, frame) -> None:
    """The footer draws over the plate, so a long row cannot run off it.

    Ordinary choice rows were clipped; legend rows rendered raw text, which is
    the same defect on the surface where it is least visible -- the overflow
    leaves the frame rather than colliding with anything.
    """

    long_choice = Choice(
        edge_id=uuid4(),
        tags=frozenset({"ui:plate:quay:quayside"}),
        text=(
            "Go to The Quayside, past the cranes and the fuel dock and the "
            "long row of chandlers that have been shut since the spring"
        ),
        payload={"move": "quayside"},
    )
    stage.draw(replace(frame, choices=[long_choice]))

    for rect, _action in stage.hitboxes:
        assert rect.right <= stage.logical_size[0]


def test_a_legend_row_backs_only_its_own_text(stage, frame) -> None:
    """The legend obeys the same backing rule as a scene row.

    It used to wash every row edge to edge, so a plate acquired a slab across
    its foot while the scene above showed the art between its rows -- and the
    slab did not even match the hitbox, which was already sized from the text.
    """

    live = frame.choices[0]
    rendered = stage.font.render(stage._choice_label(1, live), False, (0, 0, 0))
    backing = stage._backing(
        rendered,
        left=stage.row_text_left,
        y=0,
        kind="choice",
        width=stage.logical_size[0] - 10,
        pitch=stage.row_height,
    )

    assert backing.width < stage.logical_size[0]
    assert backing.width == rendered.get_width() + 6
    # Prose stays a block: a ragged edge on wrapped narration reads as damage.
    # It spans the region it is given, standing in as far from either edge.
    prose = stage._backing(
        rendered, left=8, y=0, kind="narration", width=200, pitch=9
    )
    assert (prose.left, prose.right) == (5, 195)
    # Both begin three pixels before the text, so their left edges agree.
    assert prose.left == backing.left


def test_a_region_no_choice_claims_is_inert(stage, frame) -> None:
    """The plate names a lighthouse; nothing offers travel there."""

    stage.draw(frame)
    lighthouse = next(r for r in PLATE.regions if r.name == "lighthouse")

    assert stage.hit(_centre(stage, lighthouse)) is None


def test_every_choice_stays_reachable_off_the_plate(stage, frame) -> None:
    """The legend is the floor: available choices are clickable there too."""

    stage.draw(frame)
    reachable = {action.edge_id for _rect, action in stage.hitboxes}

    assert frame.choices[0].edge_id in reachable
    assert frame.choices[1].edge_id not in reachable
    # One box on the plate and one legend row, both committing the same edge.
    bound = [h for h in stage.hitboxes if h[1].edge_id == frame.choices[0].edge_id]
    assert len(bound) == 2
    assert all(action == bound[0][1] for _rect, action in bound)


def test_a_turn_without_a_plate_falls_back_to_the_ordinary_layout(stage, frame) -> None:
    """No plate, no map: the client renders the world it is given."""

    frame.plate = None
    stage.draw(frame)
    quayside = next(r for r in PLATE.regions if r.name == "quayside")

    assert stage.hit(_centre(stage, quayside)) is None
    assert {a.edge_id for _rect, a in stage.hitboxes} == {frame.choices[0].edge_id}


def test_the_plate_named_by_geometry_wins_over_a_stale_one(stage, frame, tmp_path):
    """A batch crossing two maps must not pair one picture with the other's rects."""

    stale = pygame.Surface(stage.logical_size)
    stale.fill((255, 0, 0))
    pygame.image.save(stale, str(tmp_path / "old_map.png"))
    frame.images.insert(0, StageImage(role="map_im", source="old_map.png"))

    stage.draw(frame)
    drawn = stage.surface.get_at((2, 2))[:3]

    # The stale plate is solid red; the named one is not.
    assert drawn != (255, 0, 0)


def test_an_unnamed_plate_image_refuses_to_guess(stage, frame, tmp_path):
    """Two staged maps and no name is ambiguous, so nothing is drawn."""

    pygame.image.save(
        pygame.Surface(stage.logical_size),
        str(tmp_path / "old_map.png"),
    )
    frame.images.insert(0, StageImage(role="map_im", source="old_map.png"))
    frame.plate = MapPlate(name="quay", image=None, regions=PLATE.regions)

    stage.draw(frame)
    quayside = next(r for r in PLATE.regions if r.name == "quayside")

    assert stage.hit(_centre(stage, quayside)) is None


def test_a_legend_row_wins_the_click_over_the_region_beneath_it(stage, frame):
    """The footer is drawn over the plate, so it must own the pixels it covers."""

    wide = MapRegion(name="quayside", x=0.0, y=0.0, w=1.0, h=1.0)
    frame.plate = MapPlate(name="quay", image="quay_map.png", regions=(wide,))
    stage.draw(frame)

    # Identified by the row inset rather than a literal, so a layout change
    # moves the test with the code instead of breaking it.
    legend = next(
        rect for rect, action in stage.hitboxes
        if action.edge_id == frame.choices[0].edge_id
        and rect.h == stage.row_height
        and rect.x == stage.row_text_left
    )
    click = stage.window_point((legend.x + 1, legend.y + 1))

    # Both the region and the legend row cover this pixel; the legend is on top.
    assert wide.x == 0.0 and wide.y == 0.0  # the region really does cover it
    assert stage.hit(click) == Commit(
        edge_id=frame.choices[0].edge_id, payload=frame.choices[0].payload
    )


def test_a_long_footer_pages_instead_of_covering_the_map(stage, frame):
    """Narration plus a long choice list must not grow over the whole plate."""

    frame.lines = [Line(text="A very long stretch of narration. " * 12)]
    frame.choices = [
        Choice(edge_id=uuid4(), text=f"Choice {n}", tags=frozenset())
        for n in range(12)
    ]
    stage.draw(frame)

    assert stage.max_scroll > 0
    assert stage.scroll == stage.max_scroll, "fresh maps still open on the final footer rows"
    footer_top = (
        stage.logical_size[1]
        - MAP_FOOTER_ROWS * stage.row_height
        - 2 * stage.density
    )
    assert footer_top > stage.logical_size[1] // 2, "footer must not take half the plate"
    assert all(rect.y >= footer_top for rect, _action in stage.hitboxes)


def test_paging_a_long_footer_reaches_the_earlier_rows(stage, frame):
    """Scrolling exposes rows the first page could not fit."""

    frame.choices = [
        Choice(edge_id=uuid4(), text=f"Choice {n}") for n in range(12)
    ]
    stage.draw(frame)
    bottom = {a.edge_id for _r, a in stage.hitboxes}

    stage.scroll_by(-stage.max_scroll)
    stage.draw(frame)
    top = {a.edge_id for _r, a in stage.hitboxes}

    assert top != bottom
    assert frame.choices[0].edge_id in top


def test_an_attributed_line_keeps_its_speaker_in_the_footer(stage, frame):
    """The footer reuses ordinary row construction, so attribution survives."""

    frame.lines = [Line(text="You are late.", speaker="Master", manner="dryly")]
    stage.draw(frame)
    rows = stage._rows(frame, [])

    assert any(row.kind == "heading" and "Master" in row.text for row in rows)
    assert any(row.kind == "dialog" for row in rows)


def test_density_two_map_plate_and_footer_stay_within_the_stage(tmp_path) -> None:
    plate_path = tmp_path / "large_map.png"
    pygame.image.save(pygame.Surface((640, 400)), str(plate_path))
    choice = Choice(
        edge_id=uuid4(),
        text="Cross the district",
        tags=frozenset({"ui:plate:large:district"}),
    )
    turn = Turn(
        step=1,
        images=[StageImage(role="map_im", source=plate_path.name)],
        lines=[Line(text="A long district report. " * 40)],
        choices=[choice],
        plate=MapPlate(
            name="large",
            image=plate_path.name,
            regions=(
                MapRegion(name="district", x=0.1, y=0.1, w=0.4, h=0.5),
            ),
        ),
    )
    stage = Stage(asset_dir=tmp_path, logical_size=(640, 400), display_scale=1)
    try:
        stage.draw(turn)

        assert stage.max_scroll > 0
        assert stage.hit((192, 140)) is not None
        assert all(
            0 <= rect.left <= rect.right <= 640
            and 0 <= rect.top <= rect.bottom <= 400
            for rect, _action in stage.hitboxes
        )
    finally:
        pygame.quit()


def test_map_pointer_feedback_tracks_the_topmost_live_hitbox(stage, frame) -> None:
    live, locked = PLATE.regions[:2]
    stage.draw(frame)
    idle = pygame.image.tobytes(stage.window, "RGB")
    assert not stage.move_pointer(_centre(stage, locked))
    stage.draw(frame)
    assert pygame.image.tobytes(stage.window, "RGB") == idle

    assert stage.move_pointer(_centre(stage, live))
    stage.draw(frame)
    hover = pygame.image.tobytes(stage.window, "RGB")
    assert hover != idle
    stage.press_pointer()
    stage.draw(frame)
    assert pygame.image.tobytes(stage.window, "RGB") not in (idle, hover)

    # The numbered legend and the region offer the same Action, but releasing
    # on the legend is still a drag off the original control.
    _, action = stage.pressed_hitbox
    legend = next(
        box for box, candidate in reversed(stage.hitboxes)
        if candidate == action
    )
    assert stage.move_pointer(stage.window_point(legend.center))
    assert stage.release_pointer() is None
    stage.move_pointer(_centre(stage, live))
    stage.press_pointer()
    assert stage.release_pointer() == action
