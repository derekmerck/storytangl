"""Session bridge from StoryTangl's service surface to the pygame turn model.

Imports no pygame, so the whole adaptation layer is testable under ordinary
pytest. The renderer lives in :mod:`tangl.pygame_client.stage`.
"""

from __future__ import annotations

import logging
from pathlib import Path
from collections.abc import Mapping, Sequence
from typing import Any, TYPE_CHECKING, get_args
from uuid import UUID

from pydantic import TypeAdapter

from tangl.core import BaseFragment
from tangl.journal.fragments import (
    AttributedFragment,
    ChoiceFragment,
    ContentFragment,
    ControlFragment,
    GroupFragment,
    KvFragment,
    MediaFragment,
    PieceFragment,
)
from tangl.persistence import PersistenceManagerFactory
from tangl.media import MediaDataType
from tangl.presentation.hints import ClipBinding, STAGING_MAX, STAGING_MIN, TimingName, VisibilityBinding
from tangl.presentation.intent import EntityRef
from tangl.presentation.projection import (
    BrandingValue,
    BooleanPreference,
    EnumPreference,
    PreferenceDeclaration,
    StageExtentValue,
    InfoState,
    ProjectedState,
    UiPreferencesValue,
)
from tangl.presentation.sprite_sheet import SpriteSheetManifest
from tangl.service.media import (
    MediaContentProfile,
    MediaPendingPolicy,
    MediaRenderProfile,
    media_fragment_to_payload,
)
from tangl.service.response import (
    DirectEdgeRequest,
    JsonValue,
    RuntimeEnvelope,
    RuntimeInfo,
)
from tangl.service.service_manager import ServiceManager

from .models import (
    Choice,
    Finding,
    Line,
    MapPlate,
    MapRegion,
    PendingSelection,
    Piece,
    SheetSource,
    StageImage,
    Surface,
    SurfaceSlot,
    Turn,
    Zone,
)

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from .music import MusicPlayer
    from .voice import VoicePlayer

_DEFAULT_STAGE_EXTENT = (320, 200)
_SUPPORTED_STAGE_EXTENTS = {_DEFAULT_STAGE_EXTENT, (640, 400)}
_ZONE_REFERENCE = TypeAdapter(EntityRef | None)


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None


def _timing(value: Any) -> TimingName | None:
    """A ``media_timing`` this port knows, kept as stated; anything else is dropped aloud."""

    if value is None or value in get_args(TimingName):
        return value
    logger.warning("Ignoring unknown media_timing %r; the clip plays as its sheet times it", value)
    return None


# ``content_format`` names the key its source lives under. This used to be a
# four-way probe because the service could hand back a dereferenced payload
# still labelled ``"rit"``, so no client could trust the declaration; now that
# every profile declares what it actually carries, the format is the lookup.
_SOURCE_KEY_BY_FORMAT = {"url": "url", "path": "path"}


def _fraction(value: Any) -> float | None:
    """A staging hint read as a placement fraction, or ``None`` if it is not one.

    The accepted span is the hint model's own, not a narrower copy of it. It
    reaches past the frame because off-stage is a real position -- an image
    entering from the left passes through negative fractions -- and a range
    declared in one place and re-guessed in another silently discards exactly
    those.

    Hints are authored data and may be anything, so a slot name, a quoted
    number or a bool still falls through to slot handling rather than being
    coerced into a placement nobody asked for.
    """

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if STAGING_MIN <= float(value) <= STAGING_MAX else None


def _payload_source(payload: dict[str, Any]) -> str | None:
    """Return the media source a payload declares, or None when it carries none."""

    key = _SOURCE_KEY_BY_FORMAT.get(str(payload.get("content_format")))
    if key is None:
        return None
    value = payload.get(key)
    if isinstance(value, Path):
        return str(value)
    return _text(value)


class UnsupportedAccepts(ValueError):
    """Raised for an ``accepts`` kind this port cannot collect a value for.

    Better than committing a guess: the CLI reference port refuses the same
    kinds unless handed an explicit payload, and a wrong payload shape reaches
    the player as an opaque backend error.
    """


def commit_payload(choice: Choice, values: Sequence[str] = ()) -> JsonValue:
    """Build the wire payload for ``choice``, keyed by ``accepts.kind``.

    Follows the payload table at widget vocabulary §6.1.1, so a hotspot and a
    numbered key commit the same thing and this port stays within the Input
    Parity rule (§5.3). It is not byte-identical to the CLI in every case: the
    CLI discards an authored activation payload and this port preserves it,
    which is a gap on that side rather than a divergence to copy.

    The return is not always a mapping -- a ``pick`` forwards a non-mapping
    activation payload verbatim -- so the type is the wire's, not a dict.

    Validation here is advisory. The backend re-checks and is authoritative
    (§6.1.2); refusing early only keeps a doomed commit off the wire.
    """

    accepts = choice.accepts
    kind = getattr(accepts, "kind", "pick") if accepts is not None else "pick"
    authored = choice.payload

    if kind == "pick":
        if values:
            raise UnsupportedAccepts("This choice does not accept an input value.")
        # An authored activation payload is the edge's own answer and travels
        # verbatim, including when it is not a mapping, as the CLI sends it too.
        return {} if authored is None else authored

    if kind == "pieces":
        minimum, maximum = accepts.min, accepts.max
        if len(values) < minimum:
            raise UnsupportedAccepts(f"Select at least {minimum} piece(s).")
        if len(values) > maximum:
            raise UnsupportedAccepts(f"Select at most {maximum} piece(s).")
        return _merge_authored(authored, {"piece_ids": list(values)})

    if kind == "text":
        if len(values) != 1 or not isinstance(values[0], str):
            raise UnsupportedAccepts("Supply one text string.")
        if accepts.required and not values[0].strip():
            raise UnsupportedAccepts("Text input is required.")
        # Only the submitted argument travels here. Frame owns activation merge.
        return {"text": values[0]}

    # quantity, place and compose need input surfaces this port does not
    # have yet. Land them with the world that needs one, not speculatively.
    raise UnsupportedAccepts(f"This port cannot collect a {kind!r} value yet.")


def _merge_authored(authored: Any, collected: dict[str, Any]) -> dict[str, Any]:
    """Combine an authored activation payload with what the player supplied.

    Precedence is explicit: authored keys form the base, collected keys win. The
    player's answer to ``accepts`` is the thing the choice asked for, so it
    cannot be shadowed by a default the author set on the edge.

    A non-mapping activation payload cannot be merged with named values, so it
    is dropped rather than guessed at -- and that is worth knowing about.
    """

    if authored is None:
        return collected
    if not isinstance(authored, dict):
        logger.debug(
            "Dropping non-mapping activation payload %r for a typed choice", authored
        )
        return collected
    return {**authored, **collected}


def selectable_pieces(turn: Turn, choice: Choice) -> list[Piece]:
    """Return the pieces ``choice`` will accept, in stream order.

    Decision Legibility (§5.1): a choice constrained to a zone may only be
    satisfied by pieces the player can see in that zone, so the constraint is
    read here rather than left to the renderer to guess.
    """

    accepts = choice.accepts
    if getattr(accepts, "kind", None) != "pieces":
        return []
    # ``available=False`` is the piece saying it cannot satisfy a choice right
    # now, and that holds whether or not the choice narrows by zone.
    offered = [piece for piece in turn.pieces if piece.available]
    constraints = accepts.constraints
    if constraints is None:
        return offered
    zone_ref = constraints.target_zone_ref
    kinds = constraints.target_kind
    # ``available=False`` is the piece saying it cannot satisfy a choice right
    # now. Offering it anyway would put a guaranteed backend error behind a row
    # that looks perfectly selectable.
    return [
        piece
        for piece in offered
        if (zone_ref is None or _ZONE_REFERENCE.validate_python(piece.zone_ref) == zone_ref)
        and (kinds is None or piece.kind in kinds)
    ]


def place_pieces(surface: Surface, pieces: Sequence[Piece]) -> list[tuple[SurfaceSlot, Piece]]:
    """Pair each slot with the live piece lying in it, in slot order.

    The join is ``slot.holds`` against ``piece.kind`` and nothing else, so a
    world can re-measure or replace its furniture without a mechanic noticing.

    Both directions degrade to nothing rather than to a guess. A slot no piece
    fills is simply absent from the result -- nothing drawn, nothing clickable --
    which is how an empty in-tray differs from a document that is present and
    refused. A piece no slot holds is likewise absent from the surface and stays
    in the numbered list, which §5.3 keeps reachable regardless.

    Where a surface declares two slots for one kind, pieces fill them in stream
    order against slots in declared order, so the same packet lands the same way
    every turn.
    """

    unplaced = list(pieces)
    placed: list[tuple[SurfaceSlot, Piece]] = []
    for slot in surface.slots:
        for index, piece in enumerate(unplaced):
            if piece.kind == slot.holds:
                placed.append((slot, unplaced.pop(index)))
                break
    return placed


def remaining_pieces(turn: Turn, pending: PendingSelection) -> list[Piece]:
    """Pieces still on offer for a pending selection, in stream order.

    Already-picked pieces drop out so a ``max > 1`` selection cannot name the
    same piece twice, and so the numbered list the player reads always matches
    what is still choosable.
    """

    return [
        piece
        for piece in selectable_pieces(turn, pending.choice)
        if piece.piece_id not in pending.picked
    ]


def _step(fragment: BaseFragment) -> int:
    try:
        return max(int(getattr(fragment, "step", 0) or 0), 0)
    except (TypeError, ValueError):
        return 0


class PygameSessionBridge:
    """Own the story session and adapt envelopes into :class:`Turn` values."""

    def __init__(
        self,
        service_manager: ServiceManager | None = None,
        *,
        user_id: UUID | None = None,
        user_secret: str | None = None,
        media_render_profile: MediaRenderProfile | None = None,
        music_player: MusicPlayer | None = None,
        voice_player: VoicePlayer | None = None,
    ) -> None:
        self.service_manager = service_manager or ServiceManager(
            PersistenceManagerFactory.native_in_mem()
        )
        self.user_id = user_id
        self.user_secret = user_secret
        self.ledger_id: UUID | None = None
        self.world_id: str | None = None
        #: The step of the page on screen, echoed with each choice (the as_of handshake).
        self.page_step: int | None = None
        self.music_player = music_player
        self.voice_player = voice_player
        self.branding: BrandingValue | None = None
        self.logo_source: str | None = None
        self.status = ProjectedState()
        self.status_icon_sources: dict[str, str] = {}
        self._status_icon_sources: dict[tuple[str, str], str | None] = {}
        self._world_catalogs: dict[str, ProjectedState] = {}
        self._brands: dict[str, tuple[BrandingValue, str | None]] = {}
        self._available_info: frozenset[str] | None = None
        self._status_version: int | None = None
        self.preferences: dict[str, bool | str] = {}
        self._preference_ids: frozenset[str] = frozenset()
        self._preference_declarations: dict[str, PreferenceDeclaration] = {}
        self.media_render_profile = media_render_profile or MediaRenderProfile(
            pending_policy=MediaPendingPolicy.FALLBACK,
            content_profile=MediaContentProfile.PASSTHROUGH,
            include_audio=music_player is not None or voice_player is not None,
        )

    # ── session lifecycle ────────────────────────────────────────────────

    def stage_extent(self, world_id: str) -> tuple[int, int]:
        """Return this port's supported logical extent for ``world_id``.

        Absence is an explicit client fallback, not a claim made by the world.
        """

        catalog = self._world_catalog(world_id)
        if not any(channel.channel_id == "ui-stage" for channel in catalog.channels):
            return _DEFAULT_STAGE_EXTENT
        state = self.service_manager.get_world_info(
            world_id=world_id,
            channels=["ui-stage"],
        )
        value = state.sections[0].value
        if not isinstance(value, StageExtentValue):
            raise TypeError(f"Expected StageExtentValue for ui-stage, got {type(value)!r}")
        extent = (value.width, value.height)
        if extent not in _SUPPORTED_STAGE_EXTENTS:
            supported = ", ".join(
                f"{width}x{height}"
                for width, height in sorted(_SUPPORTED_STAGE_EXTENTS)
            )
            raise ValueError(
                f"pygame does not support declared stage extent {value.width}x{value.height}; "
                f"supported extents: {supported}"
            )
        return extent

    def discover_preferences(self, world_id: str) -> list[PreferenceDeclaration]:
        """Fetch world-static declarations once and retain local values."""
        catalog = self._world_catalog(world_id)
        if not any(channel.channel_id == "ui-preferences" for channel in catalog.channels):
            return []
        state = self.service_manager.get_world_info(world_id=world_id, channels=["ui-preferences"])
        value = state.sections[0].value
        if not isinstance(value, UiPreferencesValue):
            raise TypeError(f"Expected UiPreferencesValue for ui-preferences, got {type(value)!r}")
        self.preferences = {
            preference.preference_id: preference.default
            for preference in value.preferences
        }
        self._preference_declarations = {
            preference.preference_id: preference
            for preference in value.preferences
        }
        self._preference_ids = frozenset(self.preferences)
        return value.preferences

    def cycle_preference(self, preference_id: str) -> bool | str:
        """Advance one declared local preference without contacting the service."""
        declaration = self._preference_declarations.get(preference_id)
        if declaration is None:
            raise KeyError(f"Unknown ui preference {preference_id!r}")
        if isinstance(declaration, BooleanPreference):
            self.preferences[preference_id] = not self.preferences[preference_id]
        elif isinstance(declaration, EnumPreference):
            index = declaration.values.index(self.preferences[preference_id])
            self.preferences[preference_id] = declaration.values[(index + 1) % len(declaration.values)]
        return self.preferences[preference_id]

    def media_visibility(self) -> Mapping[str, bool | str]:
        """Expose the already-declared local values for renderer binding."""
        return self.preferences

    def _world_catalog(self, world_id: str) -> ProjectedState:
        if world_id not in self._world_catalogs:
            self._world_catalogs[world_id] = self.service_manager.get_world_info(world_id=world_id)
        return self._world_catalogs[world_id]

    def _sync_info(self, envelope: RuntimeEnvelope) -> None:
        if self.world_id is not None:
            if self.world_id not in self._brands:
                brand = BrandingValue(name=self.world_id)
                logo = None
                if any(c.channel_id == "ui-branding"
                       for c in self._world_catalog(self.world_id).channels):
                    state = self.service_manager.get_world_info(
                        world_id=self.world_id, channels=["ui-branding"],
                    )
                    for section in state.sections:
                        if isinstance(section.value, BrandingValue):
                            brand = section.value
                    if brand.logo_media:
                        logo = self._world_image_source(self.world_id, brand.logo_media)
                self._brands[self.world_id] = (brand, logo)
            self.branding, self.logo_source = self._brands[self.world_id]
        marker = envelope.metadata.get("info_state")
        if marker is None:
            return
        info = InfoState.model_validate(marker)
        available = frozenset(info.available_channels)
        newly_available = self._available_info is None or "ui-status" not in self._available_info
        if available != self._available_info:
            self._available_info = available
        if "ui-status" not in available:
            self.status = ProjectedState()
            self.status_icon_sources = {}
            self._status_version = None
        elif newly_available or (info.version != self._status_version
                                 and "ui-status" in info.dirty_channels):
            self.status = self.service_manager.get_story_info(
                user_id=self.user_id, ledger_id=self.ledger_id, channels=["ui-status"],
            )
            self._status_version = info.version
            self.status_icon_sources = {}
            if self.world_id is not None:
                for section in self.status.sections:
                    ref = section.hints.icon_media if section.hints else None
                    if ref:
                        key = (self.world_id, ref)
                        if key not in self._status_icon_sources:
                            self._status_icon_sources[key] = self._world_image_source(*key)
                        if (source := self._status_icon_sources[key]) is not None:
                            self.status_icon_sources[ref] = source

    def _world_image_source(self, world_id: str, media: str) -> str | None:
        """Use normal profile delivery, with the current co-located transport boundary."""
        payload = self.service_manager.get_world_media(
            world_id=world_id, media=media, render_profile=self.media_render_profile,
        )
        if (payload is not None and payload.get("content_format") == "path"
                and payload.get("media_type") in ("image", "vector")
                and isinstance(payload.get("path"), str)):
            return payload["path"]
        return None

    @property
    def status_available(self) -> bool:
        """Advertisement opts in independently of the current section contents."""
        return self._available_info is not None and "ui-status" in self._available_info

    def start(self, world_id: str) -> RuntimeEnvelope:
        """Create a fresh story session for ``world_id``."""

        user_id = self._ensure_user_id()
        self.world_id = world_id
        envelope = self.service_manager.create_story(
            user_id=user_id,
            world_id=world_id,
        )
        self._sync(envelope, opening=True)
        return envelope

    def choose(self, edge_id: UUID, payload: JsonValue | None = None) -> RuntimeEnvelope:
        """Commit one choice by edge id."""

        if self.user_id is None or self.ledger_id is None:
            raise RuntimeError("choose() requires an active story session")
        envelope = self.service_manager.resolve_choice(
            user_id=self.user_id,
            ledger_id=self.ledger_id,
            request=DirectEdgeRequest(edge_id=edge_id, payload=payload, as_of=self.page_step),
        )
        self._sync(envelope, live=True)
        return envelope

    def refresh(self) -> RuntimeEnvelope:
        """Get/restore/reconnect synchronizes selection, never historical controls."""
        envelope = self.service_manager.get_story_update(
            user_id=self.user_id, ledger_id=self.ledger_id,
        )
        self._sync(envelope)
        return envelope

    def close(self) -> None:
        self.status = ProjectedState()
        self.status_icon_sources = {}
        self.branding = None
        self.logo_source = None
        self._available_info = None
        self._status_version = None
        if self.voice_player is not None:
            self.voice_player.close()
        if self.music_player is not None:
            self.music_player.close()

    def _ensure_user_id(self) -> UUID:
        """Register a session user; the service will not accept an invented id."""

        if self.user_id is not None:
            return self.user_id
        info = self.service_manager.create_user(secret=self.user_secret)
        if not isinstance(info, RuntimeInfo):
            raise TypeError(f"Expected RuntimeInfo from create_user(), got {type(info)!r}")
        raw = dict(info.details or {}).get("user_id")
        if raw is None:
            raise RuntimeError("create_user() did not return a user_id detail")
        self.user_id = raw if isinstance(raw, UUID) else UUID(str(raw))
        return self.user_id

    def _sync(
        self, envelope: RuntimeEnvelope, *, live: bool = False, opening: bool = False,
    ) -> None:
        """Track the active ledger, which travels in envelope metadata."""

        raw = dict(envelope.metadata or {}).get("ledger_id")
        if raw is None:
            raise RuntimeError("RuntimeEnvelope metadata did not include ledger_id")
        ledger_id = raw if isinstance(raw, UUID) else UUID(str(raw))
        world_id = envelope.metadata.get("world_id", self.world_id)
        if ledger_id != self.ledger_id or world_id != self.world_id:
            self.close()
        self.ledger_id = ledger_id
        self.world_id = world_id
        self.page_step = envelope.step
        self._sync_info(envelope)
        if self.music_player is not None:
            music = envelope.presentation.music if envelope.presentation is not None else None
            payload = media_fragment_to_payload(
                music, render_profile=self.media_render_profile, world_id=self.world_id,
            ) if isinstance(music, MediaFragment) else None
            controls = [fragment for fragment in self._flatten(list(envelope.fragments))
                        if isinstance(fragment, ControlFragment)]
            self.music_player.synchronize(envelope.presentation, payload, controls, live=live)
        if self.voice_player is not None:
            cues = [fragment for fragment in self._flatten(list(envelope.fragments))
                    if isinstance(fragment, MediaFragment)
                    and fragment.content_type == MediaDataType.AUDIO
                    and fragment.media_role == "character_vox"]
            self.voice_player.present([
                (cue, media_fragment_to_payload(
                    cue, render_profile=self.media_render_profile, world_id=self.world_id,
                )) for cue in cues
            ], fresh=live or opening)

    # ── disclosure ───────────────────────────────────────────────────────

    def map_plate(self) -> MapPlate | None:
        """Return the plate the cursor publishes, or None where there is no map.

        Plate geometry rides story-info rather than the journal because it is
        reference state, not turn content: it changes when the world's art
        changes, not when the reader moves. Requested by name so a client that
        cannot draw maps never pays for it.
        """

        sections = self._info_sections(["ui-map-plate"])
        summary = sections.get("sandbox_map_plate")
        if summary is None:
            return None
        rows = {
            row.get("key"): row.get("value")
            for row in (summary.get("value", {}).get("items") or [])
        }
        name = _text(rows.get("Name"))
        if name is None:
            return None
        return MapPlate(
            name=name,
            image=_text(rows.get("Image")),
            regions=self._regions(sections.get("sandbox_map_regions")),
        )

    def _info_sections(self, channels: list[str]) -> dict[Any, dict[str, Any]]:
        """Fetch story-info sections by channel, keyed by section id.

        Shared by every disclosure read so the request and the lookup cannot
        drift apart: a channel asked for under one name and read back under
        another returns nothing and looks exactly like a world that has none.
        """

        if self.user_id is None or self.ledger_id is None:
            return {}
        if self._available_info is None:
            catalog = self.service_manager.get_story_info(
                user_id=self.user_id, ledger_id=self.ledger_id,
            )
            available = {channel.channel_id for channel in catalog.channels}
        else:
            available = self._available_info
        if any(channel not in available for channel in channels):
            return {}
        state = self.service_manager.get_story_info(
            user_id=self.user_id,
            ledger_id=self.ledger_id,
            channels=channels,
        )
        return {
            section.get("section_id"): section
            for section in (state.to_dto().get("sections") or [])
        }

    def surface(self) -> Surface | None:
        """Return the surface the active block publishes, or None where none is.

        Requested by name for the same reason the map plate is: a client that
        renders zones as a list never asks, and so never pays for geometry it
        cannot draw.
        """

        sections = self._info_sections(["ui-surface"])
        summary = sections.get("surface_plate")
        if summary is None:
            return None
        rows = {
            row.get("key"): row.get("value")
            for row in (summary.get("value", {}).get("items") or [])
        }
        name = _text(rows.get("Name"))
        if name is None:
            return None
        return Surface(
            name=name,
            image=_text(rows.get("Image")),
            band=self._band(rows),
            slots=self._slots(sections.get("surface_slots")),
        )

    @staticmethod
    def _band(rows: dict[Any, Any]) -> tuple[float, float, float, float] | None:
        """Read the surface's own extent, or None when it declares none.

        All four or nothing: a band missing a dimension is not a smaller band,
        it is a world file that cannot be drawn from, and guessing the fourth
        number would put furniture somewhere nobody authored.
        """

        try:
            return tuple(float(rows[f"Band {axis}"]) for axis in "xywh")  # type: ignore[return-value]
        except (KeyError, TypeError, ValueError):
            return None

    @staticmethod
    def _slots(section: dict[str, Any] | None) -> tuple[SurfaceSlot, ...]:
        """Read slot rows, skipping any the table cannot express as numbers."""

        if section is None:
            return ()
        value = section.get("value") or {}
        columns = list(value.get("columns") or [])
        slots: list[SurfaceSlot] = []
        for row in value.get("rows") or []:
            fields = dict(zip(columns, row))
            name = _text(fields.get("Slot"))
            holds = _text(fields.get("Holds"))
            if name is None or holds is None:
                continue
            try:
                slots.append(
                    SurfaceSlot(
                        name=name,
                        holds=holds,
                        x=float(fields["x"]),
                        y=float(fields["y"]),
                        w=float(fields["w"]),
                        h=float(fields["h"]),
                    )
                )
            except (KeyError, TypeError, ValueError):
                logger.debug("Unusable surface slot row: %r", row)
        return tuple(slots)

    @staticmethod
    def _regions(section: dict[str, Any] | None) -> tuple[MapRegion, ...]:
        """Read region rows, skipping any the table cannot express as numbers."""

        if section is None:
            return ()
        value = section.get("value") or {}
        columns = list(value.get("columns") or [])
        regions: list[MapRegion] = []
        for row in value.get("rows") or []:
            fields = dict(zip(columns, row))
            name = _text(fields.get("Region"))
            if name is None:
                continue
            try:
                regions.append(
                    MapRegion(
                        name=name,
                        x=float(fields["x"]),
                        y=float(fields["y"]),
                        w=float(fields["w"]),
                        h=float(fields["h"]),
                    )
                )
            except (KeyError, TypeError, ValueError):
                logger.debug("Unusable map region row: %r", row)
        return tuple(regions)

    # ── adaptation ───────────────────────────────────────────────────────

    def build_turns(self, fragments: list[BaseFragment]) -> list[Turn]:
        """Group fragments into per-step turns, in stream order."""

        turns: dict[int, Turn] = {}
        for fragment in self._flatten(fragments):
            step = _step(fragment)
            self._append(turns.setdefault(step, Turn(step=step)), fragment)
        return [turns[step] for step in sorted(turns)]

    def build_passages(self, fragments: list[BaseFragment]) -> list[list[Turn]]:
        """Keep block/step order and pair following speaker media before the turn fold."""
        groups: dict[tuple[int, UUID | None], list[BaseFragment]] = {}
        for fragment in self._flatten(fragments):
            if isinstance(fragment, (ChoiceFragment, ControlFragment)):
                continue
            source = fragment.source_id if isinstance(fragment, ContentFragment) else None
            groups.setdefault((_step(fragment), source), []).append(fragment)
        blocks: list[list[Turn]] = []
        for (step, source), group in groups.items():
            paired: dict[int, MediaFragment] = {}
            for index, fragment in enumerate(group[:-1]):
                following = group[index + 1]
                if (isinstance(fragment, AttributedFragment)
                        and isinstance(following, MediaFragment)
                        and following.media_role == "dialog_im"
                        and following.speaker_id is not None
                        and str(following.speaker_id) == (fragment.model_extra or {}).get("speaker_id")):
                    paired[index] = following
            following_ids = {item.uid for item in paired.values()}
            base = Turn(step=step, source_id=source)
            for fragment in group:
                if fragment.uid not in following_ids and (
                    isinstance(fragment, MediaFragment) or not isinstance(fragment, ContentFragment)
                ):
                    self._append(base, fragment)
            passages: list[Turn] = []
            for index, fragment in enumerate(group):
                if isinstance(fragment, ContentFragment) and not isinstance(fragment, MediaFragment):
                    passage = base if not passages else Turn(step=step, source_id=source)
                    self._append(passage, fragment)
                    if index in paired:
                        self._append(passage, paired[index])
                    passages.append(passage)
            blocks.append(passages or [base])
        return blocks

    def _flatten(self, fragments: list[BaseFragment]) -> list[BaseFragment]:
        """Drop group overlays, keeping only the ones the player acts against.

        A group is a relational overlay: it names peer fragments by
        ``member_ids``, and those members already travel in the stream, so
        nothing is nested inside it. A ``zone`` is a container the player acts
        against -- a ``pieces`` choice names one in its constraints -- so it is
        kept. Every other overlay (a beat, a piece's media) is skipped here.
        """

        return [
            fragment for fragment in fragments
            if not isinstance(fragment, GroupFragment) or fragment.group_type == "zone"
        ]

    @staticmethod
    def _label(fragment: BaseFragment) -> str | None:
        hints = fragment.presentation_hints
        return None if hints is None else _text(getattr(hints, "label_text", None))

    @staticmethod
    def _refused_row(fragment: ChoiceFragment) -> tuple[str, str | None]:
        """Return the text and refusal to draw for one choice.

        `unavailable_reason` is a code and a blocker message is a sentence,
        and they are the same refusal at two altitudes. A renderer that shows
        the code puts `guard_failed_or_unavailable` in front of a reader who
        has no way to act on it, so prefer the sentence when a world wrote one
        and keep the code as the floor.

        A blocker marked `replaces_text` says its message is complete on its
        own, so it becomes the row and nothing is appended: one line rather
        than an offer and a paraphrase of the same offer, which at 320px is
        the difference between a sentence and half of two.

        Every blocker is scanned before settling, because the flag is a claim
        about a message rather than about a position in the list. Stopping at
        the first annotation would let a clause written ahead of a sentence
        decide how the row reads, which is an ordering accident rather than
        anything a world said.
        """

        text = _text(fragment.text) or "(unnamed choice)"
        annotation: str | None = None
        for blocker in fragment.blockers or ():
            message = _text(blocker.message)
            if not message:
                continue
            if blocker.replaces_text:
                return message, None
            if annotation is None:
                annotation = message
        if annotation is not None:
            return text, annotation
        return text, _text(fragment.unavailable_reason)

    def _append(self, turn: Turn, fragment: BaseFragment) -> None:
        if isinstance(fragment, ChoiceFragment):
            text, refusal = self._refused_row(fragment)
            turn.choices.append(
                Choice(
                    edge_id=fragment.edge_id,
                    text=text,
                    available=fragment.available,
                    unavailable_reason=refusal,
                    payload=fragment.activation_payload,
                    tags=frozenset(
                        tag
                        for tag in (getattr(fragment, "tags", None) or ())
                        if isinstance(tag, str)
                    ),
                    accepts=fragment.accepts,
                )
            )
            return

        if isinstance(fragment, PieceFragment):
            turn.pieces.append(
                Piece(
                    piece_id=fragment.piece_id,
                    kind=fragment.piece_kind,
                    text=_text(fragment.content) or "",
                    label=self._label(fragment),
                    zone_ref=fragment.zone_ref,
                    available=fragment.available,
                    unavailable_reason=_text(fragment.unavailable_reason),
                )
            )
            return

        if isinstance(fragment, KvFragment):
            turn.findings.extend(
                Finding(
                    key=str(row.key),
                    value=str(row.value),
                    emphasis=row.emphasis,
                )
                for row in fragment.content
            )
            return

        if isinstance(fragment, GroupFragment):
            turn.zones.append(
                Zone(
                    uid=fragment.uid,
                    role=_text(fragment.zone_role),
                    label=self._label(fragment),
                )
            )
            return

        if isinstance(fragment, MediaFragment):
            self._append_media(turn, fragment)
            return

        # Narration or a speaker's line alike: one the bar already says is its.
        if isinstance(fragment, ContentFragment) and self._echoes_status(fragment):
            return

        # AttributedFragment subclasses ContentFragment, so it is checked first.
        if isinstance(fragment, AttributedFragment):
            text = _text(fragment.content)
            if text is not None:
                turn.lines.append(
                    Line(
                        text=text,
                        speaker=_text(fragment.who),
                        manner=_text(fragment.how),
                        speaker_id=UUID(str(fragment.model_extra["speaker_id"]))
                        if (fragment.model_extra or {}).get("speaker_id") else None,
                        mode=(fragment.model_extra or {}).get("dialog_mode"),
                        attitude=(fragment.model_extra or {}).get("speaker_attitude"),
                        hints=fragment.presentation_hints,
                    )
                )
            return

        if isinstance(fragment, ContentFragment):
            text = _text(fragment.content)
            if text is not None:
                turn.lines.append(Line(text=text, hints=fragment.presentation_hints))

    def _echoes_status(self, fragment: ContentFragment) -> bool:
        """Whether a line only restates status sections the chrome is showing.

        A world tags such a line ``status:<section_id>`` -- a scene's title,
        ``status:scene``; a day line, ``status:day`` and ``status:period`` -- so
        a client showing those sections drops it, and one that shows no status
        keeps it. Only when every section it names is shown: a line that also
        says something the bar does not is the reader's.
        """
        hints = fragment.presentation_hints
        echoed = {tag.removeprefix("status:") for tag in (hints.style_tags if hints else [])
                  if isinstance(tag, str) and tag.startswith("status:")}
        shown = {section.section_id for section in self.status.sections}
        return bool(echoed) and self.status_available and echoed <= shown

    @staticmethod
    def _append_fallback_text(
        turn: Turn,
        payload: dict[str, Any] | None,
        fragment: MediaFragment,
    ) -> None:
        """Render whatever text stands in for media that cannot be shown."""

        text = None
        if payload is not None:
            text = _text(payload.get("content")) or _text(payload.get("text"))
        if text is None:
            text = _text(getattr(fragment, "text", None))
        if text is not None:
            turn.lines.append(Line(text=text))

    @staticmethod
    def _sheets(payload: dict[str, Any]) -> tuple[SheetSource, ...]:
        """Sheets this port can load. An unusable one is skipped; the still remains."""

        sheets: list[SheetSource] = []
        for sheet in payload.get("sprite_sheets") or ():
            source = _payload_source(sheet)
            if source is None:
                continue
            try:
                manifest = SpriteSheetManifest.model_validate(sheet.get("manifest"))
            except ValueError:
                logger.debug("Unusable sprite-sheet manifest in payload: %r", sheet)
                continue
            sheets.append(SheetSource(source=source, manifest=manifest))
        return tuple(sheets)

    def _append_media(self, turn: Turn, fragment: MediaFragment) -> None:
        if (
            self.music_player is not None and fragment.content_type is MediaDataType.AUDIO
            and fragment.media_role == "music" and fragment.rit_id is None
        ):
            logger.warning("Music cue unavailable: no admitted resource (%s)", fragment.uid)
        payload = media_fragment_to_payload(
            fragment,
            render_profile=self.media_render_profile,
            world_id=self.world_id,
        )
        if payload is None or payload.get("fragment_type") != "media":
            # Media that cannot be dereferenced degrades to its text floor. The
            # service may supply that text itself, so prefer the payload's.
            self._append_fallback_text(turn, payload, fragment)
            return

        if fragment.content_type is MediaDataType.AUDIO or payload.get("media_type") == "audio":
            self._append_fallback_text(turn, payload, fragment)
            return

        source = _payload_source(payload)
        if source is None:
            logger.debug("Media payload without a usable source: %r", payload)
            self._append_fallback_text(turn, payload, fragment)
            return
        # Staging is read off the payload, the same contract a remote client
        # receives, not off the in-process fragment. Reading the fragment is how
        # the service could drop hints for every other client without this port
        # ever noticing.
        hints = payload.get("staging_hints") or {}
        turn.images.append(
            StageImage(
                role=_text(payload.get("media_role")) or _text(fragment.media_role) or "media",
                source=source,
                alt_text=_text(payload.get("text")),
                source_id=getattr(fragment, "rit_id", None),
                speaker_id=UUID(payload["speaker_id"]) if payload.get("speaker_id") else None,
                presentation_handle=payload.get("presentation_handle"),
                x_slot=None if _fraction(hints.get("media_x")) is not None
                else _text(hints.get("media_x")),
                y_slot=None if _fraction(hints.get("media_y")) is not None
                else _text(hints.get("media_y")),
                x_frac=_fraction(hints.get("media_x")),
                y_frac=_fraction(hints.get("media_y")),
                keep=_text(hints.get("media_keep")),
                flip_h=hints.get("media_flip_h"),
                clip=_text(hints.get("media_clip")),
                timing=_timing(hints.get("media_timing")),
                sheets=self._sheets(payload),
                visibility=(
                    VisibilityBinding.model_validate(hints["media_visibility"])
                    if hints.get("media_visibility") is not None
                    else None
                ),
                clip_binding=(
                    ClipBinding.model_validate(hints["media_clip_binding"])
                    if hints.get("media_clip_binding") is not None
                    else None
                ),
            )
        )
