from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import Field

from tangl.core import Selector, instance_uid
from tangl.vm import Affordance, TraversableNode

from .action import Action
from .block import Block
from .scene import Scene


class MenuBlock(Block):
    """MenuBlock()

    Lightweight runtime payload for authored dynamic menu hubs.

    Why
    ----
    Story scripts still need to preserve menu metadata during compilation even
    before the full dynamic discovery/materialization behavior is reintroduced.
    ``MenuBlock`` keeps that authored shape attached to the compiled bundle so
    later passes can interpret it without lossy round-tripping.
    """

    menu_items: dict[str, Any] | list[Any] = Field(default_factory=dict)
    within_scene: bool = True
    auto_provision: bool = True

    @staticmethod
    def _is_selector_key(key: Any) -> bool:
        if not isinstance(key, str) or not key:
            return False
        if key.startswith("has_") or key.startswith("is_"):
            return True
        return key in {"label", "predicate", "admitted_to"}

    @classmethod
    def normalize_menu_selectors(cls, value: Any) -> list[dict[str, Any]]:
        """Return authored ``menu_items`` normalized to selector dicts."""
        if isinstance(value, Mapping):
            values = [dict(value)]
        elif isinstance(value, list):
            values = [dict(item) for item in value if isinstance(item, Mapping)]
        else:
            return []

        normalized: list[dict[str, Any]] = []
        for item in values:
            selector = {
                key: item[key]
                for key in item
                if cls._is_selector_key(key)
            }
            if selector:
                normalized.append(selector)
        return normalized

    @staticmethod
    def action_text_for(provider: TraversableNode) -> str:
        """Return an authored suggestion, not the destination's label floor."""
        value = provider.locals.get("action_text")
        if isinstance(value, str) and value:
            return value
        if isinstance(provider, (Block, Scene)) and provider.action_name:
            return provider.action_name
        value = provider.locals.get("menu_text")
        return value if isinstance(value, str) else ""

    def project_menu_actions(self, *, _ctx=None) -> None:
        """Hold this menu's choices to its fan-out bindings, one Action per binding.

        The Action for a binding lives at ``instance_uid(menu, affordance)``, so a
        provider that stays keeps its choice and id across re-planning, and a
        retired binding takes its choice with it. Labels are positional terms,
        refreshed each pass.
        """
        wanted = {
            instance_uid(self.uid, affordance.uid): affordance
            for affordance in self.edges_out(Selector(has_kind=Affordance, has_tags=_FANOUT_TAGS))
            if affordance.successor is not None
        }
        for action in list(self.edges_out(Selector(has_kind=Action, has_tags=_MENU_ACTION_TAGS))):
            if action.uid not in wanted:
                self.graph.remove(action.uid, _ctx=_ctx)
        for index, (uid, affordance) in enumerate(wanted.items()):
            action = self.graph.get(uid)
            if action is None:
                action = Action(
                    uid=uid,
                    registry=self.graph,
                    predecessor_id=self.uid,
                    successor_id=affordance.successor_id,
                    tags=set(_MENU_ACTION_TAGS),
                    # Lifecycle attribution token; tags remain the cleanup authority.
                    ui_hints={"source": "menu_fanout"},
                )
            action.label = f"menu_{self.get_label()}_{index}"
            action.fallback_text = affordance.successor.get_label()


_FANOUT_TAGS = {"dynamic", "fanout"}
_MENU_ACTION_TAGS = {"dynamic", "fanout", "menu"}
