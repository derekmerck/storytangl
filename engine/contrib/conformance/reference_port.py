"""UI-neutral reference port for StoryTangl conformance fixtures.

The module builds a small view model from portable JSON fixtures. Terminal,
Tkinter, and other low-capability clients can render that model in their own
medium without importing engine models or calling the service layer.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, cast


JsonValue = (
    str
    | int
    | float
    | bool
    | None
    | list["JsonValue"]
    | dict[str, "JsonValue"]
)
JsonObject = dict[str, JsonValue]
FragmentRegistry = dict[str, JsonObject]


@dataclass(frozen=True)
class ChoiceControl:
    """A client-neutral choice control description."""

    uid: str | None
    edge_id: str
    label: str
    available: bool
    hotkey: str
    prompt: str
    accepts_kind: str | None = None
    locked_reason: str | None = None
    accepts: JsonObject | None = None
    blockers: tuple[str, ...] = ()
    cost_previews: tuple[str, ...] = ()


@dataclass(frozen=True)
class RenderItem:
    """One observable fixture item for a concrete client to display."""

    role: str
    text: str
    indent: int = 0
    ref_id: str | None = None
    choice: ChoiceControl | None = None
    data: JsonObject | None = None

    def as_text(self) -> str:
        return f"{'  ' * self.indent}{self.text}"


@dataclass(frozen=True)
class RenderDocument:
    """A rendered fixture view model."""

    kind: str
    items: tuple[RenderItem, ...]

    @property
    def choices(self) -> tuple[ChoiceControl, ...]:
        return tuple(item.choice for item in self.items if item.choice is not None)


@dataclass(frozen=True)
class SequenceRenderStep:
    """One rendered step from a multi-envelope fixture sequence."""

    index: int
    envelope: JsonObject
    registry: FragmentRegistry
    document: RenderDocument

    @property
    def lines(self) -> list[str]:
        return format_document(self.document)


def load_fixture(path: Path) -> JsonObject:
    """Load a fixture JSON object."""

    with path.open(encoding="utf-8") as fixture_file:
        payload = json.load(fixture_file)

    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return cast(JsonObject, payload)


def render_fixture_document(payload: JsonObject) -> RenderDocument:
    """Render a RuntimeEnvelope or ProjectedState fixture to a view model."""

    if isinstance(payload.get("fragments"), list):
        return render_runtime_envelope_document(payload)
    if isinstance(payload.get("sections"), list):
        return render_projected_state_document(payload)
    return RenderDocument("unsupported", (_item("fallback", "Unsupported fixture shape."),))


def render_fixture(payload: JsonObject) -> list[str]:
    """Render a fixture to plain text lines."""

    return format_document(render_fixture_document(payload))


def render_sequence_steps(sequence: JsonObject) -> tuple[SequenceRenderStep, ...]:
    """Apply a sequence of RuntimeEnvelope-like payloads through one registry."""

    registry: FragmentRegistry = {}
    steps: list[SequenceRenderStep] = []
    for index, envelope in enumerate(_object_list(sequence.get("envelopes")), start=1):
        registry = apply_runtime_envelope(registry, envelope)
        snapshot = dict(registry)
        steps.append(
            SequenceRenderStep(
                index=index,
                envelope=envelope,
                registry=snapshot,
                document=_render_runtime_document(envelope, snapshot),
            )
        )
    return tuple(steps)


def render_sequence(sequence: JsonObject) -> list[list[str]]:
    """Render every step of a multi-envelope sequence to plain text lines."""

    return [step.lines for step in render_sequence_steps(sequence)]


def apply_runtime_envelope(registry: FragmentRegistry, envelope: JsonObject) -> FragmentRegistry:
    """Return the registry state after applying one RuntimeEnvelope-like payload."""

    next_registry = dict(registry)
    _apply_fragments(next_registry, _object_list(envelope.get("fragments")))
    return next_registry


def format_document(document: RenderDocument) -> list[str]:
    """Format a rendered document as terminal-friendly text lines."""

    return [item.as_text() for item in document.items]


def render_runtime_envelope_document(envelope: JsonObject) -> RenderDocument:
    """Render a RuntimeEnvelope-like JSON object to a generic view model."""

    fragments = _object_list(envelope.get("fragments"))
    registry: FragmentRegistry = {}
    _apply_fragments(registry, fragments)
    return _render_runtime_document(envelope, registry)


def _render_runtime_document(envelope: JsonObject, registry: FragmentRegistry) -> RenderDocument:
    """Render a RuntimeEnvelope-like registry snapshot to a generic view model."""

    scenes = [
        fragment
        for fragment in registry.values()
        if fragment.get("fragment_type") == "group" and fragment.get("group_type") == "scene"
    ]

    items = [_item("title", _runtime_title(envelope))]
    items.extend(_render_command_affordance(envelope))
    visited: set[str] = set()
    if not scenes:
        items.append(_item("empty", "(no scene)"))
    for scene in scenes:
        scene_uid = _text(scene, "uid")
        if scene_uid:
            visited.add(scene_uid)
        member_ids = _string_list(scene.get("member_ids"))
        if not member_ids:
            items.append(_item("empty", "(empty scene)", ref_id=scene_uid))
            continue
        item_count = len(items)
        for member_id in member_ids:
            items.extend(_render_fragment(member_id, registry, envelope, 0, visited))
        if len(items) == item_count:
            items.append(_item("empty", "(empty scene)", ref_id=scene_uid))

    for uid, fragment in registry.items():
        fragment_type = _text(fragment, "fragment_type")
        if uid not in visited and fragment_type != "group":
            items.extend(_render_fragment(uid, registry, envelope, 0, visited))
    items.extend(_render_ux_events(envelope))
    return RenderDocument("runtime_envelope", tuple(items))


def render_projected_state_document(state: JsonObject) -> RenderDocument:
    """Render a ProjectedState-like JSON object to a generic view model."""

    items = [_item("title", "Projected State")]
    channels = _object_list(state.get("channels"))
    if channels:
        items.append(_item("info_label", "Story info:"))
        items.extend(_info_affordance_item(channel) for channel in channels)
    for section in _object_list(state.get("sections")):
        section_id = _text(section, "section_id")
        title = _text(section, "title", "section_id") or "Untitled"
        items.append(_item("projected_section", f"{title}:", ref_id=section_id))
        value = _object(section.get("value"))
        if value is None:
            items.append(_item("empty", "(empty)", indent=1, ref_id=section_id))
            continue
        section_items = _render_section_value(value, section_id)
        if section_items:
            items.extend(section_items)
        else:
            items.append(_item("empty", "(empty)", indent=1, ref_id=section_id))
    return RenderDocument("projected_state", tuple(items))


def _runtime_title(envelope: JsonObject) -> str:
    bits = ["Runtime Envelope"]
    cursor_id = _text(envelope, "cursor_id")
    step = envelope.get("step")
    if cursor_id:
        bits.append(f"cursor={cursor_id}")
    if isinstance(step, int):
        bits.append(f"step={step}")
    return " | ".join(bits)


def _render_command_affordance(envelope: JsonObject) -> list[RenderItem]:
    metadata = _object(envelope.get("metadata"))
    grammar = _object(metadata.get("grammar")) if metadata else None
    if grammar is None:
        return []
    examples = _string_list(grammar.get("examples"))
    hint = f" e.g. {examples[0]}" if examples else ""
    return [
        _item(
            "command_bar",
            f"> Command:{hint}",
            data={"find_edge": {"kind": "command", "command": "<text>"}},
        )
    ]


def _render_ux_events(envelope: JsonObject) -> list[RenderItem]:
    items: list[RenderItem] = []
    for event in _object_list(envelope.get("ux_events")):
        event_id = _text(event, "event_id")
        event_type = _text(event, "event_type") or "notice"
        message = _text(event, "message") or ""
        presentation = _text(event, "presentation") or "inline"
        severity = _text(event, "severity") or "info"
        items.append(
            _item(
                "ux_event",
                f"[{presentation}:{severity}:{event_type}] {message}",
                ref_id=event_id,
                data=event,
            )
        )
    return items


def _info_affordance_item(affordance: JsonObject) -> RenderItem:
    channel_id = _text(affordance, "channel_id") or "info"
    label = _text(affordance, "label") or channel_id
    shortcuts = _string_list(affordance.get("shortcuts"))
    command = f"/info {channel_id}"
    shortcut_text = f" (shortcuts: {_slash_shortcuts(shortcuts)})" if shortcuts else ""
    return _item(
        "info_affordance",
        f"? {label}: {command}{shortcut_text}",
        indent=1,
        ref_id=channel_id,
        data={
            "channel_id": channel_id,
            "label": label,
            "shortcuts": shortcuts,
            "commands": [command, *[f"/{shortcut}" for shortcut in shortcuts]],
        },
    )


def _slash_shortcuts(shortcuts: Sequence[str]) -> str:
    return ", ".join(f"/{shortcut}" for shortcut in shortcuts)


def _apply_fragments(registry: FragmentRegistry, fragments: Sequence[JsonObject]) -> None:
    for fragment in fragments:
        fragment_type = _text(fragment, "fragment_type")
        if fragment_type in {"delete", "update"}:
            target = _object(fragment.get("target")) or {}
            field, key = {
                "fragment": ("uid", "fragment_id"), "rit": ("rit_id", "rit_id"),
                "role": ("media_role", "media_role"), "handle": ("presentation_handle", "handle"),
            }.get(_text(target, "kind"), ("", ""))
            payload = _object(fragment.get("payload"))
            replacement = _object(fragment.get("media"))
            for ref_id, existing in list(registry.items()):
                if not field or target.get(key) is None or existing.get(field) != target[key]:
                    continue
                if field != "uid" and existing.get("fragment_type") != "media":
                    continue
                if fragment_type == "delete":
                    registry.pop(ref_id, None)
                elif not fragment.get("media_action"):
                    if replacement is not None:
                        if existing.get("fragment_type") != "media":
                            continue
                        updated = {**replacement, "uid": ref_id}
                    elif payload is not None:
                        if (
                            existing.get("fragment_type") == "media"
                            and fragment.get("patch_kind", "content") != "presentation"
                        ):
                            continue
                        updated = {**existing, **payload, "uid": ref_id}
                        if fragment.get("patch_kind") == "presentation":
                            for key in ("staging_hints", "hints"):
                                patch = (
                                    payload.get("presentation_hints")
                                    if key == "hints" and "hints" not in payload else payload.get(key)
                                )
                                if key == "hints" and (
                                    "hints" in payload or "presentation_hints" in payload
                                ):
                                    updated["hints"] = patch
                                    updated.pop("presentation_hints", None)
                                hint_patch = _object(patch)
                                if hint_patch is not None:
                                    previous = (
                                        existing.get("hints", existing.get("presentation_hints"))
                                        if key == "hints" else existing.get(key)
                                    )
                                    updated[key] = {**(_object(previous) or {}), **hint_patch}
                    else:
                        continue
                    old_hints = _object(existing.get("staging_hints")) or {}
                    new_hints = _object(updated.get("staging_hints")) or {}
                    if (
                        replacement is not None
                        and existing.get("fragment_type") == "media"
                        and updated.get("fragment_type") == "media"
                        and existing.get("rit_id") is not None
                        and existing.get("rit_id") == updated.get("rit_id")
                        and old_hints.get("media_timing") is not None
                        and new_hints.get("media_timing") is None
                    ):
                        updated["staging_hints"] = {
                            **new_hints, "media_timing": old_hints["media_timing"],
                        }
                    registry[ref_id] = updated
            continue
        uid = _text(fragment, "uid")
        if uid:
            registry[uid] = fragment


def _render_fragment(
    uid: str,
    registry: FragmentRegistry,
    envelope: JsonObject,
    indent: int,
    visited: set[str],
) -> list[RenderItem]:
    fragment = registry.get(uid)
    if fragment is None or uid in visited:
        return []
    visited.add(uid)

    fragment_type = _text(fragment, "fragment_type") or "unknown"
    if fragment_type == "content":
        text = _text(fragment, "content", "text", "label") or ""
        return [_item("content", text, indent=indent, ref_id=uid)]
    if fragment_type == "group":
        return _render_group(fragment, registry, envelope, indent, visited)
    if fragment_type == "attributed":
        return [_render_attributed(fragment, indent)]
    if fragment_type == "media":
        return [_item("media", _render_media(fragment), indent=indent, ref_id=uid)]
    if fragment_type == "kv":
        return _render_kv(fragment, indent)
    if fragment_type == "choice":
        return [_render_choice(fragment, registry, envelope, indent)]
    if fragment_type == "piece":
        return [
            _item(
                "piece",
                _render_piece(fragment),
                indent=indent,
                ref_id=uid,
                data=_piece_data(fragment),
            )
        ]
    if fragment_type == "roll":
        return [_item("roll", _render_roll(fragment), indent=indent, ref_id=uid)]

    label = _text(fragment, "label", "content", "text") or fragment_type
    return [_item("fallback", f"[unsupported {fragment_type}] {label}", indent, uid)]


def _render_group(
    fragment: JsonObject,
    registry: FragmentRegistry,
    envelope: JsonObject,
    indent: int,
    visited: set[str],
) -> list[RenderItem]:
    group_type = _text(fragment, "group_type") or "group"
    member_ids = _string_list(fragment.get("member_ids"))
    uid = _text(fragment, "uid")

    if group_type == "zone":
        label = _fragment_label(fragment, "Zone")
        items = [_item("zone_label", f"{label}:", indent=indent, ref_id=uid)]
        if not member_ids:
            items.append(_item("empty", "(empty)", indent=indent + 1, ref_id=uid))
        for member_id in member_ids:
            items.extend(_render_fragment(member_id, registry, envelope, indent + 1, visited))
        return items

    if group_type == "dialog":
        items = [_item("dialog_label", "Dialog:", indent=indent, ref_id=uid)]
        for member_id in member_ids:
            items.extend(_render_fragment(member_id, registry, envelope, indent + 1, visited))
        return items

    items = []
    for member_id in member_ids:
        items.extend(_render_fragment(member_id, registry, envelope, indent, visited))
    return items or [_item("empty", "(empty group)", indent=indent, ref_id=uid)]


def _render_attributed(fragment: JsonObject, indent: int) -> RenderItem:
    uid = _text(fragment, "uid")
    who = _text(fragment, "who") or "Unknown"
    content = _text(fragment, "content") or ""
    how = _text(fragment, "how")
    if how:
        return _item("attributed", f"{who} [{how}]: {content}", indent=indent, ref_id=uid)

    hints = _object(fragment.get("hints"))
    if hints is None:
        return _item("attributed", f"{who}: {content}", indent=indent, ref_id=uid)

    tags = [
        value
        for key in ("tone", "visibility", "role")
        if isinstance((value := hints.get(key)), str)
    ]
    suffix = f" [{', '.join(tags)}]" if tags else ""
    return _item("attributed", f"{who}{suffix}: {content}", indent=indent, ref_id=uid)


def _render_media(fragment: JsonObject) -> str:
    uid = _text(fragment, "uid") or "media"
    content_format = _text(fragment, "content_format") or "unknown"
    content = _text(fragment, "url", "path", "data", "content") or ""
    status = _text(fragment, "generation_status")
    if content_format == "rit":
        status_text = f" {status}" if status else ""
        return f"[media:{uid}{status_text} {content}]"
    return f"[media:{uid} {content_format} {content}]"


def _render_kv(fragment: JsonObject, indent: int) -> list[RenderItem]:
    uid = _text(fragment, "uid")
    rows = _list(fragment.get("content"))
    items: list[RenderItem] = []
    for row in rows:
        if isinstance(row, list) and len(row) >= 2:
            label = row[0]
            value = row[1]
            items.append(_item("fact", f"{label}: {value}", indent=indent, ref_id=uid))
        elif isinstance(row, dict):
            label = row.get("label") or row.get("key")
            value = row.get("value")
            if label is not None:
                items.append(_item("fact", f"{label}: {value}", indent=indent, ref_id=uid))
    return items or [_item("empty", "(empty facts)", indent=indent, ref_id=uid)]


def _render_choice(
    fragment: JsonObject,
    registry: FragmentRegistry,
    envelope: JsonObject,
    indent: int,
) -> RenderItem:
    uid = _text(fragment, "uid")
    edge_id = _text(fragment, "edge_id")
    if edge_id is None:
        raise ValueError(f"Choice fragment {uid or '<unknown>'} is missing edge_id")
    label = _text(fragment, "text", "label", "content") or uid or "Choice"
    available = fragment.get("available") is not False
    hotkey = _choice_hotkey(fragment) if available else "x"
    accepts = _object(fragment.get("accepts"))
    accepts_kind = _text(accepts, "kind") if accepts is not None else None
    prompt = _accepts_prompt(accepts, registry, envelope)
    locked_reason = None if available else _text(fragment, "locked_reason", "unavailable_reason")
    blockers = tuple(
        _blocker_text(blocker)
        for blocker in _object_list(fragment.get("blockers"))
    )
    cost_previews = tuple(
        _cost_preview_text(preview)
        for preview in _choice_cost_previews(fragment, accepts)
    )

    choice = ChoiceControl(
        uid=uid,
        edge_id=edge_id,
        label=label,
        available=available,
        hotkey=hotkey,
        prompt=prompt,
        accepts_kind=accepts_kind,
        locked_reason=locked_reason,
        accepts=accepts,
        blockers=blockers,
        cost_previews=cost_previews,
    )
    return _item("choice", _choice_text(choice), indent=indent, ref_id=uid, choice=choice)


def _choice_text(choice: ChoiceControl) -> str:
    costs = f" [cost: {'; '.join(choice.cost_previews)}]" if choice.cost_previews else ""
    blockers = f" [blockers: {'; '.join(choice.blockers)}]" if choice.blockers else ""
    if not choice.available:
        suffix = f" [locked: {choice.locked_reason}]" if choice.locked_reason else " [locked]"
        return f"x) {choice.label}{suffix}{blockers}{costs}"
    return f"{choice.hotkey}) {choice.label}{choice.prompt}{costs}"


def _blocker_text(blocker: JsonObject) -> str:
    message = _text(blocker, "message")
    if message:
        return message
    code = _text(blocker, "code", "kind")
    key = _text(blocker, "key")
    need = blocker.get("need")
    have = blocker.get("have")
    parts = [part for part in (code, key) if part]
    if need is not None or have is not None:
        parts.append(f"have {have}, need {need}")
    return ": ".join(parts) if parts else json.dumps(blocker, sort_keys=True)


def _choice_cost_previews(fragment: JsonObject, accepts: JsonObject | None) -> list[JsonObject]:
    previews: list[JsonObject] = []
    hints = _object(fragment.get("ui_hints"))
    if hints is not None:
        previews.extend(_object_list(hints.get("cost_previews")))
    if accepts is not None:
        previews.extend(_object_list(accepts.get("cost_previews")))
    return previews


def _cost_preview_text(preview: JsonObject) -> str:
    ledger_key = _text(preview, "ledger_key") or "cost"
    delta = preview.get("delta")
    unit = _text(preview, "unit")
    sign = "+" if isinstance(delta, (int, float)) and delta > 0 else ""
    unit_text = f" {unit}" if unit else ""
    return f"{ledger_key} {sign}{delta}{unit_text}"


def _choice_hotkey(fragment: JsonObject) -> str:
    hints = _object(fragment.get("ui_hints"))
    hotkey = _text(hints, "hotkey") if hints is not None else None
    return hotkey or "*"


def _accepts_prompt(
    accepts: JsonObject | None,
    registry: FragmentRegistry,
    envelope: JsonObject,
) -> str:
    if accepts is None:
        return ""

    kind = _text(accepts, "kind")
    if not kind or kind == "pick":
        return ""

    if kind == "text":
        placeholder = _text(accepts, "placeholder")
        return f" <text: {placeholder}>" if placeholder else " <text>"

    if kind == "quantity":
        minimum = accepts.get("min")
        maximum = accepts.get("max")
        unit = _text(accepts, "unit")
        bounds = _quantity_bounds(minimum, maximum)
        unit_text = f" {unit}" if unit else ""
        return f" <quantity {bounds}{unit_text}>"

    if kind == "pieces":
        minimum = accepts.get("min")
        maximum = accepts.get("max")
        constraints = _object(accepts.get("constraints"))
        zone_ref = _text(accepts, "target_zone_ref") or _text(constraints, "target_zone_ref")
        zone = registry.get(zone_ref) if zone_ref else None
        zone_label = _fragment_label(zone, zone_ref or "zone") if zone is not None else "zone"
        count = _selection_count(minimum, maximum, "piece")
        return f" <select {count} from {zone_label}>"

    if kind == "place":
        constraints = _object(accepts.get("constraints"))
        source_ref = _text(accepts, "source_zone_ref") or _text(
            constraints, "source_zone_ref"
        )
        target_ref = _text(accepts, "target_zone_ref") or _text(
            constraints, "target_zone_ref"
        )
        source = registry.get(source_ref) if source_ref else None
        target = registry.get(target_ref) if target_ref else None
        source_label = (
            _fragment_label(source, source_ref or "source") if source_ref else "source"
        )
        target_label = (
            _fragment_label(target, target_ref or "target") if target_ref else "target"
        )
        return f" <place from {source_label} to {target_label}>"

    if kind == "compose":
        roles = [
            role
            for part in _object_list(accepts.get("parts"))
            if (role := _text(part, "role")) is not None
        ]
        return f" <compose: {', '.join(roles)}>" if roles else " <compose>"

    if kind == "settings":
        return f" <settings: {'; '.join(map(_knob_prompt, _object_list(accepts.get('knobs'))))}>"

    return f" <{kind}>"


def _knob_prompt(knob: JsonObject) -> str:
    """One knob with every level it has: what stands in brackets, and why any is refused."""
    levels = " | ".join(
        f"[{level['text']}]" if level["value"] == knob["value"]
        else f"{level['text']} (no: {level['blocker']['message']})" if level.get("blocker")
        else str(level["text"])
        for level in _object_list(knob.get("levels"))
    )
    return f"{knob['text']} {levels}"


def _render_piece(fragment: JsonObject) -> str:
    label = _fragment_label(fragment, "piece")
    state = _text(fragment, "display_state")
    realized = fragment.get("realized")
    available = fragment.get("available")
    unavailable_reason = _text(fragment, "unavailable_reason")
    tags: list[str] = []
    if state:
        tags.append(state)
    if realized is False:
        tags.append("offer")
    if available is False:
        tags.append(f"locked: {unavailable_reason}" if unavailable_reason else "locked")
    suffix = f" [{', '.join(tags)}]" if tags else ""
    return f"- {label}{suffix}"


def _piece_data(fragment: JsonObject) -> JsonObject:
    data: JsonObject = {}
    piece_id = _text(fragment, "piece_id")
    zone_ref = _text(fragment, "zone_ref")
    label = _fragment_label(fragment, "piece")
    if piece_id:
        data["piece_id"] = piece_id
    if zone_ref:
        data["zone_ref"] = zone_ref
    if label:
        data["label"] = label
    return data


def _render_roll(fragment: JsonObject) -> str:
    label = _text(fragment, "label") or "Roll"
    kind = _text(fragment, "kind") or "roll"
    outcome = _text(fragment, "outcome") or "unknown"
    inputs = _object(fragment.get("inputs"))
    narrative = _text(fragment, "narrative")
    summary = _roll_input_summary(inputs)
    details = f" {summary}" if summary else ""
    suffix = f" {narrative}" if narrative else ""
    return f"[roll:{kind}] {label}:{details} outcome={outcome}.{suffix}"


def _roll_input_summary(inputs: JsonObject | None) -> str:
    if inputs is None:
        return ""
    dice = _text(inputs, "dice")
    rolled = _list(inputs.get("rolled"))
    modifier = inputs.get("modifier")
    total = inputs.get("total")
    target = inputs.get("target")
    if dice and rolled and isinstance(total, int):
        rolled_text = " + ".join(str(value) for value in rolled)
        modifier_text = f" {modifier:+d}" if isinstance(modifier, int) and modifier else ""
        target_text = f" vs {target}" if isinstance(target, int) else ""
        return f"{dice} rolled {rolled_text}{modifier_text} = {total}{target_text}"
    return json.dumps(inputs, sort_keys=True)


def _render_section_value(value: JsonObject, ref_id: str | None) -> list[RenderItem]:
    value_type = _text(value, "value_type")
    if value_type == "scalar":
        scalar = value.get("value")
        if scalar is None:
            return []
        return [_item("projected_value", str(scalar), indent=1, ref_id=ref_id)]

    if value_type == "kv_list":
        return [
            _item("projected_value", f"{item.get('key')}: {item.get('value')}", 1, ref_id)
            for item in _object_list(value.get("items"))
            if item.get("key") is not None
        ]

    if value_type == "item_list":
        return [
            _item("projected_value", _render_projected_item(item), 1, ref_id)
            for item in _object_list(value.get("items"))
        ]

    if value_type == "table":
        columns = [str(column) for column in _list(value.get("columns"))]
        rows = _list(value.get("rows"))
        items = [_item("projected_value", " | ".join(columns), 1, ref_id)] if columns else []
        for row in rows:
            if isinstance(row, list):
                items.append(
                    _item("projected_value", " | ".join(str(cell) for cell in row), 1, ref_id)
                )
        return items

    if value_type == "badges":
        badges = _list(value.get("items"))
        if not badges:
            return []
        return [_item("projected_value", ", ".join(str(item) for item in badges), 1, ref_id)]

    return [_item("fallback", f"[unsupported {value_type or 'value'}]", indent=1, ref_id=ref_id)]


def _render_projected_item(item: JsonObject) -> str:
    label = _text(item, "label") or "(item)"
    detail = _text(item, "detail")
    tags = [str(tag) for tag in _list(item.get("tags"))]
    extras = [value for value in (detail, ", ".join(tags) if tags else None) if value]
    return f"{label}: {' | '.join(extras)}" if extras else label


def _fragment_label(fragment: JsonObject | None, fallback: str) -> str:
    if fragment is None:
        return fallback
    hints = _object(fragment.get("hints"))
    return (
        (_text(hints, "label_text") if hints is not None else None)
        or _text(fragment, "label", "content", "text", "piece_id")
        or fallback
    )


def _grammar_examples(envelope: JsonObject) -> list[str]:
    metadata = _object(envelope.get("metadata"))
    grammar = _object(metadata.get("grammar")) if metadata is not None else None
    return [item for item in _string_list(grammar.get("examples") if grammar else None)]


def _quantity_bounds(minimum: JsonValue, maximum: JsonValue) -> str:
    if isinstance(minimum, int) and isinstance(maximum, int):
        return f"{minimum}-{maximum}"
    if isinstance(minimum, int):
        return f">= {minimum}"
    if isinstance(maximum, int):
        return f"<= {maximum}"
    return "value"


def _selection_count(minimum: JsonValue, maximum: JsonValue, unit: str) -> str:
    if isinstance(minimum, int) and isinstance(maximum, int) and minimum == maximum:
        noun = unit if minimum == 1 else f"{unit}s"
        return f"{minimum} {noun}"
    if isinstance(minimum, int) and isinstance(maximum, int):
        return f"{minimum}-{maximum} {unit}s"
    return f"{unit}s"


def _item(
    role: str,
    text: str,
    indent: int = 0,
    ref_id: str | None = None,
    choice: ChoiceControl | None = None,
    data: JsonObject | None = None,
) -> RenderItem:
    return RenderItem(
        role=role,
        text=text,
        indent=indent,
        ref_id=ref_id,
        choice=choice,
        data=data,
    )


def _text(record: JsonObject | None, *keys: str) -> str | None:
    if record is None:
        return None
    for key in keys:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _object(value: JsonValue | object) -> JsonObject | None:
    return cast(JsonObject, value) if isinstance(value, dict) else None


def _list(value: JsonValue | object) -> list[JsonValue]:
    return cast(list[JsonValue], value) if isinstance(value, list) else []


def _object_list(value: JsonValue | object) -> list[JsonObject]:
    return [cast(JsonObject, item) for item in _list(value) if isinstance(item, dict)]


def _string_list(value: JsonValue | object) -> list[str]:
    return [item for item in _list(value) if isinstance(item, str)]
