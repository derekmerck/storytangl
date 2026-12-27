"""Typed interaction-intent contracts for presentation values."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal, Self, TypeAlias
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from tangl.core.bases import Unstructurable


EntityRef: TypeAlias = Annotated[UUID | str, Field(union_mode="left_to_right")]
"""A UUID identity or exact symbolic label; UUID spellings normalize at validation."""


class IntentModel(Unstructurable):
    """Base for UI-facing intent models with forward-compatible extra fields.

    Constructor-form capable so that fields holding these value objects can opt
    into recursion with ``json_schema_extra={"unstructurable": True}``. That
    matters for the discriminated unions below: ``unstructure()`` elides
    defaults, and a union tag such as ``kind: Literal["pick"] = "pick"`` is
    indistinguishable from a default, so a flat ``model_dump`` drops it and the
    payload can no longer be re-validated against its union. Constructor form
    carries its own discriminator -- ``kind`` holds the class -- so recursing
    keeps the tag without re-admitting every other default.

    The DTO projection is a separate path
    (:func:`tangl.journal.fragments.fragment_to_dto`) and keeps the string
    ``kind`` literal for wire consumers.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)


class CostPreview(IntentModel):
    """Advisory cost display. Backend validation remains authoritative."""

    ledger_key: str
    delta: int | float
    unit: str | None = None


class Blocker(IntentModel):
    """Player-facing explanation for an unavailable choice."""

    code: str
    message: str
    refs: list[str] = Field(default_factory=list)
    replaces_text: bool = False
    """Whether this message stands in for the choice text rather than annotating it.

    A refusal is usually written as a clause about a choice the reader can
    already read — "Requirements are not met." beside "Cross the bridge". When
    the world writes a whole sentence instead — "Mira would take a doorknob,
    but you have nothing like it to offer" — repeating the offer alongside it
    says the same thing twice, and a narrow client has to drop half of one of
    them to fit.

    Setting this says the message is complete on its own, so a client may
    render it *instead of* the choice text. Only the author of the message
    knows that, which is why it travels with the message rather than being
    guessed at by a renderer. A client that ignores the flag renders both and
    is merely wordier, so it is safe to leave unread."""


class AnswerRefused(ValueError):
    """An answer the story will not take, with one blocker per problem.

    ``Blocker.refs`` names the parts of the answer involved, so a client can
    keep the reader's draft and mark what to change.
    """

    def __init__(self, blockers: list[Blocker]) -> None:
        super().__init__(" ".join(blocker.message for blocker in blockers))
        self.blockers = blockers


class PieceConstraints(IntentModel):
    """Constraints on a ``pieces`` or ``place`` selection."""

    same_property: list[str] | None = None
    different_property: list[str] | None = None
    target_zone_ref: EntityRef | None = None
    source_zone_ref: EntityRef | None = None
    target_kind: list[str] | None = None
    predicate_ref: str | None = None


class LengthValidator(IntentModel):
    kind: Literal["length"] = "length"
    min: int | None = None
    max: int | None = None


class RegexValidator(IntentModel):
    kind: Literal["regex"] = "regex"
    pattern: str
    flags: str | None = None
    message: str | None = None


class EnumValidator(IntentModel):
    kind: Literal["enum"] = "enum"
    values: list[str]
    case_sensitive: bool = False


class BackendValidator(IntentModel):
    """Opaque marker. Only the backend can evaluate this validator."""

    kind: Literal["backend"] = "backend"


Validator: TypeAlias = Annotated[
    LengthValidator | RegexValidator | EnumValidator | BackendValidator,
    Field(discriminator="kind"),
]


class PickAccepts(IntentModel):
    kind: Literal["pick"] = "pick"
    cost_previews: list[CostPreview] = Field(default_factory=list)


class TextAccepts(IntentModel):
    kind: Literal["text"] = "text"
    required: bool = True
    placeholder: str | None = None
    validators: list[Validator] = Field(
        default_factory=list, json_schema_extra={"unstructurable": True}
    )


class QuantityAccepts(IntentModel):
    kind: Literal["quantity"] = "quantity"
    required: bool = True
    min: int | None = None
    max: int | None = None
    step: int = 1
    unit: str | None = None
    ledger_ref: str | None = None
    cost_previews: list[CostPreview] = Field(default_factory=list)


class PiecesAccepts(IntentModel):
    kind: Literal["pieces"] = "pieces"
    min: int = 1
    max: int = 1
    constraints: PieceConstraints | None = None


class PlaceAccepts(IntentModel):
    kind: Literal["place"] = "place"
    source_zone_ref: EntityRef | None = None
    target_zone_ref: EntityRef | None = None
    edge_ref: EntityRef | None = None
    predicate_ref: str | None = None
    source_constraints: PieceConstraints | None = None
    required: bool = True


NonComposeAccepts: TypeAlias = Annotated[
    PickAccepts | TextAccepts | QuantityAccepts | PiecesAccepts | PlaceAccepts,
    Field(discriminator="kind"),
]


class ComposePart(IntentModel):
    role: str
    accepts: NonComposeAccepts = Field(..., json_schema_extra={"unstructurable": True})


class ComposeAccepts(IntentModel):
    kind: Literal["compose"] = "compose"
    parts: list[ComposePart] = Field(..., json_schema_extra={"unstructurable": True})


class KnobLevel(IntentModel):
    """One position a knob may take.

    A level with a ``blocker`` is shown but cannot be chosen, whatever else is set.
    """

    value: str | int
    text: str
    blocker: Blocker | None = None


class Knob(IntentModel):
    """One setting: what stands now, and what it could be.

    ``key`` is stable across steps, so a refusal or an opponent can name it.
    ``at`` places the knob on named axes (``{"system": "guns", "side": "fore"}``).
    """

    key: str
    text: str
    value: str | int
    levels: list[KnobLevel]
    at: dict[str, str] = Field(default_factory=dict)

    def level(self, value: object) -> KnobLevel | None:
        """The level with exactly this value. ``True`` is not ``1``."""
        return next((level for level in self.levels
                     if type(level.value) is type(value) and level.value == value), None)


class SettingsAccepts(IntentModel):
    """A control panel: one choice whose answer is a table of settings.

    Why
    ----
    Adjusting a panel is not story, so it takes no step. The choice is the story
    act that makes the settings matter, and it carries them all.

    Notes
    -----
    - The answer is ``{"settings": {key: value}}`` and holds only what changed.
      An empty answer means everything stands.
    - The panel describes each knob on its own. A rule across knobs, a shared
      ceiling included, belongs to the world, which checks the answer as a
      whole before the story moves and raises :class:`AnswerRefused` in words.
    - ``arrange`` lists axes of :attr:`Knob.at`, outermost first. It is advice.
    """

    kind: Literal["settings"] = "settings"
    knobs: list[Knob]
    arrange: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _what_stands_is_offered(self) -> Self:
        standing = {knob.key: knob.value for knob in self.knobs}
        if len(standing) != len(self.knobs):
            raise ValueError("Knob keys must be unique")
        if blockers := self.refusals(standing):
            raise ValueError(f"A standing setting is not offered: {AnswerRefused(blockers)}")
        return self

    def arranged(self) -> list[Knob]:
        """The knobs with those that share a place on each arranged axis together."""
        seen = {axis: list(dict.fromkeys(knob.at.get(axis) for knob in self.knobs))
                for axis in self.arrange}
        return sorted(self.knobs, key=lambda knob: [
            seen[axis].index(knob.at.get(axis)) for axis in self.arrange])

    def refusals(self, changes: Mapping[str, Any]) -> list[Blocker]:
        """What is wrong with each change taken by itself."""
        knobs = {knob.key: knob for knob in self.knobs}
        blockers = []
        for key, value in changes.items():
            if key not in knobs:
                blockers.append(Blocker(code="unknown_setting", refs=[key],
                                        message=f"There is no setting {key!r}."))
            elif (level := knobs[key].level(value)) is None:
                blockers.append(Blocker(code="unknown_level", refs=[key],
                                        message=f"{knobs[key].text} has no level {value!r}."))
            elif level.blocker is not None:
                blockers.append(level.blocker.model_copy(update={"refs": [key]}))
        return blockers


Accepts: TypeAlias = Annotated[
    PickAccepts
    | TextAccepts
    | QuantityAccepts
    | PiecesAccepts
    | PlaceAccepts
    | ComposeAccepts
    | SettingsAccepts,
    Field(discriminator="kind"),
]


class UIHints(IntentModel):
    """Advisory renderer hints for choices."""

    hotkey: str | None = None
    icon: str | None = None
    emphasis: Literal["primary", "subtle", "warning", "danger"] | None = None
    widget: str | None = None
    source_kind: str | None = None
    contribution: str | None = None
    direction: str | None = None
    time_delta: Any = None
    cost_previews: list[CostPreview] = Field(default_factory=list)


__all__ = [
    "Accepts",
    "AnswerRefused",
    "BackendValidator",
    "Blocker",
    "ComposeAccepts",
    "ComposePart",
    "CostPreview",
    "EnumValidator",
    "EntityRef",
    "Knob",
    "KnobLevel",
    "LengthValidator",
    "NonComposeAccepts",
    "PickAccepts",
    "PieceConstraints",
    "PiecesAccepts",
    "PlaceAccepts",
    "QuantityAccepts",
    "RegexValidator",
    "SettingsAccepts",
    "TextAccepts",
    "UIHints",
    "Validator",
]
