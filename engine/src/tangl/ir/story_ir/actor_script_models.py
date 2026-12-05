from __future__ import annotations

from typing import Any, Optional, TYPE_CHECKING, ClassVar, Type

from pydantic import Field

from tangl.type_hints import UniqueLabel, StringMap
from tangl.core import Entity
from tangl.lang.gens import Gens
from tangl.ir.core_ir import BaseScriptItem
from .asset_script_models import AssetsScript

MediaItemScript = BaseScriptItem

if TYPE_CHECKING:
    from .scene_script_models import SceneScript

class ActorScript(BaseScriptItem):

    @classmethod
    def get_default_kind(cls) -> Type[Entity]:
        # Keep this import out of the main scope
        from tangl.story import Actor
        return Actor

    name: Optional[str] = None
    full_name: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    # at least 1 of name, full name, or first and land
    gender: Optional[Gens] = None

    assets: list[AssetsScript] = None     # assets associated with the actor

    media: list[MediaItemScript] = None
    episodes: list[SceneScript] | dict[UniqueLabel, SceneScript] | None = Field(
        None, json_schema_extra={"visit_field": True},
    )


class RoleScript(BaseScriptItem):

    @classmethod
    def get_default_kind(cls) -> Type[Entity]:
        # Keep this import out of the main scope
        from tangl.story import Role
        return Role

    actor_ref: Optional[UniqueLabel] = None
    actor_template_ref: Optional[UniqueLabel] = Field(
        None,
        description="Reference to template in :attr:`World.template_registry`.",
    )
    actor_criteria: Optional[StringMap] = Field(
        None,
        description=(
            "Selector criteria every provider must meet, e.g. ``{has_tags: [proxy]}``. "
            "Combines with a reference: the referenced actor must also match."
        ),
    )
    requirement_policy: Optional[str] = Field(
        None,
        description="Provisioning policy such as ``EXISTING`` or ``CREATE``.",
    )

    grants: Optional[dict[str, Any]] = Field(
        None,
        description=(
            "Provider-bound grants (mu-affordance, phase 1): scalar overlays plus "
            "reserved ``tags``/``priority`` keys, projected onto the bound provider "
            "while the role binding is active. See RoleGrant."
        ),
    )

# class ExtrasScript ... ?
