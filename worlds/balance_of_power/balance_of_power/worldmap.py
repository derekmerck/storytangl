"""The world map plate, drawn from Crawford's chain codes in ``content/map.yaml``.

This is curation, not presentation: it writes one vector plate in which every
country is a group with its map label as ``id`` and its role in this world as a
class (``principal``, ``contested`` or ``backdrop``). The plate defines five fill
patterns after QuickDraw's, ``qd-white`` through ``qd-black``. A client shades a
map view by styling ids or classes with them; the world says which country falls
in which band through the view's key/value rows.

Run ``python -m balance_of_power.worldmap`` from the world directory to rewrite
``media/images/world_map.svg`` after editing the map or the nations.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

STEPS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}

#: Five 4x4 dither patterns after QuickDraw's white, ltGray, gray, dkGray and black.
PATTERNS = {
    "qd-white": "",
    "qd-ltgray": '<rect x="0" y="0" width="1" height="1"/><rect x="2" y="2" width="1" height="1"/>',
    "qd-gray": ('<rect x="0" y="0" width="1" height="1"/><rect x="2" y="0" width="1" height="1"/>'
                '<rect x="1" y="1" width="1" height="1"/><rect x="3" y="1" width="1" height="1"/>'
                '<rect x="0" y="2" width="1" height="1"/><rect x="2" y="2" width="1" height="1"/>'
                '<rect x="1" y="3" width="1" height="1"/><rect x="3" y="3" width="1" height="1"/>'),
    "qd-dkgray": ('<rect width="4" height="4"/><rect x="1" y="1" width="1" height="1" fill="#fff"/>'
                  '<rect x="3" y="3" width="1" height="1" fill="#fff"/>'),
    "qd-black": '<rect width="4" height="4"/>',
}


def moves(steps: str) -> list[tuple[int, int]]:
    """Crawford's Compass: a digit d adds d - 1 steps of the next letter; each letter adds one."""
    out = []
    for i, char in enumerate(steps):
        count, target = ord(char) - 49, i + 1
        if count < 1 or count > 9:
            count, target = 1, i
        if target < len(steps) and steps[target] in STEPS:
            dx, dy = STEPS[steps[target]]
            out.append((dx * count, dy * count))
    return out


def ring_path(x: int, y: int, steps: str) -> str:
    """One ring as an SVG path, merging runs along an axis into single h/v commands."""
    commands: list[list[str | int]] = []
    for dx, dy in moves(steps):
        axis, length = ("h", dx) if dx else ("v", dy)
        if commands and commands[-1][0] == axis and (commands[-1][1] > 0) == (length > 0):
            commands[-1][1] += length
        else:
            commands.append([axis, length])
    return f"M{x} {y}" + "".join(f"{axis}{length}" for axis, length in commands) + "Z"


def bounds(countries: dict[str, Any]) -> tuple[int, int, int, int]:
    xs, ys = [], []
    for spec in countries.values():
        for x, y, steps in spec["rings"]:
            xs.append(x), ys.append(y)
            for dx, dy in moves(steps):
                x, y = x + dx, y + dy
                xs.append(x), ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


def roles(nations: dict[str, Any]) -> dict[str, str]:
    """Each map label's role in this world: superpower, contested minor, or backdrop."""
    out = {}
    for group, role in (("principals", "principal"), ("minors", "contested")):
        for label, spec in nations[group].items():
            out[spec.get("map_region", label)] = role
    return out


def plate(countries: dict[str, Any], nations: dict[str, Any]) -> str:
    """The whole plate as SVG text."""
    x0, y0, x1, y1 = bounds(countries)
    role = roles(nations)
    defs = "".join(
        f'<pattern id="{pid}" width="4" height="4" patternUnits="userSpaceOnUse">'
        f'<rect width="4" height="4" fill="#fff"/>{body}</pattern>'
        for pid, body in PATTERNS.items())
    groups = "\n".join(
        f'<g id="{label}" class="country {role.get(label, "backdrop")}">'
        f'<title>{spec["name"]}</title>'
        + "".join(f'<path d="{ring_path(*ring)}"/>' for ring in spec["rings"]) + "</g>"
        for label, spec in countries.items())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - 2} {y0 - 2} '
            f'{x1 - x0 + 4} {y1 - y0 + 4}" shape-rendering="crispEdges">\n'
            "<!-- Country outlines: Chris Crawford, Balance of Power: The 1990 Edition (1988),"
            " MIT License. -->\n"
            f"<defs>{defs}</defs>\n"
            "<style>.country{fill:url(#qd-white);stroke:#000;stroke-width:0.6}"
            ".backdrop{fill:url(#qd-ltgray)}</style>\n"
            f'<rect x="{x0 - 2}" y="{y0 - 2}" width="{x1 - x0 + 4}" height="{y1 - y0 + 4}" fill="#fff"/>\n'
            f"{groups}\n</svg>\n")


def build(world: Path) -> str:
    content = world / "content"
    countries = yaml.safe_load((content / "map.yaml").read_text())["countries"]
    nations = yaml.safe_load((content / "nations.yaml").read_text())
    return plate(countries, nations)


if __name__ == "__main__":
    world = Path(__file__).resolve().parents[1]
    (world / "media" / "images" / "world_map.svg").write_text(build(world))
