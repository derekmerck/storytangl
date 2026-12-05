from __future__ import annotations

from enum import StrEnum
from typing import Any, Callable
from uuid import UUID

from tangl.core import Entity, EntityTemplate

from ..ctx import VmPhaseCtx
from .provisioner import _next_provision_uid, _template_hash_value


class MaterializationError(Exception):
    """Fatal post-materialization hook failure; discard the partially built graph."""


class MaterializeRole(StrEnum):
    """Canonical roles for shared template materialization flows."""

    INIT = "init"
    PROVISION_INTERMEDIATE = "provision_intermediate"
    PROVISION_LEAF = "provision_leaf"


def resolve_story_materialize_hook(
    _ctx: VmPhaseCtx | None,
) -> Callable[[EntityTemplate, Any], Entity] | None:
    """Return an optional story-specific materializer hook from ``_ctx``."""
    if _ctx is None:
        return None
    graph = _ctx.graph
    factory = getattr(graph, "factory", None)
    factory_hook = getattr(factory, "story_materialize_template", None)
    if callable(factory_hook):
        return factory_hook
    graph_hook = getattr(graph, "story_materialize", None)
    if callable(graph_hook):
        return graph_hook
    return None


def resolve_story_post_materialize_hook(
    _ctx: VmPhaseCtx | None,
) -> Callable[..., Any] | None:
    """Return an optional story post-materialization hook from ``_ctx``."""
    if _ctx is None:
        return None
    graph = _ctx.graph
    factory = getattr(graph, "factory", None)
    factory_hook = getattr(factory, "story_post_materialize", None)
    if callable(factory_hook):
        return factory_hook
    graph_hook = getattr(graph, "story_post_materialize", None)
    if callable(graph_hook):
        return graph_hook
    return None


def resolve_story_preview_requirement_hook(
    _ctx: VmPhaseCtx | None,
) -> Callable[..., Any] | None:
    """Return an optional story preview hook from ``_ctx``."""
    if _ctx is None:
        return None
    graph = _ctx.graph
    factory = getattr(graph, "factory", None)
    factory_hook = getattr(factory, "preview_requirement_contract", None)
    if callable(factory_hook):
        return factory_hook
    graph_hook = getattr(graph, "story_preview_requirement", None)
    if callable(graph_hook):
        return graph_hook
    return None


def materialize_template_entity(
    template: EntityTemplate,
    *,
    _ctx: Any = None,
    role: MaterializeRole | str = MaterializeRole.PROVISION_LEAF,
    story_materialize: Callable[[EntityTemplate, Any, UUID], Entity] | None = None,
    uid: UUID | None = None,
) -> Entity:
    """Materialize one template using the shared VM provisioning contract.

    ``uid`` is the provider's final id, given from the outset: a declared
    child's address at its site (:func:`~tangl.core.instance_uid`). Without
    one, the provider takes the context's next allocation.
    """
    if isinstance(role, str):
        role = MaterializeRole(role)

    uid = uid or _next_provision_uid(_ctx=_ctx)
    if role is MaterializeRole.PROVISION_LEAF and callable(story_materialize):
        provider = story_materialize(template, _ctx, uid)
    else:
        provider = template.materialize(uid=uid)

    if not isinstance(provider, Entity):
        raise TypeError("Template materialization must yield Entity-compatible providers")
    provider.templ_id = template.uid
    provider.templ_hash = _template_hash_value(template)
    return provider


def attach_child(parent: Any, child: Any) -> None:
    """Attach ``child`` to ``parent`` and finalize container contracts when present."""
    if parent is None or not hasattr(parent, "add_child"):
        return
    parent.add_child(child)
    finalize = getattr(parent, "finalize_container_contract", None)
    if callable(finalize):
        finalize()
