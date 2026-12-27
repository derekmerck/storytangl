"""Settings that stand together, with one can/do channel over all of them."""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping, Sequence
from dataclasses import dataclass, field

from tangl.presentation.intent import AnswerRefused, Blocker, Knob, SettingsAccepts

Setting = str | int


class PolicyElement:
    """One part with a say in how things are set.

    An element that is itself a setting offers a knob. One that is only
    concerned, such as a reactor or a post with room for one, offers none. Either
    speaks for its own side and need not know what the others will say.
    """

    def knob(self, settings: Mapping[str, Setting]) -> Knob | None:
        """How this element is set now, and what it could be."""
        return None

    def objections(self, settings: Mapping[str, Setting]) -> list[Blocker]:
        """What this element has against ``settings``, taken as they would stand.

        ``Blocker.refs`` names the settings involved.
        """
        return []


@dataclass
class PolicyManager:
    """Asks every element about a set of changes, and makes them if none objects.

    Why
    ----
    A batch is judged by where it ends up. Moving a bar of power from the guns to
    the engines is one legal change, though either half alone may not be, so the
    changes are never tried one by one. That is what separates this from
    :class:`~tangl.mechanics.assembly.ComponentManager`, which admits one
    component at a time into what already stands.

    Notes
    -----
    The manager is a view, made when it is needed. ``settings`` is the world's own
    state and the only thing :meth:`set` writes.
    """

    elements: Sequence[PolicyElement]
    settings: MutableMapping[str, Setting]
    arrange: list[str] = field(default_factory=list)

    def panel(self) -> SettingsAccepts:
        """The settings as a choice can offer them, each on its own."""
        knobs = [element.knob(self.settings) for element in self.elements]
        return SettingsAccepts(
            knobs=[knob for knob in knobs if knob is not None], arrange=self.arrange)

    def can_set(self, changes: Mapping[str, Setting]) -> list[Blocker]:
        """Every objection to ``changes``, or nothing. Never writes."""
        if refusals := self.panel().refusals(changes):
            return refusals
        proposed = {**self.settings, **changes}
        return [blocker for element in self.elements for blocker in element.objections(proposed)]

    def set(self, changes: Mapping[str, Setting]) -> None:
        """Make all of ``changes``, or raise :class:`AnswerRefused` and make none."""
        if blockers := self.can_set(changes):
            raise AnswerRefused(blockers)
        self.settings.update(changes)


__all__ = ["PolicyElement", "PolicyManager", "Setting"]
