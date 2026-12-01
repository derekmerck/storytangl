"""Lower the world's content directory into ordinary near-native story data.

``story.yaml`` is the authored frame. The data files add what the frame does not
spell out: each nation as an actor bound to a Situation Room role, each
sponsor's policy of each type toward each minor as a graph concept, and a choice
at the briefing to question each move the computer could make.

The frame's three ``patterns`` are the country hub, the policy hub and the page
that sets one policy toward one country, reached from either hub. ``navigation``
in ``rules.yaml`` picks how they are lowered: ``sponsored`` makes each a single
generic page bound to its subject by the choice that enters it; ``stamped`` makes
one page per country, per policy type and per pair, tied together by menu fanout.
Nothing here subclasses a compiler.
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
    blocks = world["blocks"]
    navigate = {"stamped": _stamped, "sponsored": _sponsored}[data["rules"]["navigation"]]
    map_entries = navigate(blocks, story.pop("patterns"), nations, policies, player)
    question_choices = [
        {"text": f"Question {nations['principals'][computer]['short']}'s {spec['title']} "
                 f"{spec.get('preposition', 'to')} {minor['name']}",
         "successor": "crisis.stand",
         "conditions": [f"bop.can_question({computer!r}, {target!r}, {ptype!r})"],
         "effects": [f"bop.question({computer!r}, {target!r}, {ptype!r})"]}
        for target, minor in nations["minors"].items()
        for ptype, spec in policies.items()
    ]
    _check_names(question_choices)
    map_choices = [
        *({"text": f"Show the map by {view['title']}", "successor": "map",
           "conditions": [f"bop.map_view != {name!r}"], "effects": [f"bop.set_map_view({name!r})"]}
          for name, view in data["views"].items()),
        # `ui:plate:` binds the choice to the country's region on the plate, the
        # convention sandbox map plates already use.
        *({**entry, "tags": [f"ui:plate:world:{minor.get('map_region', target)}"]}
          for (target, minor), entry in zip(nations["minors"].items(), map_entries, strict=True)),
    ]
    _check_names(map_choices)
    blocks["map"]["actions"] = map_choices + blocks["map"]["actions"]
    blocks["briefing"]["actions"] = question_choices + blocks["briefing"]["actions"]
    return story


def _stamped(blocks: dict, patterns: dict, nations: dict, policies: dict,
             player: str) -> list[dict[str, Any]]:
    """Stamp every page: a hub per country and per policy type, a setting per pair.

    The expanded form, and the first approach that worked: every page spelled out,
    each setting tagged with its country and its policy, and both hubs menus over
    those tags. A graph or an analysis can enumerate it; a turn pays for its size.
    """
    blocks["hub"].update(kind="MenuBlock", menu_items={"has_tags": ["country"]})
    blocks["policies"].update(kind="MenuBlock", menu_items={"has_tags": ["policy"]})
    for target, minor in nations["minors"].items():
        blocks[f"country_{target}"] = {
            **patterns["country"], "kind": "MenuBlock", "tags": ["country"],
            "locals": {"active_nation": target, "action_text": f"Visit {minor['name']}"},
            "menu_items": {"has_tags": ["setting", f"country:{target}"]}}
    for ptype, spec in policies.items():
        blocks[f"policy_{ptype}"] = {
            **patterns["policy"], "kind": "MenuBlock", "tags": ["policy"],
            "locals": {"active_policy": ptype, "action_text": spec["title"].capitalize()},
            "menu_items": {"has_tags": ["setting", f"policy:{ptype}"]}}
    for target, minor in nations["minors"].items():
        for ptype, spec in policies.items():
            label = f"set_{ptype}_{target}"
            choices = [
                {"text": f"Set to {name}", "successor": label,
                 "conditions": [f"bop.can_set({player!r}, {target!r}, {ptype!r}, {level})"],
                 "effects": [f"bop.set_policy({player!r}, {target!r}, {ptype!r}, {level})"]}
                for level, name in enumerate(spec["levels"])]
            _check_names(choices)
            blocks[label] = {
                **patterns["setting"], "tags": ["setting", f"country:{target}", f"policy:{ptype}"],
                "locals": {"active_nation": target, "active_policy": ptype,
                           "action_text": f"{spec['title'].capitalize()}: {minor['name']}"},
                "actions": [*choices,
                            {"text": f"Back to {minor['name']}", "successor": f"country_{target}"},
                            {"text": f"Back to {spec['title']}", "successor": f"policy_{ptype}"}]}
    return [{"successor": f"country_{target}"} for target in nations["minors"]]


def _sponsored(blocks: dict, patterns: dict, nations: dict, policies: dict,
               player: str) -> list[dict[str, Any]]:
    """Three generic pages, each bound to its subject by the choice that enters it.

    The country hub binds ``active_nation`` and offers a setting per policy type; the
    policy hub binds ``active_policy`` and offers a setting per country; the setting
    page binds both, each from the hub it was entered from or the choice that
    entered it. The same page serves every pair.
    """
    profiled = "balance_of_power.domain.Profiled"
    blocks["hub"]["actions"] = [
        {"text": f"Visit {minor['name']}", "successor": "country", "payload": {"active_nation": t}}
        for t, minor in nations["minors"].items()] + blocks["hub"]["actions"]
    blocks["policies"]["actions"] = [
        {"text": spec["title"].capitalize(), "successor": "policy", "payload": {"active_policy": p}}
        for p, spec in policies.items()] + blocks["policies"]["actions"]
    blocks["country"] = {
        **patterns["country"], "kind": profiled, "binds": ["active_nation"],
        "actions": patterns["country"]["actions"] + [
            {"text": f"{spec['title'].capitalize()}: {{{{ bop.country(active_nation).name }}}}",
             "successor": "setting", "payload": {"active_policy": p}}
            for p, spec in policies.items()]}
    blocks["policy"] = {
        **patterns["policy"], "kind": profiled, "binds": ["active_policy"],
        "actions": patterns["policy"]["actions"] + [
            {"text": f"{{{{ bop.title(active_policy) | capitalize }}}}: {minor['name']}",
             "successor": "setting", "payload": {"active_nation": t}}
            for t, minor in nations["minors"].items()]}
    subject = f"{player!r}, active_nation, active_policy"
    choices = [
        {"text": f"Set to {{{{ bop.level_name(active_policy, {level}) }}}}", "successor": "setting",
         "conditions": [f"bop.can_set({subject}, {level})"],
         "effects": [f"bop.set_policy({subject}, {level})"]}
        for level in range(max(len(spec["levels"]) for spec in policies.values()))]
    _check_names(choices, bound={"active_nation", "active_policy"})
    blocks["setting"] = {
        **patterns["setting"], "kind": profiled, "binds": ["active_nation", "active_policy"],
        "actions": [*choices,
                    {"text": "Back to {{ bop.country(active_nation).name }}", "successor": "country"},
                    {"text": "Back to {{ bop.title(active_policy) }}", "successor": "policy"}]}
    return [{"text": f"Visit {minor['name']}", "successor": "country",
             "payload": {"active_nation": t}} for t, minor in nations["minors"].items()]


def _check_names(choices: list[dict[str, Any]], bound: set[str] = frozenset()) -> None:
    """Refuse a generated choice whose conditions or effects read an undeclared name.

    Only what this codec writes is checked: authored expressions in ``story.yaml``
    are evaluated against the ordinary scoped namespace, roles included. ``bound``
    names the subject keys a generic page binds for its own choices.
    """
    for choice in choices:
        for expr in [*choice.get("conditions", []), *choice.get("effects", [])]:
            names = {n.id for n in ast.walk(ast.parse(expr)) if isinstance(n, ast.Name)}
            if missing := names - DECLARED_NAMES - bound:
                raise ValueError(f"{choice.get('text')!r} reads undeclared {sorted(missing)}: {expr}")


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
