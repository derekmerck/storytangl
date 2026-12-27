from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO, cast
from uuid import UUID

from cmd2 import CommandSet, with_argparser, with_default_category

from tangl.presentation.projection import BrandingValue, ProjectedState
from tangl.service.exceptions import InvalidOperationError
from tangl.service.media import MediaContentProfile, MediaRenderProfile

from ..rendering import (
    _choice_blocker_messages,
    _choice_refusal_text,
    knob_letter,
    settings_knobs,
)
from tangl.service.response import (
    CommandEdgeQuery,
    DirectEdgeRequest,
    FindEdgeRequest,
    RuntimeEnvelope,
)


if TYPE_CHECKING:
    from ..app import StoryTanglCLI


class _EndRaises:
    """A stream whose end raises ``EOFError``, as ``input()``'s does.

    cmd2 reads an alternate stream (``use_rawinput`` off) as the text "eof"
    once it runs out, which a reader may also type. Read through this, the end
    of the stream and the word stay different.
    """

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream

    def readline(self) -> str:
        line = self._stream.readline()
        if not line:
            raise EOFError
        return line

    def isatty(self) -> bool:
        return self._stream.isatty()


@dataclass(frozen=True)
class _CachedChoice:
    edge_id: UUID
    label: str
    available: bool
    unavailable_reason: str | None
    accepts: dict[str, Any] | None
    blockers: tuple[dict[str, Any], ...]
    cost_previews: tuple[dict[str, Any], ...]
    payload: Any = None
    #: Settings the reader has changed and not made, by knob key.
    changes: dict[str, str | int] = field(default_factory=dict)


@with_default_category("Story")
class StoryController(CommandSet):
    """Story commands backed by :class:`tangl.service.ServiceManager`."""

    _cmd: StoryTanglCLI

    def __init__(self) -> None:
        super().__init__()
        self._current_story_update: list[dict[str, Any]] = []
        self._current_choices: list[_CachedChoice] = []
        self._current_ux_events: list[dict[str, Any]] = []
        self._current_metadata: dict[str, Any] = {}
        self._current_cursor_id: str | None = None
        self._current_step: int | None = None

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _require_story_context(self) -> bool:
        if self._cmd.user_id is None:
            self._cmd.poutput("No active user. Create or select a user first.")
            return False
        if self._cmd.ledger_id is None:
            self._cmd.poutput("No active ledger. Set a ledger with `user set_ledger <uuid>`.")
            return False
        return True

    def show_envelope(self, envelope: RuntimeEnvelope) -> None:
        """Adopt a runtime envelope as the current update and render it."""
        self._apply_runtime_envelope(envelope)
        self._render_current_story_update()

    def _render_current_story_update(self) -> None:
        self._cmd.emit_terminal(
            self._cmd.terminal_renderer.story_update(
                fragments=self._current_story_update,
                choices=self._current_choices,
                ux_events=self._current_ux_events,
                metadata=self._current_metadata,
            )
        )

    def _load_choices_from_fragments(self) -> list[_CachedChoice]:
        """Extract actionable choices from the canonical fragment DTO stream."""

        choices: list[_CachedChoice] = []
        for index, fragment in enumerate(self._current_story_update):
            if fragment.get("fragment_type") != "choice":
                continue

            edge_id = fragment.get("edge_id")
            if edge_id is None:
                raise ValueError(
                    f"Choice fragment at index {index} is missing required edge_id: {fragment!r}"
                )

            accepts = fragment.get("accepts")
            blockers = fragment.get("blockers")
            ui_hints = fragment.get("ui_hints")
            cost_previews: list[dict[str, Any]] = []
            for source in (ui_hints, accepts):
                if not isinstance(source, dict):
                    continue
                previews = source.get("cost_previews")
                if isinstance(previews, list):
                    cost_previews.extend(
                        dict(preview)
                        for preview in previews
                        if isinstance(preview, dict)
                    )
            choices.append(
                _CachedChoice(
                    edge_id=UUID(str(edge_id)),
                    label=str(fragment.get("text") or "choice"),
                    available=bool(fragment.get("available", True)),
                    unavailable_reason=fragment.get("unavailable_reason"),
                    accepts=dict(accepts) if isinstance(accepts, dict) else None,
                    payload=fragment.get("payload"),
                    blockers=tuple(
                        dict(blocker)
                        for blocker in blockers
                        if isinstance(blocker, dict)
                    )
                    if isinstance(blockers, list)
                    else (),
                    cost_previews=tuple(cost_previews),
                )
            )

        return choices

    def _call_service(self, method_name: str, **params: Any) -> Any:
        return self._cmd.call_service(method_name, **params)

    def _world_banner(self, world_id: str) -> str | None:
        """The banner a world brands itself with for text clients, if it has one.

        It is one of the world's media (``banner_media``), read like any other,
        with the engine's version where it says ``{version}``. A transport that
        can't fetch world media, as the remote one can't yet, opens without it.
        """

        state = cast(ProjectedState, self._call_service(
            "get_world_info", world_id=world_id, channels=["ui-branding"],
        ))
        brand = next(s.value for s in state.sections if isinstance(s.value, BrandingValue))
        if brand.banner_media is None:
            return None
        try:
            payload = self._call_service(
                "get_world_media", world_id=world_id, media=brand.banner_media,
                render_profile=MediaRenderProfile(content_profile=MediaContentProfile.PASSTHROUGH),
            )
        except InvalidOperationError:
            return None
        if payload is None or payload["content_format"] != "path" or payload["media_type"] != "text":
            return None
        banner = Path(payload["path"]).read_text(encoding="utf-8")
        return banner.replace("{version}", self._cmd.display_version).rstrip("\n")

    def _apply_runtime_envelope(self, envelope: RuntimeEnvelope) -> None:
        payload = envelope.to_dto()
        cursor_id = payload.get("cursor_id")
        step = payload.get("step")
        fragments = payload["fragments"]
        ux_events = payload.get("ux_events", [])
        guidance_only = (
            not fragments
            and bool(ux_events)
            and bool(self._current_story_update)
            and cursor_id == self._current_cursor_id
            and step == self._current_step
        )

        page = self._current_metadata.get("ledger_id"), self._current_cursor_id, self._current_step
        self._current_metadata = payload.get("metadata", {})
        self._current_ux_events = ux_events
        self._current_cursor_id = cursor_id
        self._current_step = step
        ledger_id_value = self._current_metadata.get("ledger_id")
        if ledger_id_value is not None:
            self._cmd.set_ledger(UUID(str(ledger_id_value)))
        if not guidance_only:
            self._current_story_update = fragments
            drafts = {choice.edge_id: choice.changes for choice in self._current_choices}
            self._current_choices = self._load_choices_from_fragments()
            if page == (ledger_id_value, cursor_id, step):
                # The same page shown again. What the reader has set stays set.
                for choice in self._current_choices:
                    choice.changes.update(drafts.get(choice.edge_id, {}))

    @staticmethod
    def _choice_payload(
        choice: _CachedChoice,
        values: list[str],
        raw_payload: str | None,
    ) -> Any:
        """Build the submitted override; Frame merges authored activation fields.

        Positional text joins/trims tokens for convenience. JSON payload text
        preserves the exact supplied string, including empty or repeated spaces.
        """

        if raw_payload is not None:
            if values:
                raise ValueError("Use positional values or --payload, not both.")
            try:
                payload = json.loads(raw_payload)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON payload: {exc.msg}") from exc
            if not isinstance(payload, dict):
                raise ValueError("--payload must decode to a JSON object.")
            return payload

        accepts = choice.accepts
        kind = accepts.get("kind", "pick") if accepts is not None else "pick"
        if kind == "pick":
            if values:
                raise ValueError("This choice does not accept an input value.")
            # The offered activation payload is the choice's own answer, sent back
            # as offered, like the web and pygame clients do.
            return {} if choice.payload is None else choice.payload

        if kind == "settings":
            if values:
                raise ValueError("Change settings with `adjust` first, then choose this.")
            return {"settings": dict(choice.changes)}

        if kind == "text":
            text = " ".join(values).strip()
            required = bool(accepts.get("required", True))
            if required and not text:
                raise ValueError("This choice requires text input.")
            return {"text": text}

        if kind == "quantity":
            if len(values) != 1:
                raise ValueError("This choice requires one integer quantity.")
            try:
                quantity = int(values[0])
            except ValueError as exc:
                raise ValueError("Quantity must be an integer.") from exc

            minimum = accepts.get("min")
            maximum = accepts.get("max")
            step = accepts.get("step", 1)
            if isinstance(minimum, int) and quantity < minimum:
                raise ValueError(f"Quantity must be at least {minimum}.")
            if isinstance(maximum, int) and quantity > maximum:
                raise ValueError(f"Quantity must be at most {maximum}.")
            if isinstance(step, int) and step > 1:
                origin = minimum if isinstance(minimum, int) else 0
                if (quantity - origin) % step:
                    raise ValueError(f"Quantity must advance in steps of {step}.")
            return {"quantity": quantity}

        if kind == "pieces":
            minimum = accepts.get("min", 1)
            maximum = accepts.get("max", 1)
            if isinstance(minimum, int) and len(values) < minimum:
                raise ValueError(f"Select at least {minimum} piece(s).")
            if isinstance(maximum, int) and len(values) > maximum:
                raise ValueError(f"Select at most {maximum} piece(s).")
            return {"piece_ids": values}

        raise ValueError(
            f"{kind} input requires an explicit JSON object via --payload."
        )

    # ------------------------------------------------------------------
    # commands
    # ------------------------------------------------------------------
    create_story_parser = argparse.ArgumentParser()
    create_story_parser.add_argument("world_id", help="World to instantiate")
    create_story_parser.add_argument("--label", help="Story label", default=None)

    @with_argparser(create_story_parser)
    def do_create_story(self, args: argparse.Namespace) -> None:
        if self._cmd.user_id is None:
            self._cmd.poutput("No active user. Create a user first with 'create_user'.")
            return

        kwargs = {"world_id": args.world_id}
        if args.label:
            kwargs["story_label"] = args.label

        result = cast(RuntimeEnvelope, self._call_service("create_story", **kwargs))
        self._apply_runtime_envelope(result)

        title = args.world_id
        ledger_id = self._cmd.ledger_id

        self._cmd.emit_terminal(
            self._cmd.terminal_renderer.story_created(
                title=title,
                ledger_id=ledger_id,
                banner=self._world_banner(args.world_id),
                fragments=self._current_story_update,
                choices=self._current_choices,
                ux_events=self._current_ux_events,
                metadata=self._current_metadata,
            )
        )

    def do_story(self, _: str | None = None) -> None:  # noqa: ARG002 - cmd2 interface
        if not self._require_story_context():
            return

        result = cast(RuntimeEnvelope, self._call_service("get_story_update", limit=10))
        self._apply_runtime_envelope(result)
        self._render_current_story_update()

    choose_parser = argparse.ArgumentParser()
    choose_parser.add_argument("action", type=int, help="Choice number to execute")
    choose_parser.add_argument(
        "values",
        nargs="*",
        help="Text, quantity, or piece identifiers required by the choice; "
             "a text choice given none asks for its text",
    )
    choose_parser.add_argument(
        "--payload",
        help="Explicit JSON object; use for exact text whitespace or structured choices",
    )

    @staticmethod
    def _refusal(choice: _CachedChoice) -> str:
        """Return why a refused choice cannot be taken, in the world's words.

        Through the renderer's own helpers, so the sentence a reader is given
        for typing a refused number is the sentence already printed beside it
        rather than a second opinion assembled here.
        """

        replacement = _choice_refusal_text(choice)
        if replacement:
            return replacement
        messages = _choice_blocker_messages(choice)
        if messages:
            return "; ".join(messages)
        return choice.unavailable_reason or "no reason given"

    @with_argparser(choose_parser)
    def do_do(self, args: argparse.Namespace) -> None:
        if not self._require_story_context():
            return

        choices = list(self._current_choices)
        if not choices:
            self._cmd.poutput("No cached choices. Run `story` to refresh choices first.")
            return

        index = args.action
        if index < 1 or index > len(choices):
            self._cmd.poutput("Choice out of range.")
            return

        # Positional, matching what the renderer prints. Numbering only the
        # live rows meant this number named a different choice depending on
        # what happened to be available, and a reader typing the number beside
        # a refused row silently committed its neighbour.
        choice = choices[index - 1]
        if not choice.available:
            self._cmd.poutput(f"{index} is not available: {self._refusal(choice)}")
            return
        if (choice.accepts or {}).get("kind") == "text" and not args.values and args.payload is None:
            self._ask_for_text(choice)
            return
        try:
            result = self._resolve(choice, self._choice_payload(choice, args.values, args.payload))
        except ValueError as exc:
            self._cmd.poutput(str(exc))
            return

        self._apply_runtime_envelope(result)
        self._render_current_story_update()

    adjust_parser = argparse.ArgumentParser()
    adjust_parser.add_argument("knob", help="Letter printed beside the setting")
    adjust_parser.add_argument("level", nargs="+", help="The level to put it at")

    @with_argparser(adjust_parser)
    def do_adjust(self, args: argparse.Namespace) -> None:
        """Change a setting on the page. It is checked, and not made until its choice is."""
        lettered = {
            knob_letter(index): (choice, knob)
            for index, (choice, knob) in enumerate(
                (choice, knob) for choice in self._current_choices
                for knob in settings_knobs(choice))
        }
        if args.knob not in lettered:
            self._cmd.poutput(f"There is no setting {args.knob!r} here.")
            return
        choice, knob = lettered[args.knob]
        wanted = " ".join(args.level)
        levels = [level for level in knob.levels if wanted in (str(level.value), level.text)] or [
            level for level in knob.levels
            if wanted.casefold() in (str(level.value).casefold(), level.text.casefold())]
        if len(levels) != 1:
            named = ", ".join(level.text for level in levels or knob.levels)
            self._cmd.poutput(
                f"{wanted!r} could mean: {named}." if levels else f"{knob.text} can be: {named}.")
            return
        level = levels[0]
        if level.blocker is not None:
            self._cmd.poutput(level.blocker.message)
            return
        # Putting a setting back is not a change.
        choice.changes.pop(knob.key, None)
        if level.value != knob.value:
            choice.changes[knob.key] = level.value

        self._current_ux_events = []
        self._cmd.emit_terminal(self._cmd.terminal_renderer.choices(self._current_choices))
        try:
            check = self._resolve(choice, self._choice_payload(choice, [], None), commit=False)
        except ValueError as exc:
            self._cmd.poutput(f"Not yet: {exc}")
            return
        for event in check.ux_events:
            self._cmd.poutput(f"Not yet: {event.message}")

    def _resolve(
        self, choice: _CachedChoice, payload: Any, *, commit: bool = True,
    ) -> RuntimeEnvelope:
        return cast(RuntimeEnvelope, self._call_service(
            "resolve_choice",
            request=DirectEdgeRequest(edge_id=choice.edge_id, payload=payload,
                                      as_of=self._current_step, commit=commit),
        ))

    def _ask_for_text(self, choice: _CachedChoice) -> None:
        """Take a text choice's text the way a modal would.

        Enter submits the line exactly as typed. The end of input -- Ctrl-D, or
        a script run out -- or a blank line where text is required, cancels and
        leaves the choices as they were. A refusal -- the story validates the
        text (``TextAccepts``) -- says why and asks again.
        """

        accepts = cast(dict[str, Any], choice.accepts)
        required = bool(accepts.get("required", True))
        prompt = f"{accepts.get('placeholder') or choice.label}{' (blank cancels)' if required else ''}> "
        while True:
            stdin, self._cmd.stdin = self._cmd.stdin, _EndRaises(self._cmd.stdin)
            try:
                text = self._cmd.read_input(prompt)
            except EOFError:
                text = None
            finally:
                self._cmd.stdin = stdin
            if text is None or (required and not text.strip()):
                self._cmd.poutput("Cancelled.")
                return
            try:
                result = self._resolve(choice, {"text": text})
            except ValueError as exc:
                self._cmd.poutput(str(exc))
                continue
            self._apply_runtime_envelope(result)
            self._render_current_story_update()
            return

    command_parser = argparse.ArgumentParser()
    command_parser.add_argument("text", nargs="+", help="Natural-language story command")

    @with_argparser(command_parser)
    def do_command(self, args: argparse.Namespace) -> None:
        """Find and resolve a story action from command text."""
        if not self._require_story_context():
            return

        result = cast(
            RuntimeEnvelope,
            self._call_service(
                "resolve_choice",
                request=FindEdgeRequest(
                    find_edge=CommandEdgeQuery(command=" ".join(args.text)),
                ),
            ),
        )
        self._apply_runtime_envelope(result)
        self._render_current_story_update()

    drop_story_parser = argparse.ArgumentParser()
    drop_story_parser.add_argument(
        "--archive",
        action="store_true",
        help="Keep the dropped ledger in persistence for later inspection.",
    )

    @with_argparser(drop_story_parser)
    def do_drop_story(self, args: argparse.Namespace) -> None:
        if self._cmd.user_id is None:
            self._cmd.poutput("No active user. Create a user first with 'create_user'.")
            return

        try:
            result = self._call_service(
                "drop_story",
                archive=bool(args.archive),
            )
        except ValueError as exc:
            self._cmd.poutput(str(exc))
            return

        self._cmd.set_ledger(None)
        self._current_story_update.clear()
        self._current_choices.clear()
        self._current_ux_events.clear()
        self._current_metadata.clear()
        self._current_cursor_id = None
        self._current_step = None

        if getattr(result, "status", None) == "error":
            self._cmd.perror(result.message or "Failed to drop story")
            return

        if hasattr(result, "model_dump"):
            payload = result.model_dump()
        elif isinstance(result, dict):
            payload = dict(result)
        else:
            payload = {}

        details = payload.get("details") or {}
        status = payload.get("status") or getattr(result, "status", "dropped")
        dropped_ledger_id = (
            payload.get("dropped_ledger_id")
            or details.get("dropped_ledger_id")
            or details.get("ledger_id")
        )
        archived = bool(payload.get("archived", details.get("archived", False)))
        persistence_deleted = payload.get(
            "persistence_deleted", details.get("persistence_deleted")
        )

        self._cmd.poutput(f"Story {status}.")
        if dropped_ledger_id:
            self._cmd.poutput(f"Dropped ledger: {dropped_ledger_id}")
        self._cmd.poutput(f"Archived: {archived}")
        if persistence_deleted is not None:
            self._cmd.poutput(f"Persistence deleted: {bool(persistence_deleted)}")

    def do_status(self, arg: str | None = None) -> None:
        if not self._require_story_context():
            return

        catalog = cast(ProjectedState, self._call_service("get_story_info"))
        requested = (arg or "").strip() or "ui-sidebar"
        affordance = next(
            (
                channel
                for channel in catalog.channels
                if requested == channel.channel_id or requested in channel.shortcuts
            ),
            None,
        )
        if affordance is None:
            self._cmd.poutput(f"Unknown info channel(s): {requested}")
            return
        info = cast(
            ProjectedState,
            self._call_service("get_story_info", channels=[affordance.channel_id]),
        )
        self._cmd.emit_terminal(self._cmd.terminal_renderer.projected_state(info.to_dto()))
