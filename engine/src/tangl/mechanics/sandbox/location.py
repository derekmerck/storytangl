"""Location-hub facade for sandbox mechanics."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from tangl.core import Node, Token, contribute_ns
from tangl.core.runtime_op import Predicate
from tangl.presentation.intent import Blocker
from tangl.presentation.geometry import NormalizedRect
from tangl.story import MenuBlock
from tangl.story.concepts.asset import HasAssets

from .facets import ContainerFacet, LockableFacet, OpenableFacet
from .interaction import SandboxInteraction, normalize_runtime_ops
from .schedule import ScheduledEvent
from .visibility import SandboxVisibilityRule


SANDBOX_DIRECTION_ALIASES = {
    "n": "north",
    "s": "south",
    "e": "east",
    "w": "west",
    "ne": "northeast",
    "nw": "northwest",
    "se": "southeast",
    "sw": "southwest",
    "u": "up",
    "d": "down",
    "enter": "in",
    "inside": "in",
    "exit": "out",
    "outside": "out",
}


def normalize_sandbox_direction(direction: str) -> str:
    """Return the canonical sandbox direction for a link key."""
    normalized = direction.strip().lower().replace(" ", "_")
    return SANDBOX_DIRECTION_ALIASES.get(normalized, normalized)


class SandboxExit(BaseModel):
    """Structured egress declaration for sandbox location links."""

    target: str | None = None
    text: str | None = None
    kind: str | None = None
    journal_text: str | None = None
    through: str | None = None
    availability: list[Predicate] = Field(default_factory=list)
    """Live route guards, read at the source like any Action's availability."""
    blockers: list[Blocker] = Field(default_factory=list)
    """What the reader is told when a guard refuses the route."""

    @field_validator("availability", mode="before")
    @classmethod
    def _normalize_availability(cls, value: Any) -> list[Predicate]:
        return normalize_runtime_ops(value, Predicate)


class SandboxMapRegion(NormalizedRect):
    """One named hitbox on a visual map plate, in normalized plate coordinates.

    The region carries no notion of what it leads to: binding is by name against
    whichever choices claim it. Shape, bounds rule and disclosure row all come
    from :class:`~tangl.presentation.geometry.NormalizedRect`, which a block's
    surface slots share — the two measure the same way because they are the same
    kind of thing seen from different owners.
    """


class SandboxMap(BaseModel):
    """A visual map plate: a named image plus the regions drawn on it.

    Declares geometry only. A plate may name regions no location claims — an
    inert hitbox — and locations may claim regions on plates that do not exist,
    which is what lets plates be added, rescaled, or removed without touching
    the world.
    """

    name: str
    plate: str | None = None
    """Asset name of the plate image, staged separately as ``map_im`` media."""

    regions: dict[str, SandboxMapRegion] = Field(default_factory=dict)


class SandboxFixture(HasAssets, Node):
    """Place-bound sandbox fixture composed from typed capability facets."""

    label: str
    name: str = ""
    openable: OpenableFacet | None = None
    lockable: LockableFacet | None = None
    container: ContainerFacet | None = None
    interactions: list[SandboxInteraction] = Field(default_factory=list)
    scheduled_events: list[ScheduledEvent] = Field(default_factory=list)

    @property
    def locked(self) -> bool:
        """Return whether the fixture is currently locked."""
        return bool(self.lockable and self.lockable.is_locked)

    @property
    def open(self) -> bool:
        """Return whether the fixture is currently open."""
        return bool(self.openable and self.openable.is_open)

    @property
    def key(self) -> str | None:
        """Return the key label required by the lock, if any."""
        if self.lockable is None:
            return None
        return self.lockable.key

    def action_text(self) -> str:
        """Return player-facing unlock action text."""
        target_name = self.name or self.label
        if self.lockable and self.lockable.unlock_action_text:
            return self.lockable.unlock_action_text
        return f"Unlock {target_name}"

    def lock_text_label(self) -> str:
        """Return player-facing lock action text."""
        target_name = self.name or self.label
        if self.lockable and self.lockable.lock_action_text:
            return self.lockable.lock_action_text
        return f"Lock {target_name}"

    def open_text_label(self) -> str:
        """Return player-facing open action text."""
        target_name = self.name or self.label
        if self.openable and self.openable.open_action_text:
            return self.openable.open_action_text
        return f"Open {target_name}"

    def close_text_label(self) -> str:
        """Return player-facing close action text."""
        target_name = self.name or self.label
        if self.openable and self.openable.close_action_text:
            return self.openable.close_action_text
        return f"Close {target_name}"

    def can_unlock(self, *, has_key: Callable[[str], bool]) -> bool:
        """Return whether the fixture can currently unlock."""
        if self.lockable is None:
            return False
        return self.lockable.can_unlock(has_key=has_key)

    def unlock(self) -> None:
        """Unlock the fixture."""
        if self.lockable is None:
            raise ValueError(f"Fixture {self.label!r} is not lockable")
        self.lockable.unlock()

    def can_lock(self, *, has_key: Callable[[str], bool]) -> bool:
        """Return whether the fixture can currently lock."""
        if self.lockable is None:
            return False
        if self.openable is not None and self.openable.is_open:
            return False
        return self.lockable.can_lock(has_key=has_key)

    def lock(self) -> None:
        """Lock the fixture."""
        if self.lockable is None:
            raise ValueError(f"Fixture {self.label!r} is not lockable")
        if self.openable is not None and self.openable.is_open:
            raise ValueError(f"Fixture {self.label!r} cannot lock while open")
        self.lockable.lock()

    def can_open(self, *, has_key: Callable[[str], bool]) -> bool:
        """Return whether the fixture can currently open."""
        _ = has_key
        if self.openable is None:
            return False
        return self.openable.can_open(locked=self.locked)

    def open_fixture(self) -> None:
        """Open the fixture."""
        if self.openable is None:
            raise ValueError(f"Fixture {self.label!r} is not openable")
        self.openable.open()
        if self.container is not None:
            self.container.open()

    def can_close(self) -> bool:
        """Return whether the fixture can currently close."""
        return bool(self.openable and self.openable.can_close())

    def close_fixture(self) -> None:
        """Close the fixture."""
        if self.openable is None:
            raise ValueError(f"Fixture {self.label!r} is not openable")
        self.openable.close()
        if self.container is not None:
            self.container.close()

    def container_accessible(self) -> bool:
        """Return whether the fixture's container contents are reachable."""
        if self.container is None:
            return False
        if self.locked:
            return False
        if self.openable is not None and not self.open:
            return False
        if self.openable is None and not self.container.is_open:
            return False
        return True

    def can_receive_asset(self, asset: Token, giver: HasAssets | None = None) -> bool:
        """Return whether this fixture can receive a discrete asset."""
        _ = giver
        if self.container is None or not self.container_accessible():
            return False
        return super().can_receive_asset(asset, giver) and self.container.can_accept_asset(
            asset, current_count=len(self.assets)
        )

    def can_give_asset(self, asset: Token, receiver: HasAssets | None = None) -> bool:
        """Return whether this fixture can release a discrete asset."""
        _ = receiver
        if self.container is None or not self.container_accessible():
            return False
        return self.has_asset(asset)

    @property
    def unlock_text(self) -> str:
        """Return journal text for unlocking."""
        if self.lockable is None:
            return ""
        return self.lockable.unlock_text

    @property
    def lock_text(self) -> str:
        """Return journal text for locking."""
        if self.lockable is None:
            return ""
        return self.lockable.lock_text

    @property
    def open_text(self) -> str:
        """Return journal text for opening."""
        if self.openable is None:
            return ""
        return self.openable.open_text

    @property
    def close_text(self) -> str:
        """Return journal text for closing."""
        if self.openable is None:
            return ""
        return self.openable.close_text


class SandboxLocation(HasAssets, MenuBlock):
    """A visitable dynamic hub with location links and present assets."""

    links: dict[str, str | SandboxExit] = Field(default_factory=dict)
    scheduled_events: list[ScheduledEvent] = Field(default_factory=list)
    fixture_ids: list[UUID] = Field(default_factory=list, json_schema_extra={"include": True})
    visibility_rules: list[SandboxVisibilityRule] = Field(default_factory=list)
    sandbox_scope: str | None = None
    location_name: str = ""
    map: SandboxMap | None = None
    """Visual map plate published by this location, when it owns one."""

    plates: list[str] = Field(default_factory=list)
    """Visual-map regions this location claims, each ``"<plate>:<region>"``.

    A location names itself; it never learns where it sits. Generated choices
    that point here inherit the claim as a ``ui:plate:`` tag, and a plate that
    declares a matching region binds its hitbox to whichever of those choices is
    live. Neither side references the other, so a location can claim regions on
    several plates at different scales, and a plate may declare regions nothing
    currently claims.
    """

    light: bool = False
    dark_text: str | None = None
    wait_enabled: bool | None = None
    wait_text: str | None = None
    wait_turn_delta: int | None = None

    @property
    def fixtures(self) -> tuple[SandboxFixture, ...]:
        result = []
        for uid in self.fixture_ids:
            fixture = self.graph.get(uid)
            if not isinstance(fixture, SandboxFixture):
                raise ValueError(f"Sandbox fixture {uid} is missing from its graph")
            result.append(fixture)
        return tuple(result)

    def add_fixture(self, fixture: SandboxFixture) -> None:
        if self.graph.get(fixture.uid) is not fixture:
            raise ValueError("Fixture must belong to the same graph")
        if fixture.uid in self.fixture_ids:
            raise ValueError("Fixture is already nominated by this location")
        self.fixture_ids.append(fixture.uid)

    @field_validator("plates")
    @classmethod
    def _validate_plate_claims(cls, value: list[str]) -> list[str]:
        """Refuse a claim that cannot name both a plate and a region."""

        for claim in value:
            plate, _, region = claim.partition(":")
            if not plate.strip() or not region.strip() or ":" in region:
                raise ValueError(
                    f"plate claim must be '<plate>:<region>', got {claim!r}"
                )
        return value

    def fixture_by_label(self, label: str) -> SandboxFixture:
        """Return the named local fixture."""
        for fixture in self.fixtures:
            if fixture.label == label:
                return fixture
        raise KeyError(f"Unknown fixture: {label}")

    def unlock_fixture(self, label: str) -> SandboxFixture:
        """Unlock and return the named fixture."""
        fixture = self.fixture_by_label(label)
        fixture.unlock()
        return fixture

    def lock_fixture(self, label: str) -> SandboxFixture:
        """Lock and return the named fixture."""
        fixture = self.fixture_by_label(label)
        fixture.lock()
        return fixture

    def open_fixture(self, label: str) -> SandboxFixture:
        """Open and return the named fixture."""
        fixture = self.fixture_by_label(label)
        fixture.open_fixture()
        return fixture

    def close_fixture(self, label: str) -> SandboxFixture:
        """Close and return the named fixture."""
        fixture = self.fixture_by_label(label)
        fixture.close_fixture()
        return fixture

    @contribute_ns
    def provide_sandbox_location_symbols(self) -> dict[str, Any]:
        """Publish location metadata to the gathered namespace."""
        payload: dict[str, Any] = {
            "current_location": self,
            "current_location_label": self.get_label(),
            "current_location_name": self.location_name or self.get_label(),
            "sandbox_fixtures": {fixture.label: fixture for fixture in self.fixtures},
        }
        if self.sandbox_scope:
            payload["sandbox_scope"] = self.sandbox_scope
        return payload
