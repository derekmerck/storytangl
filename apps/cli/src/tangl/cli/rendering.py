"""Terminal renderers for StoryTangl CLI output."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Mapping

from tangl.presentation.intent import Knob, SettingsAccepts


JsonMapping = Mapping[str, Any]

#: Fragment types a line-oriented renderer draws nothing for. Choices render
#: through the choice list and control fragments carry no reader-facing text.
STRUCTURAL_FRAGMENT_TYPES = frozenset({"choice", "control"})


def create_terminal_renderer(style: str) -> PlainTerminalRenderer:
    if style == "plain":
        return PlainTerminalRenderer()
    if style == "rich":
        return RichTerminalRenderer()
    raise ValueError(f"Unknown terminal renderer: {style}")


class PlainTerminalRenderer:
    """Line-oriented renderer used by the default cmd2 shell."""

    def emit(self, cmd: Any, renderables: list[Any]) -> None:
        for renderable in renderables:
            cmd.poutput(str(renderable))

    def story_update(
        self,
        *,
        fragments: list[Any],
        choices: list[Any],
        ux_events: list[Any] | None = None,
        metadata: JsonMapping | None = None,
        title: str = "Story Update",
    ) -> list[Any]:
        if not fragments and not ux_events:
            return ["No journal entries available."]

        lines: list[Any] = [f"{title}:", "-------------------------"]
        for fragment in fragments:
            lines.extend(_plain_fragment_lines(fragment))

        lines.extend(_plain_ux_event_lines(ux_events or []))
        lines.extend(self._choice_lines(choices))
        return lines

    def story_created(
        self,
        *,
        title: str,
        ledger_id: Any,
        fragments: list[Any],
        choices: list[Any],
        ux_events: list[Any] | None = None,
        metadata: JsonMapping | None = None,
        banner: str | None = None,
    ) -> list[Any]:
        lines: list[Any] = [f"\nCreated story: {title}"]
        if ledger_id is not None:
            lines.append(f"Ledger ID: {ledger_id}\n")

        if fragments:
            lines.append(banner or "--- Story Begins ---")
            for fragment in fragments:
                lines.extend(_plain_fragment_lines(fragment))
            lines.append("")

        lines.extend(_plain_ux_event_lines(ux_events or []))
        if choices:
            lines.extend(self._choice_lines(choices, no_choices_text="(No choices available)"))
        else:
            lines.append("(No choices available)")

        lines.append("\nUse 'do <number>' to make a choice.")
        return lines

    def projected_state(self, payload: JsonMapping) -> list[Any]:
        sections = payload.get("sections")
        if not isinstance(sections, list):
            return [f"{key}: {value}" for key, value in payload.items()]
        if not sections:
            return ["No status data available."]

        lines: list[Any] = []
        for index, section in enumerate(sections):
            if not isinstance(section, Mapping):
                lines.append(str(section))
                continue

            title = section.get("title") or section.get("section_id") or "Section"
            lines.append(f"{title}:")
            section_lines = _projected_section_lines(section)
            if not section_lines:
                lines.append("  (No details)")
            else:
                lines.extend(f"  {line}" for line in section_lines)
            if index < len(sections) - 1:
                lines.append("")
        return lines

    def diagnostic(self) -> list[Any]:
        renderables = self.story_update(
            title="Diagnostic Envelope",
            fragments=_diagnostic_fragments(),
            choices=_diagnostic_choices(),
            ux_events=_diagnostic_ux_events(),
            metadata=_diagnostic_metadata(),
        )
        renderables.append("")
        renderables.append("Projected State:")
        renderables.extend(self.projected_state(_diagnostic_projected_state()))
        return renderables

    def choices(self, choices: list[Any]) -> list[Any]:
        """The choice list alone, for a page the reader is still working on."""
        return self._choice_lines(choices)

    def _choice_lines(
        self,
        choices: list[Any],
        *,
        no_choices_text: str = "No available choices.",
    ) -> list[Any]:
        if not choices:
            return [no_choices_text]

        lines: list[Any] = ["Choices:"]
        knobs = 0
        # Positional: the number a reader types is the choice's place in the
        # list, so a refused row takes its number out of circulation rather
        # than handing it to the next live one. Live rows run 1, 3, 6 with the
        # gaps where the refusals are.
        for index, choice in enumerate(choices, start=1):
            label = _choice_label(choice)
            if _choice_active(choice):
                hint = _choice_input_hint(choice)
                lines.append(
                    f"{index}. {label}{f' {hint}' if hint else ''}"
                    f"{_choice_cost_suffix(choice)}"
                )
                panel = settings_lines(choice, first=knobs)
                lines.extend(f"   {line}" for line in panel)
                knobs += len(settings_knobs(choice))
                continue

            if replacement := _choice_refusal_text(choice):
                lines.append(f"x) {replacement}{_choice_cost_suffix(choice)}")
                continue

            reason = _read(choice, "unavailable_reason")
            reason_text = f" [locked: {reason}]" if reason else " [locked]"
            lines.append(
                f"x) {label}{reason_text}{_choice_blocker_suffix(choice)}"
                f"{_choice_cost_suffix(choice)}"
            )
        return lines


class RichTerminalRenderer(PlainTerminalRenderer):
    """Rich renderer for the optional ``tangl-cli-rich`` entry point."""

    def __init__(self) -> None:
        try:
            __import__("rich")
        except ImportError as exc:
            raise RuntimeError(
                "Install StoryTangl with the cli-rich extra to use Rich output"
            ) from exc

    def emit(self, cmd: Any, renderables: list[Any]) -> None:
        from rich.console import Console

        console = Console(
            file=cmd.stdout,
            width=min(_terminal_width(), 100),
            no_color=("NO_COLOR" in os.environ) or not _isatty(cmd.stdout),
        )
        for renderable in renderables:
            console.print(renderable)

    def story_update(
        self,
        *,
        fragments: list[Any],
        choices: list[Any],
        ux_events: list[Any] | None = None,
        metadata: JsonMapping | None = None,
        title: str = "Story Update",
    ) -> list[Any]:
        if not fragments and not ux_events:
            return [_rich_text("No journal entries available.", style="dim")]

        renderables: list[Any] = [_rich_rule(title)]
        for fragment in fragments:
            renderables.extend(_rich_fragment_renderables(fragment))

        renderables.extend(_rich_ux_events(ux_events or []))
        renderables.append(_rich_choices(choices))
        return renderables

    def story_created(
        self,
        *,
        title: str,
        ledger_id: Any,
        fragments: list[Any],
        choices: list[Any],
        ux_events: list[Any] | None = None,
        metadata: JsonMapping | None = None,
        banner: str | None = None,
    ) -> list[Any]:
        renderables: list[Any] = [_rich_text(f"Created story: {title}", style="bold")]
        if ledger_id is not None:
            renderables.append(_rich_text(f"Ledger ID: {ledger_id}", style="dim"))
        if fragments:
            renderables.append(_rich_text(banner) if banner else _rich_rule("Story Begins"))
            for fragment in fragments:
                renderables.extend(_rich_fragment_renderables(fragment))
        renderables.extend(_rich_ux_events(ux_events or []))
        renderables.append(_rich_choices(choices, no_choices_text="(No choices available)"))
        renderables.append(_rich_text("Use 'do <number>' to make a choice.", style="dim"))
        return renderables

    def choices(self, choices: list[Any]) -> list[Any]:
        return [_rich_choices(choices)]

    def projected_state(self, payload: JsonMapping) -> list[Any]:
        sections = payload.get("sections")
        if not isinstance(sections, list):
            return [self._fallback_table("Info", payload.items())]
        if not sections:
            return [_rich_text("No status data available.", style="dim")]

        renderables: list[Any] = []
        for section in sections:
            if not isinstance(section, Mapping):
                renderables.append(_rich_text(str(section)))
                continue
            title = str(section.get("title") or section.get("section_id") or "Section")
            value = section.get("value")
            if isinstance(value, Mapping) and value.get("value_type") == "table":
                table = _rich_projected_table(title, value)
                if table is not None:
                    renderables.append(table)
                    continue

            lines = _projected_section_lines(section)
            if not lines:
                lines = ["(No details)"]
            renderables.append(self._fallback_table(title, _line_pairs(lines)))
        return renderables

    def _fallback_table(self, title: str, pairs: Any) -> Any:
        from rich.table import Table

        table = Table.grid(padding=(0, 2))
        table.title = title
        table.add_column(style="bold")
        table.add_column()
        for key, value in pairs:
            table.add_row(str(key), str(value))
        return table


def _plain_fragment_lines(fragment: Any) -> list[str]:
    ftype = _read(fragment, "fragment_type")
    if ftype in STRUCTURAL_FRAGMENT_TYPES:
        return []
    if ftype == "attributed":
        who = _read(fragment, "who") or _read(fragment, "speaker") or "Someone"
        how = _read(fragment, "how")
        content = _fragment_text(fragment)
        aside = f" ({how})" if how else ""
        return [f"{str(who).upper()}{aside}: {content}"]
    if ftype == "media":
        role = _read(fragment, "media_role") or _read(fragment, "role") or "media"
        return [f"[{role}: {_media_name(fragment)}]"]
    if ftype == "kv":
        content = _read(fragment, "content")
        if isinstance(content, list):
            return _kv_lines(content)
    if ftype == "piece":
        piece_id = _read(fragment, "piece_id")
        label = _fragment_text(fragment)
        return [f"[{piece_id}] {label}" if piece_id else label]
    if ftype == "group":
        return [_group_line(fragment)]

    text = _fragment_text(fragment)
    if text:
        return [text]
    unsupported = _unsupported_line(fragment)
    return [unsupported] if unsupported else []


def _rich_fragment_renderables(fragment: Any) -> list[Any]:
    ftype = _read(fragment, "fragment_type")
    if ftype in STRUCTURAL_FRAGMENT_TYPES:
        return []
    if ftype == "attributed":
        who = _read(fragment, "who") or _read(fragment, "speaker") or "Someone"
        how = _read(fragment, "how")
        text = _rich_text(str(who), style="bold")
        if how:
            text.append(f" ‹{how}›", style="italic dim")
        text.append(f"\n{_fragment_text(fragment)}")
        return [text]
    if ftype == "media":
        return [_rich_media_placeholder(fragment)]
    if ftype == "kv":
        content = _read(fragment, "content")
        if isinstance(content, list):
            return [_rich_kv_table(content)]
    if ftype == "piece":
        piece_id = _read(fragment, "piece_id")
        label = _fragment_text(fragment)
        text = f"[{piece_id}] {label}" if piece_id else label
        return [_rich_text(text)]
    if ftype == "group":
        return [_rich_text(_group_line(fragment), style="dim")]

    content_format = _read(fragment, "content_format")
    text = _fragment_text(fragment)
    if content_format == "md":
        try:
            from rich.markdown import Markdown

            return [Markdown(text)]
        except ImportError:
            return [_rich_text(text)]
    if text:
        return [_rich_text(text)]
    unsupported = _unsupported_line(fragment)
    return [_rich_text(unsupported, style="dim")] if unsupported else []


def _rich_choices(choices: list[Any], *, no_choices_text: str = "No available choices.") -> Any:
    if not choices:
        return _rich_text(no_choices_text, style="dim")

    from rich.table import Table
    from rich.text import Text

    table = Table.grid(padding=(0, 2))
    table.title = "Choices"
    table.add_column(justify="right", style="bold")
    table.add_column()
    table.add_column(style="dim")

    knobs = 0
    for index, choice in enumerate(choices, start=1):
        label = _choice_label(choice)
        if _choice_active(choice):
            details = " · ".join(
                detail
                for detail in (_choice_input_hint(choice), _choice_cost_text(choice))
                if detail
            )
            table.add_row(str(index), label, details)
            for line in settings_lines(choice, first=knobs):
                table.add_row("", Text(line), "")
            knobs += len(settings_knobs(choice))
            continue

        reason = _read(choice, "unavailable_reason")
        state = f"locked: {reason}" if reason else "locked"
        if replacement := _choice_refusal_text(choice):
            label, state = replacement, "locked"
        elif blockers := _choice_blocker_messages(choice):
            state = f"{state}; blockers: {'; '.join(blockers)}"
        costs = _choice_cost_text(choice)
        if costs:
            state = f"{state}; {costs}"
        table.add_row("x", Text(label, style="dim"), Text(state, style="yellow"))
    return table


def _rich_kv_table(items: list[Any]) -> Any:
    from rich.table import Table

    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold")
    table.add_column()
    for item in items:
        if isinstance(item, Mapping):
            table.add_row(str(item.get("key", "")), str(item.get("value", "")))
    return table


def _rich_media_placeholder(fragment: Any) -> Any:
    from rich.panel import Panel

    role = _read(fragment, "media_role") or _read(fragment, "role") or "media"
    return Panel(_media_name(fragment), title=str(role), expand=False)


def _rich_projected_table(title: str, value: JsonMapping) -> Any | None:
    from rich.table import Table

    columns = value.get("columns")
    rows = value.get("rows")
    if not isinstance(columns, list) or not isinstance(rows, list):
        return None

    table = Table(title=title, padding=(0, 2))
    for column in columns:
        table.add_column(str(column))
    for row in rows:
        if isinstance(row, list):
            table.add_row(*(str(cell) for cell in row))
    return table


def _rich_text(text: str, *, style: str | None = None) -> Any:
    from rich.text import Text

    return Text(text, style=style)


def _rich_rule(title: str) -> Any:
    from rich.rule import Rule

    return Rule(title)


def _plain_ux_event_lines(events: list[Any]) -> list[str]:
    lines: list[str] = []
    for event in events:
        presentation = _read(event, "presentation", "inline")
        event_type = _read(event, "event_type", "notice")
        message = _read(event, "message", "")
        prefix = "!" if presentation == "interrupt" else ">"
        lines.append(f"{prefix} {event_type}: {message}")
    return lines


def _rich_ux_events(events: list[Any]) -> list[Any]:
    styles = {
        "info": "cyan",
        "success": "green",
        "warning": "yellow",
        "error": "bold red",
    }
    renderables: list[Any] = []
    for event in events:
        event_type = _read(event, "event_type", "notice")
        message = _read(event, "message", "")
        severity = _read(event, "severity", "info")
        presentation = _read(event, "presentation", "inline")
        marker = "!" if presentation == "interrupt" else ">"
        renderables.append(
            _rich_text(
                f"{marker} {event_type}: {message}",
                style=styles.get(str(severity), "cyan"),
            )
        )
    return renderables


def _diagnostic_fragments() -> list[JsonMapping]:
    return [
        {
            "fragment_type": "content",
            "content_format": "md",
            "content": "You unfold the **permit** beside a guttering blue lamp.",
        },
        {
            "fragment_type": "attributed",
            "who": "Bek",
            "how": "without expression",
            "content": "There is nothing wrong with that permit.",
        },
        {
            "fragment_type": "media",
            "media_role": "narrative_image",
            "content": "/diagnostic/permit-9472.jpg",
        },
        {
            "fragment_type": "kv",
            "content": [
                {"key": "permit_seal", "value": "Imperial", "emphasis": "ok"},
                {"key": "permit_expiry", "value": "expired", "emphasis": "danger"},
                {"key": "origin", "value": "Kalden", "emphasis": "warn"},
            ],
        },
        {
            "fragment_type": "mystery_widget",
            "content": "Unknown fragments remain visible as fallback text.",
        },
    ]


def _diagnostic_ux_events() -> list[JsonMapping]:
    return [
        {
            "event_type": "shift_bell",
            "message": "Ten minutes remain in the shift.",
            "presentation": "interrupt",
            "replay": False,
            "severity": "warning",
        },
        {
            "event_type": "edge_not_found",
            "message": "I couldn't match 'wave permit' to an available action.",
            "presentation": "inline",
            "replay": False,
            "severity": "warning",
        },
    ]


def _diagnostic_choices() -> list[JsonMapping]:
    return [
        {
            "label": "Verify ID against registry",
            "available": True,
            "cost_previews": (
                {"ledger_key": "time", "delta": -1, "unit": "minute"},
            ),
        },
        {"label": "Deny passage", "available": True},
        {
            "label": "Allow passage",
            "available": False,
            "unavailable_reason": "Permit expired",
        },
    ]


def _diagnostic_metadata() -> JsonMapping:
    return {
        "world": "diagnostic",
        "story": "renderer",
        "cursor": "credential_gate",
        "info_state": {
            "available_channels": ["ui-map", "ui-inventory", "ui-registry"]
        },
    }


def _diagnostic_projected_state() -> JsonMapping:
    return {
        "sections": [
            {
                "section_id": "shift",
                "title": "Shift",
                "value": {
                    "value_type": "kv_list",
                    "items": [
                        {"key": "remaining", "value": "42/90 min"},
                        {"key": "candidates", "value": "3 of 8"},
                    ],
                },
            },
            {
                "section_id": "directives",
                "title": "Directives",
                "value": {
                    "value_type": "item_list",
                    "items": [
                        {
                            "label": "Imperial citizens",
                            "detail": "allowed",
                            "tags": ["policy"],
                        },
                        {
                            "label": "Eastern merchants",
                            "detail": "denied",
                            "tags": ["embargo"],
                        },
                    ],
                },
            },
            {
                "section_id": "tags",
                "title": "Tags",
                "value": {
                    "value_type": "badges",
                    "items": ["merchant", "flagged", "kalden"],
                },
            },
            {
                "section_id": "score",
                "title": "Score",
                "value": {"value_type": "scalar", "value": 21},
            },
            {
                "section_id": "candidates",
                "title": "Candidates",
                "value": {
                    "value_type": "table",
                    "columns": ["Candidate", "Decision"],
                    "rows": [["Bek Tarsus", "Review"], ["Tomi Ren", "Denied"]],
                },
            },
        ]
    }


def _projected_section_lines(section: JsonMapping) -> list[str]:
    value = section.get("value")
    if not isinstance(value, Mapping):
        return [str(value)] if value is not None else []

    value_type = value.get("value_type")
    if value_type == "kv_list":
        items = value.get("items")
        if not isinstance(items, list):
            return []
        return [
            f"{item.get('key')}: {item.get('value')}"
            for item in items
            if isinstance(item, Mapping) and item.get("key") is not None
        ]
    if value_type == "item_list":
        return _item_list_lines(value.get("items"))
    if value_type == "table":
        return _table_lines(value)
    if value_type == "badges":
        badges = value.get("items")
        if isinstance(badges, list) and badges:
            return [", ".join(str(item) for item in badges)]
        return []
    if value_type == "scalar":
        scalar = value.get("value")
        return [str(scalar)] if scalar is not None else []
    return [str(value)]


def _item_list_lines(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    lines: list[str] = []
    for item in items:
        if not isinstance(item, Mapping):
            continue
        label = item.get("label")
        if label is None:
            continue
        line = str(label)
        detail = item.get("detail")
        tags = item.get("tags")
        extras: list[str] = []
        if detail:
            extras.append(str(detail))
        if isinstance(tags, list) and tags:
            extras.append(", ".join(str(tag) for tag in tags))
        if extras:
            line = f"{line}: {' | '.join(extras)}"
        lines.append(line)
    return lines


def _table_lines(value: JsonMapping) -> list[str]:
    columns = value.get("columns")
    rows = value.get("rows")
    if not isinstance(columns, list) or not isinstance(rows, list):
        return []
    lines = [" | ".join(str(column) for column in columns)]
    for row in rows:
        if isinstance(row, list):
            lines.append(" | ".join(str(cell) for cell in row))
    return lines


def _kv_lines(items: list[Any]) -> list[str]:
    return [
        f"{item.get('key')}: {item.get('value')}"
        for item in items
        if isinstance(item, Mapping) and item.get("key") is not None
    ]


def _line_pairs(lines: list[str]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in lines:
        if ": " in line:
            key, value = line.split(": ", 1)
            pairs.append((key, value))
        else:
            pairs.append(("", line))
    return pairs


def _media_name(fragment: Any) -> str:
    """Name a media fragment for the text floor.

    The DTO projects RIT-backed media as the resource's name (see
    ``MediaFragment._encode_binary_content``), so ``content`` is normally a
    plain string by the time it reaches here. JSON placeholders expose only
    their named resource and unresolved reason. The attribute probe stays for
    fragments still holding a live resource object, and accepts only string-ish
    values: feeding an object repr through ``_basename`` used to splice everything
    after the last path separator into the narrative.
    """

    content = _read(fragment, "content")
    if _read(fragment, "content_format") == "json" and isinstance(content, Mapping):
        reason = content.get("unresolved_reason")
        if isinstance(reason, str) and reason.strip():
            name = content.get("name")
            label = _basename(name.strip()) if isinstance(name, str) and name.strip() else (
                _read(fragment, "media_role") or "media"
            )
            return f"{label} (unresolved: {reason.strip()})"
    for attr in ("label", "path"):
        value = getattr(content, attr, None)
        if isinstance(value, (str, Path)) and str(value).strip():
            return _basename(str(value))
    for attr in ("text", "fallback_text"):
        value = _read(fragment, attr)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if isinstance(content, str) and content.strip():
        return _basename(content.strip())
    return _read(fragment, "media_role") or "media"


def _nested_label(fragment: Any) -> str:
    """Best human-readable label from a fragment's payload or its hints.

    Reads named fields only. The point of the surrounding code is that a
    payload we cannot render must never be stringified wholesale into the
    reader's narrative.
    """

    hints = _read(fragment, "hints") or _read(fragment, "presentation_hints")
    for source in (fragment, _read(fragment, "content"), hints):
        if not isinstance(source, Mapping) and source is not fragment:
            continue
        for key in ("label_text", "label", "title", "text", "name"):
            value = _read(source, key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def _group_line(fragment: Any) -> str:
    """Name a group, and say so when it is empty.

    A group is a relational overlay: its members are peer fragments that render
    themselves, so this draws the group's own identity and never its contents.
    An empty one still has to appear -- a targetable zone with nothing in it is
    a thing the reader can act on, and silence would delete it from the story.
    """

    name = (
        _nested_label(fragment)
        or _stringly(_read(fragment, "zone_role"))
        or _stringly(_read(fragment, "group_type"))
        or "group"
    )
    members = _read(fragment, "member_ids") or ()
    return f"[{name}]" if members else f"[{name}] (empty)"


def _stringly(value: Any) -> str:
    """A plain string for a value that may be an enum, or empty."""

    if value is None:
        return ""
    text = str(getattr(value, "value", value)).strip()
    return text.replace("_", " ") if text else ""


def _unsupported_line(fragment: Any) -> str:
    """Placeholder for a fragment this renderer has no case for.

    Extension fragments round-trip through ``fragment_from_dto`` precisely so
    an unknown one survives to the client, so dropping it silently loses
    content the contract promises to carry. Named fields only -- the raw
    payload never reaches the reader.
    """

    content = _read(fragment, "content")
    if not content or isinstance(content, str):
        return ""

    kind = (
        _stringly(_read(content, "kind") if isinstance(content, Mapping) else None)
        or _stringly(_read(content, "type") if isinstance(content, Mapping) else None)
        or _stringly(_read(fragment, "fragment_type"))
        or "fragment"
    )
    label = _nested_label(fragment)
    return f"[unsupported {kind}] {label}" if label else f"[unsupported {kind}]"


def _fragment_text(fragment: Any) -> str:
    """Text for a fragment, or empty when it carries none.

    Returns ``""`` rather than ``str(fragment)``. A fragment whose content is
    not a string is either structural or malformed, and in both cases dumping
    its repr splices a dict or an object into the reader's narrative. Callers
    drop empty text, so an unrenderable fragment goes quiet instead.
    """

    for attr in ("content", "text", "label"):
        value = _read(fragment, attr)
        if isinstance(value, str) and value.strip():
            return value.strip().replace("_", " ")
    return ""


def _choice_label(choice: Any) -> str:
    label = _read(choice, "label") or _read(choice, "content") or _read(choice, "text")
    return str(label or _read(choice, "uid") or "choice").replace("_", " ")


def _choice_active(choice: Any) -> bool:
    available = _read(choice, "available")
    if available is not None:
        return bool(available)
    return bool(_read(choice, "active", True))


def _choice_refusal_text(choice: Any) -> str | None:
    """Return the blocker message that stands in for a refused choice's text.

    A world says so per blocker; nothing here decides whether a sentence is
    complete. First one wins, the same rule the message itself follows.
    """

    for blocker in _read(choice, "blockers", ()) or ():
        if _read(blocker, "replaces_text") and (message := _read(blocker, "message")):
            return str(message)
    return None


def _choice_blocker_messages(choice: Any) -> list[str]:
    blockers = _read(choice, "blockers", ()) or ()
    if not isinstance(blockers, (list, tuple)):
        return []
    return [
        str(_read(blocker, "message") or _read(blocker, "code"))
        for blocker in blockers
        if _read(blocker, "message") or _read(blocker, "code")
    ]


def _choice_blocker_suffix(choice: Any) -> str:
    messages = _choice_blocker_messages(choice)
    return f" [blockers: {'; '.join(messages)}]" if messages else ""


def _choice_cost_text(choice: Any) -> str:
    previews = _read(choice, "cost_previews", ()) or ()
    if not isinstance(previews, (list, tuple)):
        return ""

    labels: list[str] = []
    for preview in previews:
        ledger_key = _read(preview, "ledger_key")
        delta = _read(preview, "delta")
        if not isinstance(ledger_key, str) or not isinstance(delta, (int, float)):
            continue
        sign = "+" if delta > 0 else ""
        unit = _read(preview, "unit")
        unit_text = f" {unit}" if isinstance(unit, str) and unit else ""
        labels.append(f"{ledger_key.replace('_', ' ')} {sign}{delta}{unit_text}")
    return f"cost: {'; '.join(labels)}" if labels else ""


def _choice_cost_suffix(choice: Any) -> str:
    text = _choice_cost_text(choice)
    return f" [{text}]" if text else ""


def _choice_input_hint(choice: Any) -> str:
    accepts = _read(choice, "accepts")
    if not isinstance(accepts, Mapping):
        return ""

    kind = accepts.get("kind")
    if kind == "quantity":
        bounds = "-".join(
            str(value)
            for value in (accepts.get("min"), accepts.get("max"))
            if value is not None
        )
        unit = f" {accepts['unit']}" if accepts.get("unit") else ""
        return f"<quantity{f' {bounds}' if bounds else ''}{unit}>"
    if kind == "pieces":
        minimum = accepts.get("min", 1)
        maximum = accepts.get("max", 1)
        count = str(minimum) if minimum == maximum else f"{minimum}-{maximum}"
        return f"<piece ids: {count}>"
    if kind == "text":
        return "<text>"
    if kind == "settings":
        count = len(_read(choice, "changes") or {})
        return f"<{count or 'no'} change{'' if count == 1 else 's'}>"
    if kind not in {None, "pick"}:
        return f"<{kind}: --payload JSON>"
    return ""


def settings_accepts(choice: Any) -> SettingsAccepts | None:
    """The panel a choice carries, if a reader can use it now."""
    accepts = _read(choice, "accepts")
    if not isinstance(accepts, Mapping) or accepts.get("kind") != "settings":
        return None
    return SettingsAccepts.model_validate(accepts) if _choice_active(choice) else None


def settings_knobs(choice: Any) -> list[Knob]:
    """A choice's knobs in the order they are lettered."""
    panel = settings_accepts(choice)
    return panel.arranged() if panel else []


def knob_letter(index: int) -> str:
    """``a`` to ``z``, then ``aa``, as a spreadsheet names its columns."""
    letters = ""
    while index >= 0:
        letters = chr(ord("a") + index % 26) + letters
        index = index // 26 - 1
    return letters


def settings_lines(choice: Any, *, first: int = 0) -> list[str]:
    """Draw a panel with the reader's unsent changes in place.

    Each knob is drawn with every level it has, and the one that would stand in
    brackets. ``first`` continues the lettering of an earlier panel on the page.
    """
    panel = settings_accepts(choice)
    if panel is None:
        return []
    changes = _read(choice, "changes") or {}
    lines: list[str] = []
    heading = None
    for index, knob in enumerate(panel.arranged(), start=first):
        group = knob.at.get(panel.arrange[0]) if panel.arrange else None
        if group is not None and group != heading:
            lines.append(f"{group}:")
        heading = group
        value = changes.get(knob.key, knob.value)
        levels = " | ".join(
            f"[{level.text}]" if level.value == value
            else f"{level.text} (no: {level.blocker.message})" if level.blocker
            else level.text
            for level in knob.levels)
        was = f"  (was {knob.level(knob.value).text})" if knob.key in changes else ""
        lines.append(f"  {knob_letter(index)}. {knob.text}: {levels}{was}")
    return lines


def _read(source: Any, key: str, default: Any = None) -> Any:
    if isinstance(source, Mapping):
        return source.get(key, default)
    return getattr(source, key, default)


def _basename(value: str) -> str:
    return Path(value).name or value


def _terminal_width() -> int:
    try:
        return os.get_terminal_size().columns
    except OSError:
        return 80


def _isatty(stream: Any) -> bool:
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())
