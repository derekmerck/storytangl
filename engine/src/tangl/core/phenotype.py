"""Prime an instance's defaults from a phenotype.

A phenotype is raw data: a named set of replacement defaults for a class, any of
which may be a distribution. It changes what an instance starts with and adds no
behavior. Nothing refers back to it afterwards: a token is *bound* to its
singleton and keeps reading it, while an instance is only *primed* by a phenotype.

See Also
--------
:class:`tangl.core.template.EntityTemplate`
    Declares phenotypes and applies one in ``materialize``.
:func:`tangl.utils.reduce_default.reduce_default`
    The rules for drawing from a range, a list, or a weighted mix.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from random import Random
from types import UnionType
from typing import Any, Union, get_args, get_origin
from uuid import UUID, uuid5

from pydantic import BaseModel, TypeAdapter, ValidationError

from tangl.utils.reduce_default import reduce_default

Draw = Callable[[str, list | dict], Any]


def _nested_kind(kind: type[BaseModel], name: str) -> type[BaseModel] | None:
    """Return the model class held by field ``name``, if it holds one."""
    annotation = kind.model_fields[name].annotation
    options = get_args(annotation) if get_origin(annotation) in (Union, UnionType) else (annotation,)
    return next((o for o in options if isinstance(o, type) and issubclass(o, BaseModel)), None)


def _is_distribution(kind: type[BaseModel], name: str, value: Any) -> bool:
    """A list or dict the field could not hold as it stands is a distribution."""
    if not isinstance(value, (list, dict)):
        return False
    try:
        TypeAdapter(kind.model_fields[name].annotation).validate_python(value)
    except ValidationError:
        return True
    return False


def address_draw(uid: UUID) -> Draw:
    """Draw each field from its own address in the instance ``uid``.

    The same instance always draws the same values, and a field's draw does not
    depend on which other fields are drawn.
    """
    return lambda path, value: reduce_default(value, Random(f"{uid}:{path}"))


def prime(
    kind: type[BaseModel], defaults: dict[str, Any], *, uid: UUID, draw: Draw, path: str = "",
) -> dict[str, Any]:
    """Return ``defaults`` for one instance of ``kind`` with every distribution drawn."""
    primed: dict[str, Any] = {}
    for name, value in defaults.items():
        here = f"{path}{name}"
        if name not in kind.model_fields:
            raise ValueError(f"{kind.__name__} has no field {name!r} (at {here})")
        nested = _nested_kind(kind, name)
        if nested is not None and isinstance(value, dict):
            primed[name] = prime(nested, value, uid=uid, draw=draw, path=f"{here}.")
            if "uid" in nested.model_fields:  # an owned part, at its own address
                primed[name]["uid"] = uuid5(uid, here)
        elif _is_distribution(kind, name, value):
            primed[name] = draw(here, value)
        else:
            primed[name] = value
    return primed


def variations(
    kind: type[BaseModel], defaults: dict[str, Any], *, uid: UUID,
) -> Iterator[dict[str, Any]]:
    """Yield primed defaults that between them use every option at least once.

    Ranges are represented by their ends.
    """
    options: dict[str, list] = {}

    def first(path: str, value: list | dict) -> Any:
        reduce_default(value, Random(0))  # an empty list or a bad weight fails here
        options[path] = list(value)
        return options[path][0]

    yield prime(kind, defaults, uid=uid, draw=first)
    for target, choices in options.items():
        for choice in choices[1:]:
            yield prime(kind, defaults, uid=uid, draw=lambda path, _value: (
                choice if path == target else options[path][0]
            ))


def overlay(kind: type[BaseModel], base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    """Return ``base`` updated by ``over``, merging nested models field by field."""
    merged = base | over
    for name in base.keys() & over.keys() & kind.model_fields.keys():
        nested = _nested_kind(kind, name)
        if nested is not None and isinstance(base[name], dict) and isinstance(over[name], dict):
            merged[name] = overlay(nested, base[name], over[name])
    return merged
