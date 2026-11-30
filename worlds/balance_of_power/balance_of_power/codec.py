"""Lower the world's content directory into ordinary near-native story data.

``story.yaml`` is the authored frame. The data files add what the frame does not
spell out: each nation as an actor bound to a Situation Room role, each
sponsor's policy of each type toward each minor as a graph concept, a pair of
policy choices per minor and type on the hub, and a choice at the briefing to
question each move the computer could make. Nothing here subclasses a compiler.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import yaml

from tangl.loaders.codec import DecodeResult, EncodeResult, SourceRef
from tangl.loaders.bundle import WorldBundle

DATA_FILES = ("nations", "policies", "crisis", "news", "rules", "replies", "advisors", "views")
#: Names the generated expressions may read: the facade and its arguments' literals.
DECLARED_NAMES = {"bop"}


def lower(content: Path) -> dict[str, Any]:
    """Return story data for one content directory."""
    story = yaml.safe_load((content / "story.yaml").read_text())
    data = {name: yaml.safe_load((content / f"{name}.yaml").read_text()) for name in DATA_FILES}
    nations, policies = data["nations"], data["policies"]
    rungs = sorted(int(number) for number in data["crisis"]["rungs"])
    if rungs != list(range(1, len(rungs) + 1)):
        raise ValueError(f"crisis rungs must be numbered 1 to N without gaps, got {rungs}")

    story["globals"] = {"text_template": "jinja", "unavailable_choice_disclosure": "hide",
                        "bop_data": data,
                        "year": data["rules"]["start_year"], "incidents": [], "news": [],
                        "tension": nations["tension"], "nastiness": data["rules"]["nastiness_start"]}
    story["actors"] = {
        **{label: {"kind": "balance_of_power.domain.BoPPrincipal", **spec}
           for label, spec in nations["principals"].items()},
        **{label: {"kind": "balance_of_power.domain.BoPCountry", **spec}
           for label, spec in nations["minors"].items()},
    }
    # The map stays out of the story's globals: only its labels are checked here.
    regions = yaml.safe_load((content / "map.yaml").read_text())["countries"]
    claims: dict[str, str] = {}
    for group in ("principals", "minors"):
        for label, spec in nations[group].items():
            region = spec.get("map_region", label)
            if region not in regions:
                raise ValueError(f"{label} has no region on the map")
            if region in claims:
                raise ValueError(f"{label} and {claims[region]} both claim map region {region}")
            claims[region] = label
    for name, view in data["views"].items():
        bounds = view["bounds"]
        if bounds != sorted(bounds) or len(view["labels"]) != len(bounds) + 1:
            raise ValueError(f"map view {name} needs ascending bounds and one more label than bounds")
    advisors = data["advisors"]["advisors"]
    story["actors"].update({
        f"advisor_{key}": {"kind": "balance_of_power.domain.Advisor", "name": spec["title"],
                           "portraits": {"default_look": "desk",
                                         "looks": {"desk": {"base": spec["portrait"]}}}}
        for key, spec in advisors.items()})
    crisis = story["scenes"]["crisis"]
    crisis["roles"] = {f"advisor_{key}": {"actor_ref": f"advisor_{key}"} for key in advisors}
    crisis["blocks"]["stand"]["prose"] += [
        {"dialog_class": f"advisor_{key}", "template": f"{{{{ bop.advice({key!r}) }}}}"}
        for key in advisors]
    world = story["scenes"]["world"]
    world["roles"] = {label: {"actor_ref": label} for label in story["actors"]
                      if label in nations["principals"] or label in nations["minors"]}
    world["templates"] = {
        f"{sponsor}_{ptype}_{target}": {
            "kind": "balance_of_power.domain.BoPPolicy", "label": f"{sponsor}_{ptype}_{target}",
            "policy_type": ptype, "sponsor_label": sponsor, "target_label": target,
            "level": spec.get("initial", {}).get(sponsor, {}).get(target, 0),
        }
        for ptype, spec in policies.items()
        for sponsor in nations["principals"] for target in nations["minors"]
    }
    player = nations["player"]
    (computer,) = [label for label in nations["principals"] if label != player]
    policy_choices = [
        {"text": f"{verb} {spec['title']} to {minor['name']}", "successor": "hub",
         "conditions": [f"bop.can_adjust({player!r}, {target!r}, {ptype!r}, {delta})"],
         "effects": [f"bop.adjust({player!r}, {target!r}, {ptype!r}, {delta})"]}
        for target, minor in nations["minors"].items()
        for ptype, spec in policies.items()
        for verb, delta in (("Raise", 1), ("Cut", -1))
    ]
    question_choices = [
        {"text": f"Question {nations['principals'][computer]['short']}'s {spec['title']} "
                 f"to {minor['name']}",
         "successor": "crisis.stand",
         "conditions": [f"bop.can_question({computer!r}, {target!r}, {ptype!r})"],
         "effects": [f"bop.question({computer!r}, {target!r}, {ptype!r})"]}
        for target, minor in nations["minors"].items()
        for ptype, spec in policies.items()
    ]
    _check_names(policy_choices + question_choices)
    blocks = world["blocks"]
    blocks["hub"]["actions"] = policy_choices + blocks["hub"]["actions"]
    map_choices = [
        *({"text": f"Show the map by {view['title']}", "successor": "map",
           "conditions": [f"bop.map_view != {name!r}"], "effects": [f"bop.set_map_view({name!r})"]}
          for name, view in data["views"].items()),
        # `ui:plate:` binds the choice to the country's region on the plate, the
        # convention sandbox map plates already use.
        *({"text": f"Close up on {minor['name']}", "successor": "closeup",
           "tags": [f"ui:plate:world:{minor.get('map_region', target)}"],
           "conditions": [], "effects": [f"bop.focus({target!r})"]}
          for target, minor in nations["minors"].items()),
    ]
    _check_names(map_choices)
    blocks["map"]["actions"] = map_choices + blocks["map"]["actions"]
    blocks["briefing"]["actions"] = question_choices + blocks["briefing"]["actions"]
    return story


def _check_names(choices: list[dict[str, Any]]) -> None:
    """Refuse a generated choice whose conditions or effects read an undeclared name.

    Only what this codec writes is checked: authored expressions in ``story.yaml``
    are evaluated against the ordinary scoped namespace, roles included.
    """
    for choice in choices:
        for expr in [*choice["conditions"], *choice["effects"]]:
            names = {n.id for n in ast.walk(ast.parse(expr)) if isinstance(n, ast.Name)}
            if missing := names - DECLARED_NAMES:
                raise ValueError(f"{choice['text']!r} reads undeclared {sorted(missing)}: {expr}")


class BopCodec:
    """Read a Balance of Power content directory as the world's script."""

    codec_id = "bop"

    def decode(self, *, bundle: WorldBundle, script_paths: list[Path],
               story_key: str | None) -> DecodeResult:
        (content,) = script_paths
        return DecodeResult(
            story_data=lower(content.resolve()),
            source_map={"__source_files__": [SourceRef(path=str(p), story_key=story_key)
                                             for p in sorted(content.glob("*.yaml"))]},
            codec_state={"codec_id": self.codec_id, "script_paths": [str(content)]},
        )

    def encode(self, *, bundle: WorldBundle, runtime_data: dict[str, Any],
               story_key: str | None, codec_state: dict[str, Any] | None = None) -> EncodeResult:
        """What the content lowered to, as near-native YAML, for reading."""
        return EncodeResult(artifacts={"script.yaml": yaml.safe_dump(runtime_data, sort_keys=False)})
