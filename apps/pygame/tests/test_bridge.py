"""Adapter tests for the pygame bridge. No pygame import, no display needed."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from tangl.presentation.hints import PresentationHints
from tangl.presentation.hints import VisibilityBinding
from tangl.journal.fragments import (
    AttributedFragment,
    ChoiceFragment,
    ContentFragment,
    GroupFragment,
    KvFragment,
    MediaFragment,
    PieceFragment,
    fragment_from_dto,
    fragment_to_dto,
)
from tangl.presentation.intent import (
    Blocker,
    PickAccepts,
    PieceConstraints,
    PiecesAccepts,
    QuantityAccepts,
    TextAccepts,
)
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.persistence.structuring import StructuringHandler
from tangl.presentation.projection import (
    BooleanPreference,
    EnumPreference,
    InfoAffordance,
    ProjectedSection,
    ProjectedState,
    StageExtentValue,
    UiPreferencesValue,
)
from tangl.presentation.values import KvRow
from tangl.pygame_client.bridge import (
    PygameSessionBridge,
    UnsupportedAccepts,
    commit_payload,
    remaining_pieces,
    selectable_pieces,
)
from tangl.pygame_client.models import Choice, PendingSelection, Piece, StageImage, Turn


@pytest.fixture
def bridge() -> PygameSessionBridge:
    return PygameSessionBridge()


def test_json_placeholder_never_becomes_a_stage_image(bridge: PygameSessionBridge) -> None:
    fragment = MediaFragment(
        content={"name": "images/missing.svg", "unresolved_reason": "no_offers"},
        content_format="json", content_type="image", media_role="narrative_im",
    )
    hydrated = fragment_from_dto(Json.deserialize(Json.serialize(fragment_to_dto(fragment))))

    turn = bridge.build_turns([hydrated, ChoiceFragment(text="Continue", edge_id=uuid4())])[0]

    assert not turn.images
    assert turn.choices
    assert not turn.lines


class _WorldInfoService:
    def __init__(self, extent: tuple[int, int] | None) -> None:
        self.extent = extent
        self.calls: list[list[str] | None] = []

    def get_world_info(
        self,
        *,
        world_id: str,
        channels: list[str] | None = None,
    ) -> ProjectedState:
        assert world_id == "fixture_world"
        self.calls.append(channels)
        if channels is None:
            available = [] if self.extent is None else [InfoAffordance(channel_id="ui-stage")]
            return ProjectedState(channels=available)
        assert channels == ["ui-stage"] and self.extent is not None
        width, height = self.extent
        return ProjectedState(
            sections=[
                ProjectedSection(
                    section_id="ui-stage",
                    title="Stage extent",
                    value=StageExtentValue(width=width, height=height),
                )
            ]
        )


def test_stage_extent_uses_disclosed_value_or_explicit_client_fallback() -> None:
    declared = _WorldInfoService((640, 400))
    absent = _WorldInfoService(None)

    assert PygameSessionBridge(declared).stage_extent("fixture_world") == (640, 400)
    assert declared.calls == [None, ["ui-stage"]]
    assert PygameSessionBridge(absent).stage_extent("fixture_world") == (320, 200)
    assert absent.calls == [None]


def test_stage_extent_refuses_an_unsupported_world_declaration() -> None:
    service = _WorldInfoService((800, 600))

    with pytest.raises(
        ValueError,
        match="does not support declared stage extent 800x600",
    ):
        PygameSessionBridge(service).stage_extent("fixture_world")


class _PreferenceService:
    def get_world_info(self, *, world_id: str, channels: list[str] | None = None) -> ProjectedState:
        if channels is None:
            return ProjectedState(channels=[InfoAffordance(channel_id="ui-preferences")])
        assert channels == ["ui-preferences"]
        return ProjectedState(
            sections=[
                ProjectedSection(
                    section_id="ui-preferences",
                    title="Preferences",
                    value=UiPreferencesValue(
                        preferences=[
                            BooleanPreference(id="sprites-visible", label="Sprites", default=True)
                        ]
                    ),
                )
            ]
        )


def test_media_visibility_exposes_declared_local_values() -> None:
    bridge = PygameSessionBridge(_PreferenceService())
    bridge.discover_preferences("fixture_world")

    assert bridge.media_visibility() == {"sprites-visible": True}


def test_enum_preference_cycles_in_declared_order() -> None:
    bridge = PygameSessionBridge(_PreferenceService())
    bridge.preferences = {"look": "calm"}
    bridge._preference_declarations = {
        "look": EnumPreference(
            id="look",
            label="Look",
            values=["calm", "alert", "stern"],
            default="calm",
        )
    }

    assert bridge.cycle_preference("look") == "alert"
    assert bridge.cycle_preference("look") == "stern"
    assert bridge.cycle_preference("look") == "calm"


def test_attributed_fragments_become_speaker_lines(bridge: PygameSessionBridge) -> None:
    turns = bridge.build_turns(
        [
            AttributedFragment(
                content="You fight like a dairy farmer.", who="You", how="calls", media="", step=1
            ),
            ContentFragment(content="You win the exchange.", step=1),
        ]
    )

    (turn,) = turns
    assert [(line.speaker, line.manner, line.text) for line in turn.lines] == [
        ("You", "calls", "You fight like a dairy farmer."),
        (None, None, "You win the exchange."),
    ]


def test_choices_carry_edge_id_and_availability(bridge: PygameSessionBridge) -> None:
    edge_id = uuid4()
    turns = bridge.build_turns(
        [
            ChoiceFragment(
                text="Challenge the salon master",
                edge_id=edge_id,
                available=False,
                unavailable_reason="You have no reply yet.",
                step=2,
            )
        ]
    )

    (choice,) = turns[0].choices
    assert choice.edge_id == edge_id
    assert choice.available is False
    assert choice.unavailable_reason == "You have no reply yet."


def test_a_written_refusal_is_shown_over_the_reason_code(
    bridge: PygameSessionBridge,
) -> None:
    """`unavailable_reason` is a code; a blocker message is a sentence.

    Rendering the code puts `guard_failed_or_unavailable` in front of a reader
    who cannot act on it. A world that wrote a sentence about the refusal gets
    to have the sentence shown.
    """

    turns = bridge.build_turns(
        [
            ChoiceFragment(
                text="Mira will trade a fish-shaped pen for a brass doorknob",
                edge_id=uuid4(),
                available=False,
                unavailable_reason="not_holding",
                blockers=[
                    Blocker(
                        code="not_holding",
                        message="Mira would take a brass doorknob, but you have none.",
                    )
                ],
                step=1,
            )
        ]
    )

    (choice,) = turns[0].choices
    assert choice.unavailable_reason == (
        "Mira would take a brass doorknob, but you have none."
    )


def test_a_replacing_blocker_becomes_the_choice_text(
    bridge: PygameSessionBridge,
) -> None:
    """One line rather than an offer and a paraphrase of the same offer.

    At 320px that is the difference between reading a sentence and reading
    half of two.
    """

    turns = bridge.build_turns(
        [
            ChoiceFragment(
                text="Mira will trade a fish-shaped pen for a brass doorknob",
                edge_id=uuid4(),
                available=False,
                unavailable_reason="not_holding",
                blockers=[
                    Blocker(
                        code="not_holding",
                        message="Mira would take a brass doorknob, but you don't have one.",
                        replaces_text=True,
                    )
                ],
                step=1,
            )
        ]
    )

    (choice,) = turns[0].choices
    assert choice.text == "Mira would take a brass doorknob, but you don't have one."
    assert choice.unavailable_reason is None


def test_a_replacement_wins_over_an_annotation_written_before_it(
    bridge: PygameSessionBridge,
) -> None:
    """The flag is a claim about a message, not about a position in the list.

    Stopping at the first annotation would let the order blockers happen to be
    written in decide how the row reads.
    """

    turns = bridge.build_turns(
        [
            ChoiceFragment(
                text="Mira will trade a fish-shaped pen for a brass doorknob",
                edge_id=uuid4(),
                available=False,
                unavailable_reason="not_holding",
                blockers=[
                    Blocker(code="closed", message="The stall is shut."),
                    Blocker(
                        code="not_holding",
                        message="Mira would take a brass doorknob, but you don't have one.",
                        replaces_text=True,
                    ),
                ],
                step=1,
            )
        ]
    )

    (choice,) = turns[0].choices
    assert choice.text == "Mira would take a brass doorknob, but you don't have one."
    assert choice.unavailable_reason is None


def test_the_first_annotation_is_kept_when_nothing_replaces(
    bridge: PygameSessionBridge,
) -> None:
    turns = bridge.build_turns(
        [
            ChoiceFragment(
                text="Cross the bridge",
                edge_id=uuid4(),
                available=False,
                blockers=[
                    Blocker(code="closed", message="The bridge is out."),
                    Blocker(code="late", message="And it is dark."),
                ],
                step=1,
            )
        ]
    )

    (choice,) = turns[0].choices
    assert choice.text == "Cross the bridge"
    assert choice.unavailable_reason == "The bridge is out."


def test_a_refusal_with_no_message_falls_back_to_the_code(
    bridge: PygameSessionBridge,
) -> None:
    turns = bridge.build_turns(
        [
            ChoiceFragment(
                text="Cross the bridge",
                edge_id=uuid4(),
                available=False,
                unavailable_reason="missing_dependency",
                step=1,
            )
        ]
    )

    (choice,) = turns[0].choices
    assert choice.unavailable_reason == "missing_dependency"


def test_turns_group_by_step_in_order(bridge: PygameSessionBridge) -> None:
    turns = bridge.build_turns(
        [
            ContentFragment(content="second", step=2),
            ContentFragment(content="first", step=1),
        ]
    )

    assert [turn.step for turn in turns] == [1, 2]
    assert [turn.lines[0].text for turn in turns] == ["first", "second"]


def test_group_overlays_name_peers_and_add_nothing(bridge: PygameSessionBridge) -> None:
    line = ContentFragment(content="peer", step=1)
    stream = [line, GroupFragment(group_type="beat", content="a_beat", member_ids=[line.uid], step=1)]

    turns = bridge.build_turns(stream)

    assert [turn.step for turn in turns] == [1]
    assert [item.text for item in turns[0].lines] == ["peer"]
    assert len(bridge.build_passages(stream)) == 1


def test_blank_content_produces_no_line(bridge: PygameSessionBridge) -> None:
    assert bridge.build_turns([ContentFragment(content="   ", step=1)])[0].lines == []


def test_audio_is_omitted_not_sent_to_image_drawing(bridge: PygameSessionBridge) -> None:
    media = MediaFragment(
        content="https://example.invalid/tone.wav", content_type="audio", content_format="url",
        media_role="music", fallback_text="A distant melody.", step=1,
    )
    choice = ChoiceFragment(edge_id=uuid4(), text="Continue", step=1)
    before = media.unstructure()
    turn = bridge.build_turns([media, choice])[0]
    assert turn.images == []
    assert turn.lines[0].text == "A distant melody."
    assert turn.choices[0].edge_id == choice.edge_id
    assert media.unstructure() == before


def test_choose_without_a_session_is_refused(bridge: PygameSessionBridge) -> None:
    with pytest.raises(RuntimeError, match="active story session"):
        bridge.choose(uuid4())


def test_choice_forwards_the_activation_payload(bridge: PygameSessionBridge) -> None:
    """The field is ``activation_payload``; ``choice_payload`` does not exist."""

    turns = bridge.build_turns(
        [ChoiceFragment(text="Taunt", edge_id=uuid4(), payload={"move": "taunt"}, step=1)]
    )

    assert turns[0].choices[0].payload == {"move": "taunt"}


@pytest.mark.parametrize("key", ["path", "url"])
def test_media_sources_are_read_from_the_declared_format(
    monkeypatch: pytest.MonkeyPatch, bridge: PygameSessionBridge, key: str
) -> None:
    """``content_format`` names the key its source lives under.

    This was a four-key probe while the service could hand back a dereferenced
    payload still labelled ``"rit"``. Now every profile declares what it carries,
    so the declaration is the lookup rather than a guess.
    """

    monkeypatch.setattr(
        "tangl.pygame_client.bridge.media_fragment_to_payload",
        lambda fragment, **_: {
            "fragment_type": "media",
            "media_role": "narrative_im",
            "content_format": key,
            key: "/assets/bg_quay.png",
        },
    )
    fragment = MediaFragment(
        content="bg_quay.png",
        content_format="url",
        media_role="narrative_im",
        staging_hints={"media_shape": "landscape"},
        step=1,
    )

    (image,) = bridge.build_turns([fragment])[0].images
    assert image.source == "/assets/bg_quay.png"
    assert image.role == "narrative_im"


def test_undereferenceable_media_degrades_to_payload_text(
    monkeypatch: pytest.MonkeyPatch, bridge: PygameSessionBridge
) -> None:
    """A content-shaped payload is the service's own text floor; prefer it."""

    monkeypatch.setattr(
        "tangl.pygame_client.bridge.media_fragment_to_payload",
        lambda fragment, **_: {"fragment_type": "content", "content": "[a rainy quay]"},
    )
    fragment = MediaFragment(
        content="missing.png", content_format="url", media_role="narrative_im", step=1
    )

    turn = bridge.build_turns([fragment])[0]
    assert turn.images == []
    assert [line.text for line in turn.lines] == ["[a rainy quay]"]


# ── typed accepts ────────────────────────────────────────────────────────────


def _packet(bridge: PygameSessionBridge, zone_uid, *labels: str):
    """One zone holding a document piece per label, plus an unzoned candidate."""

    fragments = [
        PieceFragment(
            piece_id="candidate-0", piece_kind="candidate", content="Tomas Vey", step=1
        ),
        GroupFragment(uid=zone_uid, group_type="zone", zone_role="packet", step=1),
    ]
    fragments += [
        PieceFragment(
            piece_id=f"0:{label}",
            piece_kind="id_card",
            content=f"a {label}",
            zone_ref=zone_uid,
            hints=PresentationHints(label_text=label),
            step=1,
        )
        for label in labels
    ]
    return bridge.build_turns(fragments)[0]


def test_pieces_and_zones_reach_the_turn(bridge: PygameSessionBridge) -> None:
    zone = uuid4()
    turn = _packet(bridge, zone, "passport", "work permit")

    assert [piece.piece_id for piece in turn.pieces] == [
        "candidate-0",
        "0:passport",
        "0:work permit",
    ]
    assert [zone.role for zone in turn.zones] == ["packet"]
    assert [piece.label for piece in turn.pieces[1:]] == ["passport", "work permit"]


def test_a_zone_constraint_narrows_the_selectable_pieces(
    bridge: PygameSessionBridge,
) -> None:
    """Decision Legibility: only pieces in the named zone can satisfy the choice.

    The candidate is a piece too, and sits outside the packet. Offering it would
    invite a commit the backend must reject.
    """

    zone = uuid4()
    turn = _packet(bridge, zone, "passport")
    choice = Choice(
        edge_id=uuid4(),
        text="Inspect a document",
        accepts=PiecesAccepts(
            min=1, max=1, constraints=PieceConstraints(target_zone_ref=str(zone))
        ),
    )

    assert [piece.piece_id for piece in selectable_pieces(turn, choice)] == ["0:passport"]


@pytest.mark.parametrize("spelling", ["native", "upper", "hex", "braces", "urn"])
@pytest.mark.parametrize("restore", [False, True])
def test_zone_uuid_identity_filters_pieces_before_and_after_json_restore(
    bridge: PygameSessionBridge, spelling: str, restore: bool,
) -> None:
    zone = UUID("8cd4758d-9aa9-44a7-b757-17e7633e29d1")
    ref = {"native": zone, "upper": str(zone).upper(), "hex": zone.hex,
           "braces": "{" + str(zone) + "}", "urn": zone.urn}[spelling]
    fragment = ChoiceFragment(
        edge_id=uuid4(), text="Inspect",
        accepts=PiecesAccepts(constraints=PieceConstraints(target_zone_ref=ref)),
    )
    if restore:
        fragment = StructuringHandler.structure(
            Json.deserialize(Json.serialize(fragment.unstructure())),
            {ChoiceFragment.__fqn__(): ChoiceFragment},
        )
    choice = Choice(edge_id=fragment.edge_id, text=fragment.text, accepts=fragment.accepts)
    # Client-local pieces may also arrive using different UUID spellings.
    turn = Turn(step=1, pieces=[
        Piece("native", "document", "native", zone_ref=zone),
        Piece("same", "document", "same", zone_ref=zone.hex.upper()),
        Piece("other", "document", "other", zone_ref=uuid4()),
    ])
    assert [piece.piece_id for piece in selectable_pieces(turn, choice)] == ["native", "same"]


@pytest.mark.parametrize("label", ["packet", "Packet", "symbolic-zone"])
def test_symbolic_zone_labels_remain_exact_after_json_restore(label: str) -> None:
    constraints = PieceConstraints(target_zone_ref=label)
    restored = StructuringHandler.structure(
        Json.deserialize(Json.serialize(constraints.unstructure())),
        {PieceConstraints.__fqn__(): PieceConstraints},
    )
    choice = Choice(edge_id=uuid4(), text="Select", accepts=PiecesAccepts(constraints=restored))
    turn = Turn(step=1, pieces=[
        Piece("exact", "document", "exact", zone_ref=label),
        Piece("case", "document", "case", zone_ref=label.swapcase()),
    ])
    assert restored.target_zone_ref == label
    assert [piece.piece_id for piece in selectable_pieces(turn, choice)] == ["exact"]


def test_an_unconstrained_pieces_choice_offers_every_piece(
    bridge: PygameSessionBridge,
) -> None:
    turn = _packet(bridge, uuid4(), "passport")
    choice = Choice(edge_id=uuid4(), text="Point at something", accepts=PiecesAccepts())

    assert len(selectable_pieces(turn, choice)) == len(turn.pieces)


@pytest.mark.parametrize(
    ("accepts", "values", "expected"),
    [
        (None, (), {}),
        (PickAccepts(), (), {}),
        (PiecesAccepts(min=1, max=1), ("0:passport",), {"piece_ids": ["0:passport"]}),
        (
            PiecesAccepts(min=1, max=2),
            ("a", "b"),
            {"piece_ids": ["a", "b"]},
        ),
    ],
)
def test_commit_payload_matches_the_cli_shapes(accepts, values, expected) -> None:
    """§6.1.1: both ports must build the same payload for the same choice."""

    choice = Choice(edge_id=uuid4(), text="act", accepts=accepts)

    assert commit_payload(choice, values) == expected


@pytest.mark.parametrize(
    ("accepts", "values"),
    [
        (PickAccepts(), ("unexpected",)),
        (PiecesAccepts(min=2, max=2), ("only-one",)),
        (PiecesAccepts(min=1, max=1), ("one", "two")),
        (TextAccepts(), ()),
        (QuantityAccepts(), ()),
    ],
)
def test_commit_payload_refuses_what_it_cannot_build(accepts, values) -> None:
    """Refusing early keeps a doomed commit off the wire.

    The CLI refuses the same kinds unless handed an explicit payload; guessing a
    shape here would surface to the player as an opaque backend error instead.
    """

    choice = Choice(edge_id=uuid4(), text="act", accepts=accepts)

    with pytest.raises(UnsupportedAccepts):
        commit_payload(choice, values)


def test_remaining_pieces_drops_what_is_already_picked(
    bridge: PygameSessionBridge,
) -> None:
    zone = uuid4()
    turn = _packet(bridge, zone, "passport", "work permit")
    choice = Choice(
        edge_id=uuid4(),
        text="Inspect two",
        accepts=PiecesAccepts(
            min=2, max=2, constraints=PieceConstraints(target_zone_ref=str(zone))
        ),
    )
    pending = PendingSelection(choice=choice, picked=["0:passport"])

    assert [piece.piece_id for piece in remaining_pieces(turn, pending)] == [
        "0:work permit"
    ]


def test_kv_fragments_become_findings(bridge: PygameSessionBridge) -> None:
    """Findings keep the engine's own severity word; the client never re-derives it."""

    turn = bridge.build_turns([
        KvFragment(
            content=[
                KvRow(key="work permit", value="never sealed", emphasis="warn"),
                KvRow(key="packet consistency", value="does not satisfy", emphasis="danger"),
            ],
            step=1,
        )
    ])[0]

    assert [(f.key, f.emphasis) for f in turn.findings] == [
        ("work permit", "warn"),
        ("packet consistency", "danger"),
    ]


def test_an_unavailable_piece_is_never_offered(bridge: PygameSessionBridge) -> None:
    """A spent document stays visible but cannot satisfy the choice.

    Offering it would put a guaranteed backend rejection behind a row that looks
    perfectly selectable.
    """

    zone = uuid4()
    turn = bridge.build_turns([
        GroupFragment(uid=zone, group_type="zone", zone_role="packet", step=1),
        PieceFragment(
            piece_id="0:passport",
            piece_kind="id_card",
            content="crisp",
            zone_ref=zone,
            available=False,
            unavailable_reason="already inspected",
            hints=PresentationHints(label_text="passport"),
            step=1,
        ),
        PieceFragment(
            piece_id="0:permit",
            piece_kind="permit",
            content="unsealed",
            zone_ref=zone,
            hints=PresentationHints(label_text="work permit"),
            step=1,
        ),
    ])[0]
    choice = Choice(
        edge_id=uuid4(),
        text="Inspect a document",
        accepts=PiecesAccepts(
            min=1, max=1, constraints=PieceConstraints(target_zone_ref=str(zone))
        ),
    )

    assert [piece.piece_id for piece in turn.pieces] == ["0:passport", "0:permit"]
    assert [piece.piece_id for piece in selectable_pieces(turn, choice)] == ["0:permit"]
    assert turn.pieces[0].unavailable_reason == "already inspected"


# ── activation payloads and availability ─────────────────────────────────────


def test_an_authored_activation_payload_survives_a_pick() -> None:
    """The edge's own answer is not discarded by building a payload for it.

    Sending `{}` here dropped whatever the author put on the edge. That the CLI
    also drops it is a gap on that side, not a licence to regress this one.
    """

    choice = Choice(edge_id=uuid4(), text="Taunt", payload={"move": "taunt"})

    assert commit_payload(choice) == {"move": "taunt"}


def test_a_pick_without_an_authored_payload_sends_an_empty_object() -> None:
    assert commit_payload(Choice(edge_id=uuid4(), text="Go")) == {}


def test_a_non_mapping_activation_payload_travels_verbatim() -> None:
    choice = Choice(edge_id=uuid4(), text="Go", payload="north")

    assert commit_payload(choice) == "north"


def test_collected_values_are_merged_over_the_authored_payload() -> None:
    """Explicit precedence: authored keys are the base, collected keys win.

    The player's answer to `accepts` is what the choice asked for, so an author
    default cannot shadow it.
    """

    choice = Choice(
        edge_id=uuid4(),
        text="Inspect",
        payload={"style": "careful", "piece_ids": ["authored"]},
        accepts=PiecesAccepts(min=1, max=1),
    )

    assert commit_payload(choice, ["0:passport"]) == {
        "style": "careful",
        "piece_ids": ["0:passport"],
    }


def test_an_unconstrained_choice_still_refuses_unavailable_pieces(
    bridge: PygameSessionBridge,
) -> None:
    """Availability gates both paths, constrained and not.

    A choice with no zone constraint offered every piece, including ones the
    backend had already marked unselectable.
    """

    turn = bridge.build_turns([
        PieceFragment(piece_id="spent", piece_kind="id_card", content="x",
                      available=False, unavailable_reason="already inspected", step=1),
        PieceFragment(piece_id="live", piece_kind="id_card", content="y", step=1),
    ])[0]
    choice = Choice(edge_id=uuid4(), text="Point", accepts=PiecesAccepts())

    assert [piece.piece_id for piece in turn.pieces] == ["spent", "live"]
    assert [piece.piece_id for piece in selectable_pieces(turn, choice)] == ["live"]
