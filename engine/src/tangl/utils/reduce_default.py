"""Draw one value from a range, a list of options, or a weighted mix."""
from random import Random
from typing import Any


def reduce_default(value: list | dict, rng: Random) -> Any:
    """Draw one value where a single value was wanted but a list or dict arrived.

    - ``[2, 5]``, two integers (not booleans), is an inclusive range.
    - ``[this, that, other]``, any other list, is an even choice.
    - ``{this: 10, that: 2}`` is a weighted choice of its keys.

    Whether a list or dict is a distribution at all depends on the field it is
    meant for, so the caller decides that; see :mod:`tangl.core.phenotype`.
    """
    if isinstance(value, list):
        if len(value) == 2 and all(type(v) is int for v in value):
            return rng.randint(*sorted(value))
        return rng.choice(value)
    options = sorted(value, key=str)  # a mapping has no order, so its draw must not either
    return rng.choices(options, weights=[value[option] for option in options])[0]
