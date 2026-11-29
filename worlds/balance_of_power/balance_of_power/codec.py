"""Lower the world's content directory into ordinary near-native story data.

``story.yaml`` is the authored frame. The data files add what the frame does not
spell out: each nation as an actor bound to a Situation Room role, each
sponsor's policy toward each minor as a graph concept, and one pair of policy
choices per minor on the hub. Nothing here subclasses a compiler.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import yaml

from tangl.loaders.codec import DecodeResult, EncodeResult, SourceRef
from tangl.loaders.bundle import WorldBundle

DATA_FILES = ("nations", "policies", "crisis", "news", "rules")
#: Names the generated expressions may read: the facade and its arguments' literals.
DECLARED_NAMES = {"bop"}


def lower(content: Path) -> dict[str, Any]:
    """Return story data for one content directory."""
    story = yaml.safe_load((content / "story.yaml").read_text())
    data = {name: yaml.safe_load((content / f"{name}.yaml").read_text()) for name in DATA_FILES}
    nations, policies = data["nations"], data["policies"]

    story["globals"] = {"text_template": "jinja", "bop_data": data,
                        "year": data["rules"]["start_year"], "incidents": [], "news": []}
    story["actors"] = {
        **{label: {"kind": "balance_of_power.domain.BoPPrincipal", **spec}
           for label, spec in nations["principals"].items()},
        **{label: {"kind": "balance_of_power.domain.BoPCountry", **spec}
           for label, spec in nations["minors"].items()},
    }
    world = story["scenes"]["world"]
    world["roles"] = {label: {"actor_ref": label} for label in story["actors"]}
    world["templates"] = {
        f"{sponsor}_{ptype}_{target}": {
            "kind": "balance_of_power.domain.BoPPolicy", "label": f"{sponsor}_{ptype}_{target}",
            "policy_type": ptype, "sponsor_label": sponsor, "target_label": target,
            "level": spec.get("initial", {}).get(sponsor, {}).get(target, 0),
        }
        for ptype, spec in policies.items()
        for sponsor in nations["principals"] for target in nations["minors"]
    }
    hub = world["blocks"]["hub"]
    hub["actions"] = [
        {"text": f"{verb} {spec['title']} to {minor['name']}", "successor": "hub",
         "conditions": [f"bop.can_adjust('usa', {target!r}, {ptype!r}, {delta})"],
         "effects": [f"bop.adjust('usa', {target!r}, {ptype!r}, {delta})"]}
        for target, minor in nations["minors"].items()
        for ptype, spec in policies.items()
        for verb, delta in (("Raise", 1), ("Cut", -1))
    ] + hub["actions"]
    _check_names(story)
    return story


def _check_names(story: dict[str, Any]) -> None:
    """Refuse generated conditions or effects that read an undeclared name."""
    for scene_label, scene in story["scenes"].items():
        for block_label, block in scene["blocks"].items():
            for edge in [*(block.get("actions") or []), *(block.get("continues") or [])]:
                exprs = [*(edge.get("conditions") or []), *(edge.get("effects") or [])]
                if "predicate" in edge:
                    exprs.append(edge["predicate"])
                for expr in exprs:
                    names = {n.id for n in ast.walk(ast.parse(expr)) if isinstance(n, ast.Name)}
                    if missing := names - DECLARED_NAMES:
                        raise ValueError(
                            f"{scene_label}.{block_label} reads undeclared {sorted(missing)}: {expr}"
                        )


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
