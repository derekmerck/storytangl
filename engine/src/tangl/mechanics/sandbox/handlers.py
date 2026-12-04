"""VM handlers for sandbox dynamic choice projection."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, cast, runtime_checkable
from uuid import UUID

from tangl.core import DispatchLayer, EntityTemplate, Graph, Selector, Token
from tangl.core.behavior import Priority
from tangl.core.runtime_op import Effect, Predicate
from tangl.journal.compose import replace_first
from tangl.journal.fragments import ChoiceFragment, ContentFragment
from tangl.presentation.intent import UIHints
from tangl.story import Action, Block, Scene, StoryGraph
from tangl.story.dispatch import on_story_materialized, on_story_ready
from tangl.story.concepts.asset import AssetTransactionManager, HasAssets
from tangl.story.scoped_offers import ScopedActionOffer, add_local_action_offer
from tangl.vm.provision.provisioner import _next_provision_uid
from tangl.vm import (
    Dependency,
    ProvisionPolicy,
    Requirement,
    Resolver,
    ResolutionPhase,
    TraversableNode,
    VmPhaseCtx,
    has_visited,
    on_journal,
    on_complete_call,
    on_provision,
    on_update,
)
from tangl.vm.dispatch import on_compose_journal, on_gather_ns

from .dispatch import do_sandbox_tick, on_sandbox_tick
from .facets import ChargeFacet, ContainerFacet, LightSourceFacet, SwitchableFacet
from .interaction import SandboxInteraction
from .location import (
    SandboxExit,
    SandboxFixture,
    SandboxLocation,
    normalize_sandbox_direction,
)
from .mob import SandboxMob
from .schedule import ScheduledEvent, ScheduledPresence
from .scope import SandboxScope
from .time import (
    SandboxClockPolicy,
    SandboxTickEvent,
    SandboxTickResult,
    SandboxTimeCost,
    advance_world_turn,
    current_world_time,
)
from .visibility import SandboxProjectionState, SandboxVisibilityRule

logger = logging.getLogger(__name__)


class TaggedEntity(Protocol):
    """Entity surface for tag-based dynamic sandbox cleanup."""

    tags: set[Any]


@runtime_checkable
class SandboxAssetDefinition(Protocol):
    """Definition fields consumed by sandbox asset affordances."""

    name: str
    traits: set[str]
    portable: bool
    readable: bool
    read_text: str | None
    switchable: SwitchableFacet | None
    light_source: LightSourceFacet | None
    container: ContainerFacet | None
    charge: ChargeFacet | None
    lit: bool
    turn_on_text: str | None
    turn_off_text: str | None
    take_text: str | None
    drop_text: str | None
    interactions: list[SandboxInteraction]
    scheduled_events: list[ScheduledEvent]

    def get_label(self) -> str | None:
        """Return the graph/token label."""
        ...


class SandboxAssetSurface(SandboxAssetDefinition, Protocol):
    """Token surface expected by sandbox asset affordance projection."""

    token_from: str


@dataclass(slots=True)
class ScheduledEventContribution:
    """One scheduled event plus the scoped concept that sponsored it."""

    event: ScheduledEvent
    source: str
    source_label: str
    source_kind: str
    sponsor_id: UUID | None = None
    event_index: int | None = None
    hints: dict[str, Any] = field(default_factory=dict)


def _has_tags(value: TaggedEntity, *tags: str) -> bool:
    return set(tags).issubset(value.tags or set())


def _graph_frozen_shape(graph: Graph) -> bool:
    return isinstance(graph, StoryGraph) and graph.frozen_shape


def _token_has_field(token: Token, field_name: str) -> bool:
    return field_name in type(token).model_fields


def _asset_key(asset: SandboxAssetSurface) -> str:
    return asset.get_label() or asset.token_from


def _asset_name(asset: SandboxAssetSurface) -> str:
    if asset.name:
        return asset.name
    return _asset_key(asset).replace("_", " ")


def _asset_portable(asset: SandboxAssetSurface) -> bool:
    return asset.portable


def _asset_read_text(asset: SandboxAssetSurface) -> str | None:
    return asset.read_text if asset.readable else None


def _asset_lit(asset: SandboxAssetSurface) -> bool:
    return asset.lit


def _asset_is_switchable(asset: SandboxAssetSurface) -> bool:
    return asset.switchable is not None


def _asset_can_switch_on(asset: SandboxAssetSurface) -> bool:
    charge = asset.charge
    return not isinstance(charge, ChargeFacet) or charge.current > 0


def _asset_is_container(asset: SandboxAssetSurface) -> bool:
    return asset.container is not None


def _asset_illuminates(asset: SandboxAssetSurface) -> bool:
    return bool(
        asset.light_source
        and asset.light_source.illuminates(
            is_on=asset.lit,
            switchable=asset.switchable,
        )
    )


def _asset_turn_on_text(asset: SandboxAssetSurface) -> str:
    if asset.turn_on_text:
        return asset.turn_on_text
    return f"Your {_asset_name(asset)} is now on."


def _asset_turn_off_text(asset: SandboxAssetSurface) -> str:
    if asset.turn_off_text:
        return asset.turn_off_text
    return f"Your {_asset_name(asset)} is now off."


def _asset_take_text(asset: SandboxAssetSurface) -> str:
    return asset.take_text or "Taken."


def _asset_drop_text(asset: SandboxAssetSurface) -> str:
    return asset.drop_text or "Dropped."


def _asset_container_open_text(asset: SandboxAssetSurface) -> str:
    container = asset.container
    if container and container.open_text:
        return container.open_text
    return "Opened."


def _asset_container_close_text(asset: SandboxAssetSurface) -> str:
    container = asset.container
    if container and container.close_text:
        return container.close_text
    return "Closed."


def _asset_container_action_text(asset: SandboxAssetSurface) -> str:
    container = asset.container
    asset_name = _asset_name(asset)
    if container and container.is_open:
        return container.close_action_text or f"Close {asset_name}"
    if container:
        return container.open_action_text or f"Open {asset_name}"
    return f"Open {asset_name}"


def _clear_dynamic_sandbox_actions(
    location: SandboxLocation,
    *,
    action_kind: str,
    ctx: VmPhaseCtx,
) -> None:
    graph = location.graph
    for edge in list(location.edges_out(Selector(has_kind=Action))):
        if _has_tags(edge, "dynamic", "sandbox", action_kind):
            graph.remove(edge.uid, _ctx=ctx)


def _resolve_ref(
    location: SandboxLocation,
    target_ref: str,
    *,
    kind: type[TraversableNode],
) -> TraversableNode | None:
    graph = location.graph
    if graph is None:
        return None

    # Keep the instance-type restriction: Token.has_kind can delegate to its referent.
    candidates = list(graph.find_all(Selector(
        predicate=lambda candidate: isinstance(candidate, kind), has_path=target_ref,
    )))
    if not candidates:
        candidates = [
            candidate
            for candidate in graph.find_all(Selector.from_identifier(target_ref))
            if isinstance(candidate, kind)
        ]
    if not candidates and "." not in target_ref:
        scoped_ref = f"{location.sandbox_scope}.{target_ref}" if location.sandbox_scope else None
        if scoped_ref:
            candidates = [
                candidate
                for candidate in graph.find_all(Selector.from_identifier(scoped_ref))
                if isinstance(candidate, kind)
            ]
    if not candidates:
        return None
    return sorted(
        candidates,
        key=lambda item: (
            distance
            if (distance := graph.path_dist(location, item)) is not None
            else float("inf")
        ),
    )[0]


def _resolve_location_ref(location: SandboxLocation, target_ref: str) -> SandboxLocation | None:
    target = _resolve_ref(location, target_ref, kind=SandboxLocation)
    return target if isinstance(target, SandboxLocation) else None


def _resolve_traversable_ref(location: SandboxLocation, target_ref: str) -> TraversableNode | None:
    return _resolve_ref(location, target_ref, kind=TraversableNode)


def _exit_spec(value: str | SandboxExit | Mapping[str, Any]) -> SandboxExit:
    if isinstance(value, SandboxExit):
        return value
    if isinstance(value, Mapping):
        payload = dict(value)
        if "to" in payload and "target" not in payload:
            payload["target"] = payload.pop("to")
        if "journal" in payload and "journal_text" not in payload:
            payload["journal_text"] = payload.pop("journal")
        return SandboxExit.model_validate(payload)
    return SandboxExit(target=value)


def _movement_text(
    direction: str,
    target: SandboxLocation,
    exit_spec: SandboxExit | None = None,
) -> str:
    if exit_spec is not None and exit_spec.text:
        return exit_spec.text
    canonical = normalize_sandbox_direction(direction)
    target_name = target.location_name or target.get_label()
    if canonical == "in":
        return f"Enter {target_name}"
    if canonical == "out":
        return f"Exit to {target_name}"
    return f"Go {canonical} to {target_name}"


def _message_exit_text(direction: str, exit_spec: SandboxExit) -> str:
    if exit_spec.text:
        return exit_spec.text
    canonical = normalize_sandbox_direction(direction)
    return f"Go {canonical}"


def _manual_link_actions(
    location: SandboxLocation,
    *,
    target: SandboxLocation,
) -> list[Action]:
    """Return every authored (non-generated) action already reaching ``target``.

    All of them, not the first: a location may be reachable by more than one
    authored route — walking and sailing to the same quay — and which one graph
    iteration happens to yield is not a basis for deciding who owns a hitbox.
    """

    return [
        edge
        for edge in location.edges_out(Selector(has_kind=Action))
        if not _has_tags(edge, "dynamic") and edge.successor is target
    ]


def _has_manual_link_action(
    location: SandboxLocation,
    *,
    target: SandboxLocation,
) -> bool:
    return bool(_manual_link_actions(location, target=target))


def _sandbox_scopes(location: SandboxLocation) -> list[SandboxScope]:
    return [scope for scope in location.ancestors if isinstance(scope, SandboxScope)]


def sandbox_scopes(location: SandboxLocation) -> list[SandboxScope]:
    """Return sandbox scope ancestors that donate state to ``location``."""
    return _sandbox_scopes(location)


def _sandbox_scope_label(location: SandboxLocation) -> str:
    for scope in _sandbox_scopes(location):
        return scope.get_label()
    return location.sandbox_scope or location.get_label()


def _sandbox_contribution_hints(
    location: SandboxLocation,
    *,
    source: str,
    contribution: str,
    source_label: str | None = None,
    source_kind: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    hints: dict[str, Any] = {
        "source": source,
        "contribution": contribution,
        "scope": _sandbox_scope_label(location),
    }
    if source_label is not None:
        hints["source_label"] = source_label
    if source_kind is not None:
        hints["source_kind"] = source_kind
    hints.update(extra)
    return hints


PLATE_TAG_PREFIX = "ui:plate:"


def _plate_tags(target: object) -> set[str]:
    """Return the ``ui:plate:`` tags a choice pointing at ``target`` inherits.

    The claim lives on the destination because generated choices do not exist
    when a world is authored. Only :class:`SandboxLocation` claims regions; a
    choice targeting anything else contributes nothing.
    """

    plates = getattr(target, "plates", None)
    if not isinstance(plates, (list, tuple, set)):
        return set()
    return {f"{PLATE_TAG_PREFIX}{claim}" for claim in plates if isinstance(claim, str)}


def _nearest_wait_enabled(location: SandboxLocation) -> bool:
    if location.wait_enabled is not None:
        return location.wait_enabled
    for scope in _sandbox_scopes(location):
        if scope.wait_enabled is not None:
            return scope.wait_enabled
    return True


def _nearest_wait_text(location: SandboxLocation) -> str:
    if location.wait_text is not None:
        return location.wait_text
    for scope in _sandbox_scopes(location):
        if scope.wait_text is not None:
            return scope.wait_text
    return "Wait"


def _nearest_wait_turn_delta(location: SandboxLocation) -> int:
    if location.wait_turn_delta is not None:
        return location.wait_turn_delta
    for scope in _sandbox_scopes(location):
        if scope.wait_turn_delta is not None:
            return scope.wait_turn_delta
    return 1


def _clock_policy(location: SandboxLocation) -> SandboxClockPolicy:
    for scope in _sandbox_scopes(location):
        return scope.clock_policy
    return SandboxClockPolicy()


def _sandbox_action_payload(
    kind: str,
    *,
    duration: int | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "sandbox_time_cost": SandboxTimeCost(kind=kind, duration=duration),
    }
    if extra:
        payload.update(extra)
    return payload


def _coerce_time_cost(value: Any) -> SandboxTimeCost | None:
    if value is None:
        return None
    if isinstance(value, SandboxTimeCost):
        return value
    if isinstance(value, dict):
        return SandboxTimeCost.model_validate(value)
    raise TypeError(
        f"sandbox_time_cost must be SandboxTimeCost or dict, got {type(value)!r}"
    )


def _static_scheduled_event_contributions(
    location: SandboxLocation,
) -> list[ScheduledEventContribution]:
    contributions: list[ScheduledEventContribution] = []
    for scope in reversed(_sandbox_scopes(location)):
        scope_label = scope.get_label()
        contributions.extend(
            ScheduledEventContribution(
                event=event,
                source="sandbox_schedule",
                source_label=scope_label,
                source_kind="scope",
                sponsor_id=scope.uid,
                event_index=event_index,
            )
            for event_index, event in enumerate(scope.scheduled_events)
        )
    location_label = location.get_label()
    contributions.extend(
        ScheduledEventContribution(
            event=event,
            source="sandbox_schedule",
            source_label=location_label,
            source_kind="location",
            sponsor_id=location.uid,
            event_index=event_index,
        )
        for event_index, event in enumerate(location.scheduled_events)
    )
    return contributions


def _scheduled_event_contributions(
    location: SandboxLocation,
    ctx: VmPhaseCtx,
) -> list[ScheduledEventContribution]:
    contributions = _static_scheduled_event_contributions(location)
    projection_state = _projection_state(location, ctx)
    if not projection_state.suppress_fixture_affordances:
        for fixture in location.fixtures:
            contributions.extend(
                ScheduledEventContribution(
                    event=event,
                    source="sandbox_schedule",
                    source_label=fixture.label,
                    source_kind="fixture",
                    hints={"fixture": fixture.label},
                )
                for event in fixture.scheduled_events
            )
    if not projection_state.suppress_location_description:
        for mob in _sandbox_mobs(location):
            mob_label = mob.get_label()
            contributions.extend(
                ScheduledEventContribution(
                    event=event,
                    source="sandbox_schedule",
                    source_label=mob_label,
                    source_kind="mob",
                    hints={"mob": mob_label},
                )
                for event in mob.scheduled_events
            )
    if not projection_state.suppress_asset_affordances:
        for asset_label, asset in _sandbox_assets(location):
            contributions.extend(
                ScheduledEventContribution(
                    event=event,
                    source="sandbox_schedule",
                    source_label=asset_label,
                    source_kind="asset",
                    hints={"asset": asset_label, "possession": "location"},
                )
                for event in asset.scheduled_events
            )
    player_assets = _player_asset_holder(location)
    if player_assets is not None and not projection_state.suppress_asset_affordances:
        for asset_label, asset in _sandbox_assets(player_assets):
            contributions.extend(
                ScheduledEventContribution(
                    event=event,
                    source="sandbox_schedule",
                    source_label=asset_label,
                    source_kind="asset",
                    hints={"asset": asset_label, "possession": "carried"},
                )
                for event in asset.scheduled_events
            )
    return contributions


def _sandbox_interaction_action_label(
    location: SandboxLocation,
    *,
    source: str,
    sponsor_label: str,
    interaction_label: str,
) -> str:
    """Return the deterministic graph label for a projected interaction."""
    return f"sandbox_{source}_{location.get_label()}_{sponsor_label}_{interaction_label}"


def _scheduled_event_contribution_key(
    contribution: ScheduledEventContribution,
    *,
    include_event_index: bool = True,
) -> str:
    """Return a replay-stable identity for one scheduled-event contribution.

    Scheduled events deliberately have no runtime identity or firing history.
    Their declarative value, together with the sponsoring concept, is enough to
    bind a projected action to the same currently offered contribution.
    """
    payload = {
        "event": contribution.event.model_dump(mode="json"),
        "source": contribution.source,
        "source_kind": contribution.source_kind,
        "source_label": contribution.source_label,
        "sponsor_id": str(contribution.sponsor_id) if contribution.sponsor_id else None,
    }
    if include_event_index:
        payload["event_index"] = contribution.event_index
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _static_scheduled_event_is_live(
    location: SandboxLocation,
    *,
    ctx: VmPhaseCtx,
    sponsor_id: UUID,
    event_index: int,
    declaration: Mapping[str, Any],
) -> bool:
    """Evaluate one retained event through its original sponsor and declaration."""
    sponsor = location.graph.get(sponsor_id) if location.graph is not None else None
    if not isinstance(sponsor, (SandboxLocation, SandboxScope)):
        return False
    if event_index >= len(sponsor.scheduled_events):
        return False
    event = sponsor.scheduled_events[event_index]
    if event.model_dump(mode="json") != declaration:
        return False
    return event.matches(
        current_world_time(location),
        location=location.get_label(),
        actors_present=_actors_present(location),
    )


def _scheduled_event_is_live(
    location: SandboxLocation,
    *,
    ctx: VmPhaseCtx,
    contribution_key: str,
) -> bool:
    """Re-evaluate whether a projected scheduled-event action remains offered."""
    world_time = current_world_time(location)
    actors_present = _actors_present(location)
    for contribution in _scheduled_event_contributions(location, ctx):
        if contribution_key != _scheduled_event_contribution_key(contribution):
            continue
        if contribution.source_kind == "mob":
            mob = _mob_by_label(location, contribution.source_label)
            if mob is None or not _mob_present_at_location(location, mob):
                return False
        target = _interaction_target(location, contribution.event.as_interaction(
            contribution.event.label or contribution.event.target
        ))
        if contribution.event.once and target is not None and has_visited(target, ctx=ctx):
            return False
        return contribution.event.matches(
            world_time,
            location=location.get_label(),
            actors_present=actors_present,
        )
    return False


def _scheduled_presence(location: SandboxLocation) -> list[ScheduledPresence]:
    presence: list[ScheduledPresence] = []
    for scope in reversed(_sandbox_scopes(location)):
        presence.extend(scope.scheduled_presence)
    return presence


def _actors_present(location: SandboxLocation) -> list[str]:
    world_time = current_world_time(location)
    location_label = location.get_label()
    actors: list[str] = []
    for entry in _scheduled_presence(location):
        if entry.matches(world_time, location=location_label):
            actors.append(entry.actor)
    for mob in _sandbox_mobs(location):
        mob_label = mob.get_label()
        if mob_label and mob.present_at(location_label, world_time):
            actors.append(mob_label)
    return actors


def _sandbox_mobs(location: SandboxLocation) -> list[SandboxMob]:
    mobs: list[SandboxMob] = []
    for scope in reversed(_sandbox_scopes(location)):
        mobs.extend(scope.scoped_mobs())
    return mobs


def _present_mobs(location: SandboxLocation) -> list[SandboxMob]:
    world_time = current_world_time(location)
    location_label = location.get_label()
    return [
        mob
        for mob in _sandbox_mobs(location)
        if mob.present_at(location_label, world_time)
    ]


def sandbox_present_mobs(location: SandboxLocation) -> list[SandboxMob]:
    """Return mobs currently present at ``location`` according to world time."""
    return _present_mobs(location)


def _mob_by_label(location: SandboxLocation, label: str) -> SandboxMob | None:
    for mob in _sandbox_mobs(location):
        if mob.get_label() == label:
            return mob
    return None


def _mob_present_at_location(location: SandboxLocation, mob: SandboxMob) -> bool:
    return mob.present_at(location.get_label(), current_world_time(location))


def _mob_affordance_tag(label: str) -> str | None:
    normalized = label.strip().replace(" ", "_")
    if not normalized:
        return None
    return f"affordance:{normalized}"


def _interaction_tag(label: str) -> str | None:
    normalized = label.strip().replace(" ", "_")
    if not normalized:
        return None
    return f"interaction:{normalized}"


def _interaction_target(
    location: SandboxLocation,
    interaction: SandboxInteraction,
) -> TraversableNode | None:
    if interaction.target == "current":
        return location
    return _resolve_traversable_ref(location, interaction.target)


def _remove_scheduled_binding(action: Action, *, ctx: VmPhaseCtx) -> None:
    dependencies = ctx.graph.find_edges(
        Selector(has_kind=Dependency, predecessor_id=action.uid, label="destination"),
    )
    for dependency in list(dependencies):
        ctx.graph.remove(dependency.uid, _ctx=ctx)
    ctx.graph.remove(action.uid, _ctx=ctx)


def _project_sandbox_interaction(
    location: SandboxLocation,
    *,
    graph: Graph,
    ctx: VmPhaseCtx,
    interaction: SandboxInteraction,
    source: str,
    sponsor_label: str,
    sponsor_kind: str,
    tags: set[str],
    contribution_kind: str = "interaction",
    event_contribution_key: str | None = None,
    projection_label: str | None = None,
    reuse_retained_binding: bool = False,
    static_event_binding: tuple[UUID, int, dict[str, Any]] | None = None,
    **hints: Any,
) -> Action | None:
    tag = _interaction_tag(interaction.label)
    if tag is None:
        return None
    action_label = _sandbox_interaction_action_label(
        location,
        source=source,
        sponsor_label=sponsor_label,
        interaction_label=projection_label or interaction.label,
    )
    existing = None
    target = None
    destination = None
    if reuse_retained_binding:
        existing = next(
            location.edges_out(Selector(has_kind=Action, label=action_label)),
            None,
        )
        if isinstance(existing, Action) and isinstance(existing.successor, TraversableNode):
            target = existing.successor
        elif isinstance(existing, Action):
            destination = next(
                graph.find_edges(
                    Selector(
                        has_kind=Dependency,
                        predecessor_id=existing.uid,
                        label="destination",
                        satisfied=False,
                    ),
                ),
                None,
            )
    if target is None:
        target = _interaction_target(location, interaction)
    if destination is not None and target is not None:
        existing.set_successor(target)
        destination.set_successor(target)
    requirement = destination.requirement if destination is not None else None
    if (
        target is None
        and requirement is None
        and reuse_retained_binding
        and not _graph_frozen_shape(graph)
    ):
        reference = interaction.target
        is_absolute = False
        if "." not in reference and isinstance(graph, StoryGraph) and graph.world is not None:
            template = graph.world.find_template(reference)
            is_absolute = template is not None and template.get_label() == reference
        if "." not in reference and not is_absolute and location.parent is not None:
            reference = f"{location.parent.path}.{reference}"
        requirement = Requirement(
            has_kind=TraversableNode,
            has_identifier=reference,
            authored_path=interaction.target,
            is_qualified="." in reference,
            is_absolute=is_absolute,
            provision_policy=ProvisionPolicy.ANY,
            hard_requirement=True,
        )
        if not Resolver.from_ctx(ctx).inspect_template_dependency_offers(
            requirement,
            _ctx=ctx,
        ):
            requirement = None
    if target is None and requirement is None:
        logger.warning(
            "Sandbox %s %r at %r has unresolved target %r; leaving it inert.",
            contribution_kind,
            interaction.label,
            location.get_label(),
            interaction.target,
        )
        return None
    if interaction.once and not reuse_retained_binding and has_visited(target, ctx=ctx):
        return None
    availability = list(interaction.availability)
    if static_event_binding is not None:
        sponsor_id, event_index, declaration = static_event_binding
        availability.append(
            Predicate(
                expr=(
                    "sandbox_static_scheduled_event_available("
                    f"{str(sponsor_id)!r}, {event_index!r}, {declaration!r})"
                )
            )
        )
    elif contribution_kind == "event":
        assert event_contribution_key is not None
        availability.append(
            Predicate(expr=f"sandbox_scheduled_event_available({event_contribution_key!r})")
        )
    if reuse_retained_binding:
        if isinstance(existing, Action):
            action = existing
            if action.successor_id == (target.uid if target is not None else None):
                action.availability = availability
                return action
            _remove_scheduled_binding(action, ctx=ctx)
    action = Action(
        registry=graph,
        label=action_label,
        predecessor_id=location.uid,
        successor_id=target.uid if target is not None else None,
        successor_ref=interaction.target if reuse_retained_binding else None,
        once=interaction.once if reuse_retained_binding else False,
        text=interaction.text,
        fallback_text=interaction.label,
        trigger_phase=Action.trigger_phase_from_activation(interaction.activation),
        return_phase=ResolutionPhase.PLANNING if interaction.return_to_location else None,
        availability=availability,
        effects=list(interaction.effects),
        journal_text=interaction.journal_text,
        tags={"dynamic", "sandbox", "interaction", tag, *tags},
        ui_hints=_sandbox_contribution_hints(
            location,
            source=source,
            contribution=contribution_kind,
            source_label=sponsor_label,
            source_kind=sponsor_kind,
            interaction=interaction.label,
            target=target.get_label() if target is not None else interaction.target,
            return_to_location=interaction.return_to_location,
            **hints,
        ),
    )
    if requirement is not None:
        Dependency(
            registry=graph,
            label="destination",
            predecessor_id=action.uid,
            requirement=requirement,
        )
    return action


def _time_owner(location: SandboxLocation) -> Any:
    for candidate in location.ancestors:
        if isinstance(candidate, SandboxScope):
            return candidate
    return location


def _tick_fragments(
    location: SandboxLocation,
    result: SandboxTickResult,
) -> list[ContentFragment]:
    fragments: list[ContentFragment] = []
    for event in result.events:
        if not event.observable or not event.text:
            continue
        source_id = event.source_id or location.uid
        fragments.append(
            ContentFragment(
                content=event.text,
                source_id=source_id,
                origin_id=source_id,
            )
        )
    return fragments


def _sandbox_time_advance(
    location: SandboxLocation,
    *,
    ctx: VmPhaseCtx,
    cost: SandboxTimeCost | None,
    inject_fragments: bool = True,
) -> SandboxTickResult:
    duration = _clock_policy(location).action_duration(cost)
    result = SandboxTickResult(requested=duration)
    if duration == 0:
        return result

    time_owner = _time_owner(location)
    charged_assets = _charged_assets(location)
    for _ in range(duration):
        clock_tick = advance_world_turn(time_owner, 1)
        ctx.invalidate_namespaces()
        result.elapsed += 1
        result.events.extend(
            do_sandbox_tick(
                location,
                ctx=ctx,
                clock_tick=clock_tick,
                charged_assets=charged_assets,
            )
        )
    if inject_fragments:
        ctx.injected_journal_fragments.extend(_tick_fragments(location, result))
    return result


def _returning_event_scene(call: Action) -> Scene | None:
    for candidate in (call.successor, *call.successor.ancestors):
        if isinstance(candidate, Scene):
            return candidate
    return None


def _returning_event_cost(call: Action) -> SandboxTimeCost | None:
    action_cost = None
    if isinstance(call.payload, dict) and "sandbox_time_cost" in call.payload:
        action_cost = _coerce_time_cost(call.payload["sandbox_time_cost"])
    scene = _returning_event_scene(call)
    scene_cost = (
        _coerce_time_cost(scene.locals["exit_time_cost"])
        if scene is not None and "exit_time_cost" in scene.locals
        else None
    )
    if action_cost is not None and scene_cost is not None and action_cost != scene_cost:
        raise ValueError(
            "Returning scheduled event has conflicting action and scene exit time costs",
        )
    return action_cost if action_cost is not None else scene_cost


def _block_entry_origin(block: Block, ctx: VmPhaseCtx) -> SandboxLocation | None:
    for edge_id in reversed(ctx.get_meta().get("call_stack_ids") or ()):
        call = ctx.graph.get(edge_id)
        if isinstance(call, Action) and isinstance(call.predecessor, SandboxLocation):
            origin = call.predecessor
            if _time_owner(origin) is _time_owner(block):
                return origin
            return None
    return None


def _charged_assets(location: SandboxLocation) -> list[Token]:
    graph = location.graph
    if graph is None:
        return []
    assets: list[Token] = []
    seen: set[object] = set()
    for item in graph.find_all():
        if not isinstance(item, Token) or not _token_has_field(item, "charge"):
            continue
        asset = cast(SandboxAssetSurface, item)
        charge = asset.charge
        if not isinstance(charge, ChargeFacet):
            continue
        if item.uid in seen:
            continue
        seen.add(item.uid)
        assets.append(item)
    return assets


def _asset_observable(location: SandboxLocation, asset: Token, ctx: VmPhaseCtx) -> bool:
    player_assets = _player_asset_holder(location)
    if player_assets is not None and asset in player_assets.assets.values():
        return True
    if (
        asset in location.assets.values()
        and not _projection_state(location, ctx).suppress_asset_affordances
    ):
        return True
    return any(asset in mob.assets.values() for mob in _present_mobs(location))


def _charge_event_text(asset: Token, charge: ChargeFacet) -> str:
    if charge.exhausted_text:
        return charge.exhausted_text
    surface = cast(SandboxAssetSurface, asset)
    if surface.light_source is not None:
        return f"The {_asset_name(surface)} flickers and goes out."
    return f"The {_asset_name(surface)} runs out of {charge.charge_name}."


def _visibility_rules(location: SandboxLocation) -> list[SandboxVisibilityRule]:
    rules: list[SandboxVisibilityRule] = []
    for scope in reversed(_sandbox_scopes(location)):
        rules.extend(scope.visibility_rules)
    rules.extend(location.visibility_rules)
    return rules


def _fixture_by_label(location: SandboxLocation, label: str) -> SandboxFixture | None:
    for fixture in location.fixtures:
        if fixture.label == label:
            return fixture
    return None


def _fixture_locked(location: SandboxLocation, label: str) -> bool:
    fixture = _fixture_by_label(location, label)
    return bool(fixture and fixture.locked)


def _fixture_open(location: SandboxLocation, label: str) -> bool:
    fixture = _fixture_by_label(location, label)
    return bool(fixture and fixture.open)


def _fixture_can_unlock(location: SandboxLocation, label: str) -> bool:
    fixture = _fixture_by_label(location, label)
    inventory = _sandbox_inventory(location)
    return bool(fixture and fixture.can_unlock(has_key=lambda key: key in inventory))


def _fixture_can_lock(location: SandboxLocation, label: str) -> bool:
    fixture = _fixture_by_label(location, label)
    inventory = _sandbox_inventory(location)
    return bool(fixture and fixture.can_lock(has_key=lambda key: key in inventory))


def _fixture_can_open(location: SandboxLocation, label: str) -> bool:
    fixture = _fixture_by_label(location, label)
    inventory = _sandbox_inventory(location)
    return bool(fixture and fixture.can_open(has_key=lambda key: key in inventory))


def _fixture_can_close(location: SandboxLocation, label: str) -> bool:
    fixture = _fixture_by_label(location, label)
    return bool(fixture and fixture.can_close())


def _fixture_can_receive_asset(
    location: SandboxLocation,
    fixture_label: str,
    asset_label: str,
) -> bool:
    fixture = _fixture_by_label(location, fixture_label)
    player_assets = _player_asset_holder(location)
    if fixture is None or player_assets is None:
        return False
    asset = player_assets.get_asset(asset_label)
    return bool(asset and fixture.can_receive_asset(asset, player_assets))


def _player_asset_holder(location: SandboxLocation) -> HasAssets | None:
    for candidate in location.ancestors:
        if isinstance(candidate, SandboxScope):
            return candidate.player_assets
    return None


def sandbox_player_assets(location: SandboxLocation) -> HasAssets | None:
    """Return the player-ready asset holder visible from ``location``."""
    return _player_asset_holder(location)


def _sandbox_assets(holder: HasAssets) -> list[tuple[str, Token]]:
    """Select sandbox token surfaces while retaining other member sources."""
    return sorted((label, asset) for label, asset in holder.assets.items()
                  if isinstance(asset, Token)
                  and isinstance(asset.reference_singleton, SandboxAssetDefinition))


def _asset_inventory(holder: HasAssets | None) -> set[str]:
    if holder is None:
        return set()
    labels: set[str] = set()
    for key, asset in holder.assets.items():
        labels.add(str(key))
        if isinstance(asset, Token):
            labels.add(asset.token_from)
        label = asset.get_label()
        if label:
            labels.add(str(label))
    return labels


def _holder_has_lit_light_source(holder: HasAssets | None) -> bool:
    if holder is None:
        return False
    return any(_asset_illuminates(asset) for _, asset in _sandbox_assets(holder))


def _location_lit(location: SandboxLocation) -> bool:
    if location.light:
        return True
    return bool(location.locals.get("light", False))


def _visibility_ns(location: SandboxLocation, ctx: VmPhaseCtx) -> dict[str, Any]:
    player_assets = _player_asset_holder(location)
    ns = dict(ctx.get_ns(location))
    ns.update(
        {
            "location": location,
            "player_assets": player_assets,
            "sandbox_location_lit": _location_lit(location),
            "sandbox_has_lit_light_source": lambda: _holder_has_lit_light_source(
                player_assets
            ),
        }
    )
    return ns


def _projection_state(location: SandboxLocation, ctx: VmPhaseCtx) -> SandboxProjectionState:
    state = SandboxProjectionState()
    ns = _visibility_ns(location, ctx)
    for rule in _visibility_rules(location):
        if rule.active_in(ns):
            state = rule.apply_to(state)
    if state.journal_text is None and state.suppress_location_description:
        state.journal_text = location.dark_text
    return state


def sandbox_projection_state(
    location: SandboxLocation,
    ctx: VmPhaseCtx,
) -> SandboxProjectionState:
    """Return the disclosed projection state for ``location`` in ``ctx``."""
    return _projection_state(location, ctx)


def _selected_payload(ctx: VmPhaseCtx) -> Any:
    return ctx.selected_payload


def _selected_sandbox_time_cost(ctx: VmPhaseCtx) -> SandboxTimeCost | None:
    payload = _selected_payload(ctx)
    if isinstance(payload, dict) and "sandbox_time_cost" in payload:
        return _coerce_time_cost(payload["sandbox_time_cost"])
    if isinstance(payload, dict) and "sandbox_interaction_time_cost" in payload:
        return _coerce_time_cost(payload["sandbox_interaction_time_cost"])
    selected_edge = ctx.selected_edge
    if not isinstance(selected_edge, Action):
        return None
    if "sandbox" not in (selected_edge.tags or set()):
        return None
    ui_hints = selected_edge.ui_hints
    kind = str(
        ui_hints.contribution if ui_hints and ui_hints.contribution else "local_action"
    )
    return SandboxTimeCost(kind=kind)


def _sandbox_inventory(location: SandboxLocation) -> set[str]:
    return _asset_inventory(_player_asset_holder(location))


def _player_asset(location: SandboxLocation, asset_label: str) -> Token | None:
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        return None
    return player_assets.get_asset(asset_label)


def _player_asset_container(
    location: SandboxLocation,
    container_label: str,
) -> ContainerFacet | None:
    asset = _player_asset(location, container_label)
    if asset is None:
        return None
    container = asset.container
    if container is not None:
        container.bind_asset_owner(asset)
    return container


def _take_asset(location: SandboxLocation, asset_label: str) -> Token:
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    return AssetTransactionManager().give_asset(location, player_assets, asset_label)


def _drop_asset(location: SandboxLocation, asset_label: str) -> Token:
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    return AssetTransactionManager().give_asset(player_assets, location, asset_label)


def _put_asset_in_fixture(
    location: SandboxLocation,
    fixture_label: str,
    asset_label: str,
) -> Token:
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    fixture = location.fixture_by_label(fixture_label)
    return AssetTransactionManager().give_asset(player_assets, fixture, asset_label)


def _take_asset_from_fixture(
    location: SandboxLocation,
    fixture_label: str,
    asset_label: str,
) -> Token:
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    fixture = location.fixture_by_label(fixture_label)
    return AssetTransactionManager().give_asset(fixture, player_assets, asset_label)


def _asset_container_can_receive(
    location: SandboxLocation,
    container_label: str,
    asset_label: str,
) -> bool:
    container = _player_asset_container(location, container_label)
    asset = _player_asset(location, asset_label)
    return bool(container and asset and container.can_receive_asset(asset))


def _put_asset_in_asset_container(
    location: SandboxLocation,
    container_label: str,
    asset_label: str,
) -> Token:
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    container = _player_asset_container(location, container_label)
    if container is None:
        raise ValueError(f"Asset {container_label!r} is not a container")
    return AssetTransactionManager().give_asset(player_assets, container, asset_label)


def _take_asset_from_asset_container(
    location: SandboxLocation,
    container_label: str,
    asset_label: str,
) -> Token:
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    container = _player_asset_container(location, container_label)
    if container is None:
        raise ValueError(f"Asset {container_label!r} is not a container")
    return AssetTransactionManager().give_asset(container, player_assets, asset_label)


def _set_asset_container_open(
    location: SandboxLocation,
    container_label: str,
    is_open: bool,
) -> Token:
    asset = _player_asset(location, container_label)
    if asset is None:
        raise KeyError(container_label)
    container = asset.container
    if container is None:
        raise ValueError(f"Asset {container_label!r} is not a container")
    if is_open:
        container.open()
    else:
        container.close()
    return asset


def _set_asset_lit(location: SandboxLocation, asset_label: str, lit: bool) -> Token:
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    asset = player_assets.get_asset(asset_label)
    if asset is None:
        raise KeyError(asset_label)
    if asset.switchable is None:
        raise ValueError(f"Asset {asset_label!r} is not switchable")
    if lit:
        surface = cast(SandboxAssetSurface, asset)
        charge = surface.charge
        if isinstance(charge, ChargeFacet) and charge.current <= 0:
            raise ValueError(f"Asset {asset_label!r} has no charge")
        surface.switchable.switch_on(surface)
    else:
        asset.switchable.switch_off(asset)
    return asset


def _set_mob_state(
    location: SandboxLocation,
    mob_label: str,
    state_key: str,
    value: Any,
) -> Any:
    mob = _mob_by_label(location, mob_label)
    if mob is None:
        raise KeyError(mob_label)
    return mob.set_state_value(state_key, value)


def _mob_can_receive_asset(
    location: SandboxLocation,
    mob_label: str,
    asset_label: str,
) -> bool:
    mob = _mob_by_label(location, mob_label)
    player_assets = _player_asset_holder(location)
    if mob is None or player_assets is None:
        return False
    if not _mob_present_at_location(location, mob):
        return False
    asset = player_assets.get_asset(asset_label)
    return bool(asset and mob.can_receive_asset(asset, player_assets))


def _mob_can_give_asset(
    location: SandboxLocation,
    mob_label: str,
    asset_label: str,
) -> bool:
    mob = _mob_by_label(location, mob_label)
    player_assets = _player_asset_holder(location)
    if mob is None or player_assets is None:
        return False
    if not _mob_present_at_location(location, mob):
        return False
    asset = mob.get_asset(asset_label)
    return bool(asset and mob.can_give_asset(asset, player_assets))


def _give_asset_to_mob(
    location: SandboxLocation,
    mob_label: str,
    asset_label: str,
) -> Token:
    mob = _mob_by_label(location, mob_label)
    if mob is None:
        raise KeyError(mob_label)
    if not _mob_present_at_location(location, mob):
        raise ValueError(
            f"Mob {mob_label!r} is not present at {location.get_label()!r}"
        )
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    return AssetTransactionManager().give_asset(player_assets, mob, asset_label)


def _take_asset_from_mob(
    location: SandboxLocation,
    mob_label: str,
    asset_label: str,
) -> Token:
    mob = _mob_by_label(location, mob_label)
    if mob is None:
        raise KeyError(mob_label)
    if not _mob_present_at_location(location, mob):
        raise ValueError(
            f"Mob {mob_label!r} is not present at {location.get_label()!r}"
        )
    player_assets = _player_asset_holder(location)
    if player_assets is None:
        raise ValueError("sandbox location has no player asset holder")
    return AssetTransactionManager().give_asset(mob, player_assets, asset_label)


@on_gather_ns(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def contribute_sandbox_inventory_helpers(*, caller, ctx, **_kw):
    """Publish sandbox runtime values and helpers for authored predicates."""
    if not isinstance(caller, SandboxLocation):
        return None
    inventory = frozenset(_sandbox_inventory(caller))
    return {
        "world_time": current_world_time(caller),
        "sandbox_wait_matches": lambda text, duration, scope: (
            caller.auto_provision and _nearest_wait_enabled(caller)
            and _nearest_wait_text(caller) == text
            and _nearest_wait_turn_delta(caller) == duration
            and _sandbox_scope_label(caller) == scope
        ),
        "sandbox_inventory": inventory,
        "sandbox_has_key": lambda key: str(key) in inventory,
        "sandbox_fixture_locked": lambda label: _fixture_locked(caller, str(label)),
        "sandbox_fixture_open": lambda label: _fixture_open(caller, str(label)),
        "sandbox_fixture_can_unlock": lambda label: _fixture_can_unlock(
            caller,
            str(label),
        ),
        "sandbox_fixture_can_lock": lambda label: _fixture_can_lock(
            caller,
            str(label),
        ),
        "sandbox_fixture_can_open": lambda label: _fixture_can_open(
            caller,
            str(label),
        ),
        "sandbox_fixture_can_close": lambda label: _fixture_can_close(
            caller,
            str(label),
        ),
        "sandbox_scheduled_event_available": (
            lambda contribution_key: _scheduled_event_is_live(
                caller,
                ctx=ctx,
                contribution_key=str(contribution_key),
            )
        ),
        "sandbox_static_scheduled_event_available": (
            lambda sponsor_id, event_index, declaration: _static_scheduled_event_is_live(
                caller,
                ctx=ctx,
                sponsor_id=UUID(str(sponsor_id)),
                event_index=int(event_index),
                declaration=cast(Mapping[str, Any], declaration),
            )
        ),
        "sandbox_fixture_can_receive_asset": (
            lambda fixture_label, asset_label: _fixture_can_receive_asset(
                caller,
                str(fixture_label),
                str(asset_label),
            )
        ),
        "sandbox_take_asset": lambda asset_label: _take_asset(caller, str(asset_label)),
        "sandbox_drop_asset": lambda asset_label: _drop_asset(caller, str(asset_label)),
        "sandbox_put_asset_in_fixture": (
            lambda fixture_label, asset_label: _put_asset_in_fixture(
                caller,
                str(fixture_label),
                str(asset_label),
            )
        ),
        "sandbox_take_asset_from_fixture": (
            lambda fixture_label, asset_label: _take_asset_from_fixture(
                caller,
                str(fixture_label),
                str(asset_label),
            )
        ),
        "sandbox_asset_container_can_receive": (
            lambda container_label, asset_label: _asset_container_can_receive(
                caller,
                str(container_label),
                str(asset_label),
            )
        ),
        "sandbox_put_asset_in_asset_container": (
            lambda container_label, asset_label: _put_asset_in_asset_container(
                caller,
                str(container_label),
                str(asset_label),
            )
        ),
        "sandbox_take_asset_from_asset_container": (
            lambda container_label, asset_label: _take_asset_from_asset_container(
                caller,
                str(container_label),
                str(asset_label),
            )
        ),
        "sandbox_set_asset_container_open": (
            lambda container_label, is_open: _set_asset_container_open(
                caller,
                str(container_label),
                bool(is_open),
            )
        ),
        "sandbox_turn_on_asset": lambda asset_label: _set_asset_lit(
            caller,
            str(asset_label),
            True,
        ),
        "sandbox_turn_off_asset": lambda asset_label: _set_asset_lit(
            caller,
            str(asset_label),
            False,
        ),
        "sandbox_set_mob_state": lambda mob_label, state_key, value: _set_mob_state(
            caller,
            str(mob_label),
            str(state_key),
            value,
        ),
        "sandbox_mob_can_receive_asset": (
            lambda mob_label, asset_label: _mob_can_receive_asset(
                caller,
                str(mob_label),
                str(asset_label),
            )
        ),
        "sandbox_mob_can_give_asset": (
            lambda mob_label, asset_label: _mob_can_give_asset(
                caller,
                str(mob_label),
                str(asset_label),
            )
        ),
        "sandbox_give_asset_to_mob": (
            lambda mob_label, asset_label: _give_asset_to_mob(
                caller,
                str(mob_label),
                str(asset_label),
            )
        ),
        "sandbox_take_asset_from_mob": (
            lambda mob_label, asset_label: _take_asset_from_mob(
                caller,
                str(mob_label),
                str(asset_label),
            )
        ),
    }


@on_provision(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def project_sandbox_location_links(*, caller, ctx, **_kw):
    """Project sandbox location links into ordinary dynamic movement actions."""
    if not isinstance(caller, SandboxLocation):
        return None
    if not caller.auto_provision:
        return None
    graph = caller.graph
    if graph is None or _graph_frozen_shape(graph):
        return None

    _clear_dynamic_sandbox_actions(caller, action_kind="movement", ctx=ctx)

    for raw_direction, link in sorted(caller.links.items()):
        exit_spec = _exit_spec(link)
        direction = normalize_sandbox_direction(raw_direction)
        if exit_spec.kind == "message":
            Action(
                registry=graph,
                label=f"sandbox_move_{caller.get_label()}_{raw_direction}",
                predecessor_id=caller.uid,
                successor_id=caller.uid,
                text=_message_exit_text(raw_direction, exit_spec),
                payload=_sandbox_action_payload("movement"),
                journal_text=exit_spec.journal_text or "",
                tags={"dynamic", "sandbox", "movement"},
                ui_hints=_sandbox_contribution_hints(
                    caller,
                    source="sandbox_link",
                    contribution="movement",
                    source_label=caller.get_label(),
                    source_kind="location",
                    direction=direction,
                    raw_direction=raw_direction,
                    kind="message",
                ),
            )
            continue
        if exit_spec.target is None:
            continue
        target = _resolve_location_ref(caller, exit_spec.target)
        if target is None:
            continue
        if _has_manual_link_action(caller, target=target):
            continue
        availability = []
        if exit_spec.through:
            availability.append(
                Predicate(expr=f"sandbox_fixture_open({exit_spec.through!r})")
            )
        Action(
            registry=graph,
            label=f"sandbox_move_{caller.get_label()}_{raw_direction}",
            predecessor_id=caller.uid,
            successor_id=target.uid,
            text=_movement_text(raw_direction, target, exit_spec),
            payload=_sandbox_action_payload("movement"),
            availability=availability,
            tags={"dynamic", "sandbox", "movement", *_plate_tags(target)},
            ui_hints=_sandbox_contribution_hints(
                caller,
                source="sandbox_link",
                contribution="movement",
                source_label=caller.get_label(),
                source_kind="location",
                direction=direction,
                raw_direction=raw_direction,
                target=target.get_label(),
                through=exit_spec.through,
            ),
        )
    return None


@on_provision(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def project_sandbox_map_travel(*, caller, ctx, **_kw):
    """Project travel to every location claiming a region on this plate.

    The plate's regions are the fanout: a region with no claimant simply has no
    choice behind it, which is what leaves its hitbox inert, and a location
    claiming a region on some other plate is not reached from here. Neither the
    map nor the location consults the other's geometry.

    A claim establishes a possible route. Ordinary successor admission evaluates
    the destination's availability in its own namespace, so a closed destination
    remains a disclosed or hidden unavailable choice according to Story policy.
    """

    if not isinstance(caller, SandboxLocation):
        return None
    if caller.map is None or not caller.auto_provision:
        return None
    graph = caller.graph
    if graph is None or _graph_frozen_shape(graph):
        return None

    _clear_dynamic_sandbox_actions(caller, action_kind="map_travel", ctx=ctx)

    plate = caller.map
    for region in sorted(plate.regions):
        claim = f"{plate.name}:{region}"
        claimants = _locations_claiming(graph, claim)
        if len(claimants) > 1:
            # Two places cannot share one hitbox: whichever the client picked
            # would be arbitrary, and the reader would have no way to see that
            # a choice was dropped. Leave the region unclaimed and say so.
            logger.warning(
                "Sandbox map region %r on plate %r is claimed by %s; "
                "leaving it inert. At most one location may claim a region.",
                region,
                plate.name,
                ", ".join(sorted(node.get_label() for node in claimants)),
            )
            continue
        for target in claimants:
            if target is caller:
                continue
            manual = _manual_link_actions(caller, target=target)
            if len(manual) > 1:
                # Same rule as two locations claiming one region: an ambiguous
                # hitbox is left inert rather than awarded to whichever edge
                # iteration happened to yield first.
                logger.warning(
                    "Sandbox map region %r on plate %r has %d authored routes "
                    "to %r (%s); leaving it inert. Give the region one "
                    "claimant.",
                    region,
                    plate.name,
                    len(manual),
                    target.get_label(),
                    ", ".join(sorted(edge.get_label() for edge in manual)),
                )
                continue
            if manual:
                # An authored action already offers this travel. Tag it rather
                # than generating a rival, so the region binds to the choice the
                # reader actually sees instead of going inert.
                manual[0].tags |= _plate_tags(target)
                continue
            Action(
                registry=graph,
                label=f"sandbox_map_{caller.get_label()}_{region}_{target.get_label()}",
                predecessor_id=caller.uid,
                successor_id=target.uid,
                text=f"Go to {target.location_name or target.get_label()}",
                payload=_sandbox_action_payload("movement"),
                tags={
                    "dynamic",
                    "sandbox",
                    "movement",
                    "map_travel",
                    *_plate_tags(target),
                },
                ui_hints=_sandbox_contribution_hints(
                    caller,
                    source="sandbox_map",
                    contribution="movement",
                    source_label=caller.get_label(),
                    source_kind="location",
                    target=target.get_label(),
                    plate=plate.name,
                    region=region,
                ),
            )
    return None


def _locations_claiming(graph: Graph, claim: str) -> list[SandboxLocation]:
    """Return locations claiming ``claim``, in stable label order."""

    claimants = [
        node
        for node in graph.find_all(Selector(has_kind=SandboxLocation))
        if isinstance(node, SandboxLocation) and claim in node.plates
    ]
    return sorted(claimants, key=lambda node: node.get_label())


def _project_location_asset_actions(
    location: SandboxLocation,
    *,
    graph: Graph,
    ctx: VmPhaseCtx,
) -> None:
    for asset_label, asset in _sandbox_assets(location):
        asset_name = _asset_name(asset)
        _project_asset_interactions(
            location,
            graph=graph,
            ctx=ctx,
            asset=asset,
            asset_label=asset_label,
            possession="location",
        )
        if _asset_portable(asset):
            Action(
                registry=graph,
                label=f"sandbox_take_{location.get_label()}_{asset_label}",
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=f"Take {asset_name}",
                effects=[Effect(expr=f"sandbox_take_asset({asset_label!r})")],
                journal_text=_asset_take_text(asset),
                tags={"dynamic", "sandbox", "asset", "take"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_asset",
                    contribution="take",
                    source_label=asset_label,
                    source_kind="asset",
                    verb="take",
                    asset=asset_label,
                ),
            )
        read_text = _asset_read_text(asset)
        if read_text:
            Action(
                registry=graph,
                label=f"sandbox_read_{location.get_label()}_{asset_label}",
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=f"Read {asset_name}",
                journal_text=read_text,
                tags={"dynamic", "sandbox", "asset", "read"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_asset",
                    contribution="read",
                    source_label=asset_label,
                    source_kind="asset",
                    verb="read",
                    asset=asset_label,
                ),
            )


def _project_carried_asset_actions(
    location: SandboxLocation,
    *,
    graph: Graph,
    ctx: VmPhaseCtx,
    player_assets: HasAssets,
    projection_state: SandboxProjectionState,
) -> None:
    for asset_label, asset in _sandbox_assets(player_assets):
        asset_name = _asset_name(asset)
        if _asset_is_switchable(asset):
            lit = _asset_lit(asset)
            if not lit and not _asset_can_switch_on(asset):
                continue
            Action(
                registry=graph,
                label=f"sandbox_light_{location.get_label()}_{asset_label}",
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=f"Turn {'off' if lit else 'on'} {asset_name}",
                effects=[
                    Effect(
                        expr=(
                            f"sandbox_turn_off_asset({asset_label!r})"
                            if lit
                            else f"sandbox_turn_on_asset({asset_label!r})"
                        )
                    )
                ],
                journal_text=(
                    _asset_turn_off_text(asset) if lit else _asset_turn_on_text(asset)
                ),
                tags={"dynamic", "sandbox", "asset", "light"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_asset",
                    contribution="light",
                    source_label=asset_label,
                    source_kind="asset",
                    verb="turn_off" if lit else "turn_on",
                    asset=asset_label,
                ),
            )
        if _asset_is_container(asset):
            is_open = asset.container.is_open
            Action(
                registry=graph,
                label=f"sandbox_container_toggle_{location.get_label()}_{asset_label}",
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=_asset_container_action_text(asset),
                effects=[
                    Effect(
                        expr=(
                            f"sandbox_set_asset_container_open({asset_label!r}, False)"
                            if is_open
                            else f"sandbox_set_asset_container_open({asset_label!r}, True)"
                        )
                    )
                ],
                journal_text=(
                    _asset_container_close_text(asset)
                    if is_open
                    else _asset_container_open_text(asset)
                ),
                tags={"dynamic", "sandbox", "asset", "container"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_asset",
                    contribution="container",
                    source_label=asset_label,
                    source_kind="asset",
                    verb="close" if is_open else "open",
                    asset=asset_label,
                ),
            )
        if projection_state.suppress_asset_affordances:
            continue
        _project_asset_interactions(
            location,
            graph=graph,
            ctx=ctx,
            asset=asset,
            asset_label=asset_label,
            possession="carried",
        )
        read_text = _asset_read_text(asset)
        if read_text:
            Action(
                registry=graph,
                label=f"sandbox_read_{location.get_label()}_{asset_label}",
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=f"Read {asset_name}",
                journal_text=read_text,
                tags={"dynamic", "sandbox", "asset", "read"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_asset",
                    contribution="read",
                    source_label=asset_label,
                    source_kind="asset",
                    verb="read",
                    asset=asset_label,
                ),
            )
        Action(
            registry=graph,
            label=f"sandbox_drop_{location.get_label()}_{asset_label}",
            predecessor_id=location.uid,
            successor_id=location.uid,
            text=f"Drop {asset_name}",
            effects=[Effect(expr=f"sandbox_drop_asset({asset_label!r})")],
            journal_text=_asset_drop_text(asset),
            tags={"dynamic", "sandbox", "asset", "drop"},
            ui_hints=_sandbox_contribution_hints(
                location,
                source="sandbox_asset",
                contribution="drop",
                source_label=asset_label,
                source_kind="asset",
                verb="drop",
                asset=asset_label,
            ),
        )


def _project_asset_interactions(
    location: SandboxLocation,
    *,
    graph: Graph,
    ctx: VmPhaseCtx,
    asset: SandboxAssetSurface,
    asset_label: str,
    possession: str,
) -> None:
    for interaction in asset.interactions:
        _project_sandbox_interaction(
            location,
            graph=graph,
            ctx=ctx,
            interaction=interaction,
            source="sandbox_asset",
            sponsor_label=asset_label,
            sponsor_kind="asset",
            tags={"asset"},
            asset=asset_label,
            possession=possession,
        )


def _project_fixture_interactions(
    location: SandboxLocation,
    *,
    graph: Graph,
    ctx: VmPhaseCtx,
    fixture: SandboxFixture,
) -> None:
    for interaction in fixture.interactions:
        _project_sandbox_interaction(
            location,
            graph=graph,
            ctx=ctx,
            interaction=interaction,
            source="sandbox_fixture",
            sponsor_label=fixture.label,
            sponsor_kind="fixture",
            tags={"fixture"},
            fixture=fixture.label,
        )


def _project_fixture_container_actions(
    location: SandboxLocation,
    *,
    graph: Graph,
    player_assets: HasAssets,
) -> None:
    for fixture in location.fixtures:
        if fixture.container is None:
            continue
        for asset_label, asset in _sandbox_assets(player_assets):
            asset_name = _asset_name(asset)
            Action(
                registry=graph,
                label=(
                    f"sandbox_put_{location.get_label()}_{asset_label}_"
                    f"in_{fixture.label}"
                ),
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=f"Put {asset_name} in {fixture.name or fixture.label}",
                availability=[
                    Predicate(
                        expr=(
                            "sandbox_fixture_can_receive_asset("
                            f"{fixture.label!r}, {asset_label!r})"
                        )
                    )
                ],
                effects=[
                    Effect(
                        expr=(
                            f"sandbox_put_asset_in_fixture({fixture.label!r}, "
                            f"{asset_label!r})"
                        )
                    )
                ],
                journal_text="Done.",
                tags={"dynamic", "sandbox", "asset", "container", "put"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_fixture",
                    contribution="put",
                    source_label=fixture.label,
                    source_kind="fixture",
                    asset=asset_label,
                    target=fixture.label,
                ),
            )
        if not fixture.container_accessible():
            continue
        for asset_label, asset in _sandbox_assets(fixture):
            asset_name = _asset_name(asset)
            Action(
                registry=graph,
                label=(
                    f"sandbox_take_{location.get_label()}_{asset_label}_"
                    f"from_{fixture.label}"
                ),
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=f"Take {asset_name} from {fixture.name or fixture.label}",
                effects=[
                    Effect(
                        expr=(
                            f"sandbox_take_asset_from_fixture({fixture.label!r}, "
                            f"{asset_label!r})"
                        )
                    )
                ],
                journal_text=_asset_take_text(asset),
                tags={"dynamic", "sandbox", "asset", "container", "take"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_fixture",
                    contribution="take_from_container",
                    source_label=fixture.label,
                    source_kind="fixture",
                    asset=asset_label,
                    target=fixture.label,
                ),
            )


def _project_asset_container_actions(
    location: SandboxLocation,
    *,
    graph: Graph,
    player_assets: HasAssets,
) -> None:
    for container_label, container_asset in _sandbox_assets(player_assets):
        container = container_asset.container
        if container is None:
            continue
        container.bind_asset_owner(container_asset)
        for asset_label, asset in _sandbox_assets(player_assets):
            if asset_label == container_label:
                continue
            asset_name = _asset_name(asset)
            container_name = _asset_name(container_asset)
            Action(
                registry=graph,
                label=(
                    f"sandbox_put_{location.get_label()}_{asset_label}_"
                    f"in_{container_label}"
                ),
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=f"Put {asset_name} in {container_name}",
                availability=[
                    Predicate(
                        expr=(
                            "sandbox_asset_container_can_receive("
                            f"{container_label!r}, {asset_label!r})"
                        )
                    )
                ],
                effects=[
                    Effect(
                        expr=(
                            "sandbox_put_asset_in_asset_container("
                            f"{container_label!r}, {asset_label!r})"
                        )
                    )
                ],
                journal_text="Done.",
                tags={"dynamic", "sandbox", "asset", "container", "put"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_asset",
                    contribution="put",
                    source_label=container_label,
                    source_kind="asset",
                    asset=asset_label,
                    target=container_label,
                ),
            )
        if not container.is_open:
            continue
        for asset_label, asset in _sandbox_assets(container):
            asset_name = _asset_name(asset)
            container_name = _asset_name(container_asset)
            Action(
                registry=graph,
                label=(
                    f"sandbox_take_{location.get_label()}_{asset_label}_"
                    f"from_{container_label}"
                ),
                predecessor_id=location.uid,
                successor_id=location.uid,
                text=f"Take {asset_name} from {container_name}",
                effects=[
                    Effect(
                        expr=(
                            "sandbox_take_asset_from_asset_container("
                            f"{container_label!r}, {asset_label!r})"
                        )
                    )
                ],
                journal_text=_asset_take_text(asset),
                tags={"dynamic", "sandbox", "asset", "container", "take"},
                ui_hints=_sandbox_contribution_hints(
                    location,
                    source="sandbox_asset",
                    contribution="take_from_container",
                    source_label=container_label,
                    source_kind="asset",
                    asset=asset_label,
                    target=container_label,
                ),
            )


def _project_mob_asset_actions(
    location: SandboxLocation,
    *,
    graph: Graph,
    mob: SandboxMob,
    player_assets: HasAssets,
) -> None:
    mob_label = mob.get_label()
    if not mob_label:
        return
    mob_name = mob.name or mob_label
    for asset_label, asset in _sandbox_assets(player_assets):
        asset_name = _asset_name(asset)
        Action(
            registry=graph,
            label=f"sandbox_give_{location.get_label()}_{asset_label}_to_{mob_label}",
            predecessor_id=location.uid,
            successor_id=location.uid,
            text=f"Give {asset_name} to {mob_name}",
            availability=[
                Predicate(
                    expr=(
                        "sandbox_mob_can_receive_asset("
                        f"{mob_label!r}, {asset_label!r})"
                    )
                )
            ],
            effects=[
                Effect(
                    expr=(
                        f"sandbox_give_asset_to_mob({mob_label!r}, "
                        f"{asset_label!r})"
                    )
                )
            ],
            journal_text="Done.",
            tags={"dynamic", "sandbox", "mob", "give"},
            ui_hints=_sandbox_contribution_hints(
                location,
                source="sandbox_mob",
                contribution="give_to_mob",
                source_label=mob_label,
                source_kind="mob",
                mob=mob_label,
                asset=asset_label,
                target=mob_label,
            ),
        )
    for asset_label, asset in _sandbox_assets(mob):
        asset_name = _asset_name(asset)
        Action(
            registry=graph,
            label=f"sandbox_take_{location.get_label()}_{asset_label}_from_{mob_label}",
            predecessor_id=location.uid,
            successor_id=location.uid,
            text=f"Take {asset_name} from {mob_name}",
            availability=[
                Predicate(
                    expr=(
                        "sandbox_mob_can_give_asset("
                        f"{mob_label!r}, {asset_label!r})"
                    )
                )
            ],
            effects=[
                Effect(
                    expr=(
                        f"sandbox_take_asset_from_mob({mob_label!r}, "
                        f"{asset_label!r})"
                    )
                )
            ],
            journal_text=_asset_take_text(asset),
            tags={"dynamic", "sandbox", "mob", "take"},
            ui_hints=_sandbox_contribution_hints(
                location,
                source="sandbox_mob",
                contribution="take_from_mob",
                source_label=mob_label,
                source_kind="mob",
                mob=mob_label,
                asset=asset_label,
                target=mob_label,
            ),
        )


@on_provision(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def project_sandbox_asset_actions(*, caller, ctx, **_kw):
    """Project present and carried assets into ordinary sandbox actions."""
    if not isinstance(caller, SandboxLocation):
        return None
    if not caller.auto_provision:
        return None
    graph = caller.graph
    if graph is None or _graph_frozen_shape(graph):
        return None

    _clear_dynamic_sandbox_actions(caller, action_kind="asset", ctx=ctx)
    projection_state = _projection_state(caller, ctx)

    if not projection_state.suppress_asset_affordances:
        _project_location_asset_actions(caller, graph=graph, ctx=ctx)

    player_assets = _player_asset_holder(caller)
    if player_assets is None:
        return None
    _project_carried_asset_actions(
        caller,
        graph=graph,
        ctx=ctx,
        player_assets=player_assets,
        projection_state=projection_state,
    )
    _project_asset_container_actions(caller, graph=graph, player_assets=player_assets)
    if projection_state.suppress_asset_affordances:
        return None

    _project_fixture_container_actions(caller, graph=graph, player_assets=player_assets)
    return None


@on_provision(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def project_sandbox_unlocks(*, caller, ctx, **_kw):
    """Project locked local objects into ordinary unlock actions."""
    if not isinstance(caller, SandboxLocation):
        return None
    if not caller.auto_provision:
        return None
    graph = caller.graph
    if graph is None or _graph_frozen_shape(graph):
        return None

    _clear_dynamic_sandbox_actions(caller, action_kind="unlock", ctx=ctx)
    _clear_dynamic_sandbox_actions(caller, action_kind="lock", ctx=ctx)
    if _projection_state(caller, ctx).suppress_fixture_affordances:
        return None

    for fixture in caller.fixtures:
        if not fixture.lockable:
            continue
        if fixture.locked:
            Action(
                registry=graph,
                label=f"sandbox_unlock_{caller.get_label()}_{fixture.label}",
                predecessor_id=caller.uid,
                successor_id=caller.uid,
                text=fixture.action_text(),
                availability=[
                    Predicate(expr=f"sandbox_fixture_can_unlock({fixture.label!r})")
                ],
                effects=[Effect(expr=f"_s.unlock_fixture({fixture.label!r})")],
                journal_text=fixture.unlock_text,
                tags={"dynamic", "sandbox", "unlock"},
                ui_hints=_sandbox_contribution_hints(
                    caller,
                    source="sandbox_fixture",
                    contribution="unlock",
                    source_label=fixture.label,
                    source_kind="fixture",
                    target=fixture.label,
                    key=fixture.key,
                ),
            )
            continue
        Action(
            registry=graph,
            label=f"sandbox_lock_{caller.get_label()}_{fixture.label}",
            predecessor_id=caller.uid,
            successor_id=caller.uid,
            text=fixture.lock_text_label(),
            availability=[
                Predicate(expr=f"sandbox_fixture_can_lock({fixture.label!r})")
            ],
            effects=[Effect(expr=f"_s.lock_fixture({fixture.label!r})")],
            journal_text=fixture.lock_text,
            tags={"dynamic", "sandbox", "lock"},
            ui_hints=_sandbox_contribution_hints(
                caller,
                source="sandbox_fixture",
                contribution="lock",
                source_label=fixture.label,
                source_kind="fixture",
                target=fixture.label,
                key=fixture.key,
            ),
        )
    return None


@on_provision(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def project_sandbox_fixture_actions(*, caller, ctx, **_kw):
    """Project openable local fixtures into ordinary sandbox actions."""
    if not isinstance(caller, SandboxLocation):
        return None
    if not caller.auto_provision:
        return None
    graph = caller.graph
    if graph is None or _graph_frozen_shape(graph):
        return None

    _clear_dynamic_sandbox_actions(caller, action_kind="fixture", ctx=ctx)
    if _projection_state(caller, ctx).suppress_fixture_affordances:
        return None

    for fixture in caller.fixtures:
        _project_fixture_interactions(caller, graph=graph, ctx=ctx, fixture=fixture)
        if fixture.openable is None:
            continue
        if fixture.open:
            Action(
                registry=graph,
                label=f"sandbox_close_{caller.get_label()}_{fixture.label}",
                predecessor_id=caller.uid,
                successor_id=caller.uid,
                text=fixture.close_text_label(),
                availability=[
                    Predicate(expr=f"sandbox_fixture_can_close({fixture.label!r})")
                ],
                effects=[Effect(expr=f"_s.close_fixture({fixture.label!r})")],
                journal_text=fixture.close_text,
                tags={"dynamic", "sandbox", "fixture", "close"},
                ui_hints=_sandbox_contribution_hints(
                    caller,
                    source="sandbox_fixture",
                    contribution="close",
                    source_label=fixture.label,
                    source_kind="fixture",
                    target=fixture.label,
                ),
            )
            continue
        Action(
            registry=graph,
            label=f"sandbox_open_{caller.get_label()}_{fixture.label}",
            predecessor_id=caller.uid,
            successor_id=caller.uid,
            text=fixture.open_text_label(),
            availability=[Predicate(expr=f"sandbox_fixture_can_open({fixture.label!r})")],
            effects=[Effect(expr=f"_s.open_fixture({fixture.label!r})")],
            journal_text=fixture.open_text,
            tags={"dynamic", "sandbox", "fixture", "open"},
            ui_hints=_sandbox_contribution_hints(
                caller,
                source="sandbox_fixture",
                contribution="open",
                source_label=fixture.label,
                source_kind="fixture",
                target=fixture.label,
            ),
        )
    return None


@on_provision(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def project_sandbox_mob_actions(*, caller, ctx, **_kw):
    """Project present mob affordances into ordinary sandbox actions."""
    if not isinstance(caller, SandboxLocation):
        return None
    if not caller.auto_provision:
        return None
    graph = caller.graph
    if graph is None or _graph_frozen_shape(graph):
        return None

    _clear_dynamic_sandbox_actions(caller, action_kind="mob", ctx=ctx)
    if _projection_state(caller, ctx).suppress_location_description:
        return None

    player_assets = _player_asset_holder(caller)
    for mob in _present_mobs(caller):
        if player_assets is not None:
            _project_mob_asset_actions(
                caller,
                graph=graph,
                mob=mob,
                player_assets=player_assets,
            )
        mob_label = mob.get_label()
        for affordance in mob.affordances:
            affordance_tag = _mob_affordance_tag(affordance.label)
            if affordance_tag is None:
                continue
            effects = [
                Effect(
                    expr=(
                        f"sandbox_set_mob_state({mob_label!r}, "
                        f"{state_key!r}, {state_value!r})"
                    )
                )
                for state_key, state_value in affordance.state_effects.items()
            ]
            Action(
                registry=graph,
                label=(
                    f"sandbox_mob_{caller.get_label()}_{mob_label}_"
                    f"{affordance.label}"
                ),
                predecessor_id=caller.uid,
                successor_id=caller.uid,
                text=affordance.text,
                effects=effects,
                journal_text=affordance.journal_text,
                tags={"dynamic", "sandbox", "mob", affordance_tag},
                ui_hints=_sandbox_contribution_hints(
                    caller,
                    source="sandbox_mob",
                    contribution="mob",
                    source_label=mob_label,
                    source_kind="mob",
                    mob=mob_label,
                    action=affordance.label,
                ),
            )
        for interaction in mob.interactions:
            _project_sandbox_interaction(
                caller,
                graph=graph,
                ctx=ctx,
                interaction=interaction,
                source="sandbox_mob",
                sponsor_label=mob_label,
                sponsor_kind="mob",
                tags={"mob"},
                mob=mob_label,
            )
    return None


@on_provision(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def declare_sandbox_wait(*, caller, ctx, **_kw):
    """Reconcile the receiver-local Wait declaration before Story projects it."""
    if not isinstance(caller, SandboxLocation):
        return None
    if not caller.auto_provision:
        return None
    graph = caller.graph
    if graph is None or _graph_frozen_shape(graph):
        return None

    offer = next(caller.edges_out(Selector(
        has_kind=ScopedActionOffer, label="sandbox_wait_offer",
    )), None)
    if not _nearest_wait_enabled(caller):
        if offer is not None:
            graph.remove(offer.uid, _ctx=ctx)
        return None

    wait_text = _nearest_wait_text(caller)
    turn_delta = _nearest_wait_turn_delta(caller)
    payload = {
        "sandbox_time_cost": {"kind": "wait", "duration": turn_delta},
        "sandbox_action": "wait",
        "turn_delta": turn_delta,
    }
    hints = UIHints.model_validate(
        _sandbox_contribution_hints(
            caller, source="sandbox_wait", contribution="wait",
            source_label=_sandbox_scope_label(caller), source_kind="scope",
        )
    )
    availability = [Predicate(expr=(
        f"sandbox_wait_matches({wait_text!r}, {turn_delta!r}, {_sandbox_scope_label(caller)!r})"
    ))]
    if offer is None:
        declaration = Action(
            uid=_next_provision_uid(_ctx=ctx), label=f"sandbox_wait_{caller.get_label()}",
            successor_ref="current", text=wait_text, payload=payload,
            tags={"dynamic", "sandbox", "wait"}, ui_hints=hints, availability=availability,
        )
        add_local_action_offer(
            caller, EntityTemplate[Action](payload=declaration),
            ctx=ctx, label="sandbox_wait_offer",
        )
    else:
        declaration = offer.action_template.payload
        if (
            declaration.text != wait_text
            or declaration.payload != payload
            or declaration.ui_hints != hints
        ):
            offer.action_template = offer.action_template.revise(
                text=wait_text, payload=payload, ui_hints=hints, availability=availability,
            )
    return None


@on_provision(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def project_sandbox_scheduled_events(*, caller, ctx, **_kw):
    """Project known scheduled events as normal, live-gated dynamic actions."""
    if not isinstance(caller, SandboxLocation):
        return None
    if not caller.auto_provision:
        return None
    graph = caller.graph
    if graph is None or _graph_frozen_shape(graph):
        return None

    contributions = _scheduled_event_contributions(caller, ctx)
    _prune_scheduled_bindings(caller, contributions=contributions, ctx=ctx, retained_only=False)
    for contribution in contributions:
        _bind_scheduled_event(caller, contribution=contribution, ctx=ctx)
    return None


def _prune_scheduled_bindings(
    location: SandboxLocation,
    *,
    contributions: Iterable[ScheduledEventContribution],
    ctx: VmPhaseCtx,
    retained_only: bool,
) -> None:
    """Remove event offers no longer declared; transient ones too unless ``retained_only``."""
    retained_labels = {
        _sandbox_interaction_action_label(
            location,
            source=contribution.source,
            sponsor_label=contribution.source_label,
            interaction_label=(contribution.event.label or contribution.event.target)
            + f"_{_scheduled_event_contribution_key(contribution, include_event_index=False)[:12]}",
        )
        for contribution in contributions
        if contribution.source_kind in {"location", "scope"}
    }
    for action in list(location.edges_out(Selector(has_kind=Action))):
        if not _has_tags(action, "dynamic", "sandbox", "event"):
            continue
        hints = action.ui_hints.model_dump() if action.ui_hints is not None else {}
        if hints.get("source_kind") in {"location", "scope"}:
            if action.get_label() not in retained_labels:
                _remove_scheduled_binding(action, ctx=ctx)
        elif not retained_only:
            ctx.graph.remove(action.uid, _ctx=ctx)


def _bind_scheduled_event(
    location: SandboxLocation,
    *,
    contribution: ScheduledEventContribution,
    ctx: VmPhaseCtx,
) -> Action | None:
    event = contribution.event
    contribution_key = _scheduled_event_contribution_key(contribution)
    event_label = event.label or event.target
    retained = contribution.source_kind in {"location", "scope"}
    binding_key = _scheduled_event_contribution_key(
        contribution,
        include_event_index=not retained,
    )
    static_binding = None
    if retained:
        assert contribution.sponsor_id is not None
        assert contribution.event_index is not None
        static_binding = (
            contribution.sponsor_id,
            contribution.event_index,
            event.model_dump(mode="json"),
        )
    return _project_sandbox_interaction(
        location,
        graph=ctx.graph,
        ctx=ctx,
        interaction=event.as_interaction(event_label),
        source=contribution.source,
        sponsor_label=contribution.source_label,
        sponsor_kind=contribution.source_kind,
        tags={"event"},
        contribution_kind="event",
        event_contribution_key=contribution_key,
        projection_label=f"{event_label}_{binding_key[:12]}",
        event=event.label or event.target,
        reuse_retained_binding=retained,
        static_event_binding=static_binding,
        **contribution.hints,
    )


@on_story_ready(
    wants_caller_kind=StoryGraph,
    wants_exact_kind=False,
    dispatch_layer=DispatchLayer.LOCAL,
    priority=Priority.LAST,
)
def establish_sandbox_scheduled_events(
    *,
    caller: StoryGraph,
    ctx: VmPhaseCtx,
    **_kw,
) -> None:
    """Construct static offers, including frozen graphs, without evaluating live gates."""
    for location in list(caller.find_all(Selector(has_kind=SandboxLocation))):
        location_ctx = ctx.derive(cursor_id=location.uid)
        contributions = (
            _static_scheduled_event_contributions(location) if location.auto_provision else []
        )
        # Ready may have rewritten declarations or opted the location out
        # after materialization bound them.
        _prune_scheduled_bindings(
            location, contributions=contributions, ctx=location_ctx, retained_only=True,
        )
        bound: list[Action] = []
        for contribution in contributions:
            action = _bind_scheduled_event(location, contribution=contribution, ctx=location_ctx)
            if action is None and caller.frozen_shape:
                raise ValueError(
                    f"Frozen story cannot bind scheduled event {contribution.event.label!r} "
                    f"at {location.get_label()!r} to {contribution.event.target!r}"
                )
            if action is not None:
                bound.append(action)
        # Kept bindings hold their startup slots; restore final declaration order.
        current = [
            action for action in location.edges_out(Selector(has_kind=Action))
            if action in bound
        ]
        if current != bound:
            caller.move_edges_to_end(bound)


@on_story_materialized(wants_caller_kind=SandboxLocation, wants_exact_kind=False)
def establish_materialized_sandbox_events(
    *,
    caller: SandboxLocation,
    ctx: VmPhaseCtx,
    **_kw,
) -> None:
    """Bind the new receiver's static offers without realizing its event targets."""
    if not caller.auto_provision:
        return
    for contribution in _static_scheduled_event_contributions(caller):
        _bind_scheduled_event(caller, contribution=contribution, ctx=ctx)


@on_update(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
    priority=Priority.LATE,
)
def advance_sandbox_time_on_action(*, caller, ctx, **_kw):
    """Advance non-event sandbox actions while updating a sandbox location."""
    if not isinstance(caller, SandboxLocation):
        return None
    selected_edge = ctx.selected_edge
    if not isinstance(selected_edge, Action) or "event" in (selected_edge.tags or set()):
        return None

    cost = _selected_sandbox_time_cost(ctx)
    if cost is None:
        return None
    _sandbox_time_advance(caller, ctx=ctx, cost=cost)
    return None


@on_update(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
    dispatch_layer=DispatchLayer.LOCAL,
    priority=Priority.LAST,
)
def refresh_sandbox_actions_after_update(*, caller: SandboxLocation, ctx: VmPhaseCtx, **_kw):
    """Refresh current-state choices after effects and sandbox time have settled."""
    ctx.invalidate_namespaces()
    project_sandbox_asset_actions(caller=caller, ctx=ctx)
    project_sandbox_unlocks(caller=caller, ctx=ctx)
    project_sandbox_fixture_actions(caller=caller, ctx=ctx)
    project_sandbox_mob_actions(caller=caller, ctx=ctx)
    project_sandbox_scheduled_events(caller=caller, ctx=ctx)


@on_update(wants_caller_kind=Block, wants_exact_kind=False, priority=Priority.LATE)
def advance_sandbox_time_on_block_entry(*, caller, ctx, **_kw):
    """Pay a block's own entry cost after authored UPDATE effects, before JOURNAL."""
    if not isinstance(caller, Block) or "entry_time_cost" not in caller.locals:
        return None
    cost = _coerce_time_cost(caller.locals["entry_time_cost"])
    if cost is None:
        return None
    origin = caller if isinstance(caller, SandboxLocation) else _block_entry_origin(caller, ctx)
    if origin is None:
        raise ValueError("Costed block entry requires a sandbox call origin in the same clock scope")
    origin_ctx = ctx.derive(cursor_id=origin.uid)
    _sandbox_time_advance(origin, ctx=origin_ctx, cost=cost)
    return None


@on_complete_call
def advance_returning_scheduled_event_time(*, caller, ctx, **_kw):
    """Close a returning scheduled event's declared time after its final output."""
    if not isinstance(caller, Action) or "event" not in (caller.tags or set()):
        return None
    origin = caller.predecessor
    if not isinstance(origin, SandboxLocation):
        return None
    cost = _returning_event_cost(caller)
    if cost is None:
        return None
    origin_ctx = ctx.derive(cursor_id=origin.uid)
    result = _sandbox_time_advance(
        origin,
        ctx=origin_ctx,
        cost=cost,
        inject_fragments=False,
    )
    return _tick_fragments(origin, result)


@on_sandbox_tick(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
)
def reconcile_charged_sandbox_assets(
    *,
    caller,
    ctx,
    clock_tick,
    charged_assets: list[Token] | None = None,
    **_kw,
):
    """Tick observer that consumes charges for charged assets."""
    if not isinstance(caller, SandboxLocation):
        return None
    ns = dict(ctx.get_ns(caller))
    events: list[SandboxTickEvent] = []
    if charged_assets is None:
        charged_assets = _charged_assets(caller)
    for asset in charged_assets:
        surface = cast(SandboxAssetSurface, asset)
        charge = surface.charge
        if (
            charge.last_reconciled_tick is not None
            and charge.last_reconciled_tick >= clock_tick
        ):
            continue
        charge.last_reconciled_tick = clock_tick
        charge_ns = {**ns, "asset": asset, "charge": charge}
        if not charge.can_consume(
            is_on=surface.lit,
            was_used=False,
            ns=charge_ns,
        ):
            continue
        before, after = charge.consume()
        observable = _asset_observable(caller, asset, ctx)
        for threshold, text in sorted(charge.warnings.items(), reverse=True):
            if after == 0:
                continue
            if before > threshold >= after and observable:
                events.append(
                    SandboxTickEvent(
                        kind="charge_warning",
                        source_label=_asset_key(asset),
                        source_id=asset.uid,
                        text=text,
                        clock_tick=clock_tick,
                    )
                )
        if after == 0 and before > 0:
            if surface.switchable is not None:
                surface.switchable.switch_off(surface)
            if observable:
                events.append(
                    SandboxTickEvent(
                        kind="charge_exhausted",
                        source_label=_asset_key(asset),
                        source_id=asset.uid,
                        text=_charge_event_text(asset, charge),
                        clock_tick=clock_tick,
                    )
                )
    return events or None


@on_compose_journal(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
    priority=Priority.NORMAL,
)
def compose_sandbox_wait_order(*, caller: SandboxLocation, ctx: VmPhaseCtx, fragments, **_kw):
    """Place retained Wait after rebuilt movement choices without changing graph order."""
    slots = [index for index, fragment in enumerate(fragments)
             if isinstance(fragment, ChoiceFragment)]
    choices = [fragments[index] for index in slots]
    waits = [index for index, choice in enumerate(choices)
             if (action := caller.graph.get(choice.edge_id)) is not None
             and isinstance(action, Action) and _has_tags(action, "sandbox", "wait")]
    moves = [index for index, choice in enumerate(choices)
             if (action := caller.graph.get(choice.edge_id)) is not None
             and isinstance(action, Action) and _has_tags(action, "sandbox", "movement")]
    if not waits or not moves or waits[0] > moves[-1]:
        return None
    wait = choices.pop(waits[0])
    choices.insert(moves[-1], wait)
    result = list(fragments)
    for index, choice in zip(slots, choices):
        result[index] = choice
    return result


@on_compose_journal(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
    priority=Priority.LATE,
)
def compose_sandbox_visibility_journal(*, caller, ctx, fragments, **_kw):
    """Substitute sandbox journal text when visibility rules suppress detail."""
    if not isinstance(caller, SandboxLocation):
        return None
    projection_state = _projection_state(caller, ctx)
    if not projection_state.suppress_location_description:
        return None
    if not projection_state.journal_text:
        return None

    return replace_first(
        fragments,
        lambda f: isinstance(f, ContentFragment) and f.source_id == caller.uid,
        ContentFragment(content=projection_state.journal_text, source_id=caller.uid),
        insert_missing=True,
    )


@on_compose_journal(
    wants_caller_kind=SandboxLocation,
    wants_exact_kind=False,
    priority=Priority.NORMAL,
)
def compose_sandbox_mob_journal(*, caller, ctx, fragments, **_kw):
    """Append visible present-mob journal fragments to sandbox locations."""
    if not isinstance(caller, SandboxLocation):
        return None
    if _projection_state(caller, ctx).suppress_location_description:
        return None

    additions = [
        ContentFragment(content=mob.present_text, source_id=mob.uid)
        for mob in _present_mobs(caller)
        if mob.present_text
    ]
    if not additions:
        return None
    return [*fragments, *additions]
