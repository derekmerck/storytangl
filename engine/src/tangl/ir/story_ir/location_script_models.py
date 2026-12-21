from __future__ import annotations

from typing import Any, Optional, TYPE_CHECKING, Type

from pydantic import Field

from tangl.type_hints import UniqueLabel, StringMap
from tangl.core import Entity
from tangl.ir.core_ir import BaseScriptItem
from .actor_script_models import ActorScript
from .asset_script_models import AssetsScript


class LocationScript(BaseScriptItem):

    @classmethod
    def get_default_kind(cls) -> Type[Entity]:
        # Keep this import out of the main scope
        from tangl.story import Location
        return Location

    assets: list[AssetsScript] = None   # assets associated with the loc
    extras: list[ActorScript] = None    # extras associated with the loc



class SettingScript(BaseScriptItem):

    @classmethod
    def get_default_kind(cls) -> Type[Entity]:
        # Keep this import out of the main scope
        from tangl.story import Setting
        return Setting

    location_ref: Optional[UniqueLabel] = None
    location_template_ref: Optional[UniqueLabel] = Field(
        None,
        description="Reference to template in :attr:`World.template_registry`.",
    )
    location_criteria: Optional[StringMap] = Field(
        None,
        description=(
            "Selector criteria every provider must meet. Combines with a "
            "reference: the referenced location must also match."
        ),
    )
    requirement_policy: Optional[str] = Field(
        None,
        description="Provisioning policy such as ``EXISTING`` or ``CREATE``.",
    )
