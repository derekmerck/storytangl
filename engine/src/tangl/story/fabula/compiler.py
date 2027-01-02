from __future__ import annotations

import ast
import difflib
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from importlib import import_module
from pathlib import Path
from typing import Any
from uuid import UUID

from tangl.core import Entity, EntityTemplate, GraphItem, Selector, TemplateRegistry
from tangl.core.template import TemplateGroup
from tangl.ir.story_ir import StoryScript
from tangl.ir.story_ir.scene_script_models import (
    DEFAULT_ACTIVATION_BY_FIELD,
    with_default_activation,
)
from tangl.prose.dialog import DialogHandler
from tangl.vm import Requirement, ResolutionPhase, TraversableNode
from tangl.vm.traversable import TraversableEffect

from ..concepts import Actor, Location
from ..episode import Action, Block, MenuBlock, Scene
from .block_template import BlockTemplate
from .types import AuthoredRef, CompileIssue, CompileSeverity, JsonValue


logger = logging.getLogger(__name__)


ISSUE_DUPLICATE_LABEL = "compile:duplicate_label"
ISSUE_DANGLING_SUCCESSOR_REF = "compile:dangling_successor_ref"
ISSUE_DANGLING_ACTOR_REF = "compile:dangling_actor_ref"
ISSUE_DANGLING_LOCATION_REF = "compile:dangling_location_ref"
ISSUE_EMPTY_ENTRY_RESOLUTION = "compile:empty_entry_resolution"
ISSUE_PAYLOAD_CONSTRUCTION_FAILED = "compile:payload_construction_failed"
ISSUE_UNKNOWN_AUTHORED_KEY = "compile:unknown_authored_key"
ISSUE_UNRESOLVED_KIND = "compile:unresolved_kind"
ISSUE_INVALID_DIALOG_CALLOUT = "compile:invalid_dialog_callout"
ISSUE_SHADOWED_SYMBOL = "compile:shadowed_symbol"

# The cardinal story vocabulary. Authored ``kind`` names resolve here first,
# so a world bundle cannot redefine a name the core already owns.
_CARDINAL_KINDS: dict[str, type[Entity]] = {
    "Actor": Actor,
    "Location": Location,
    "Role": Actor,
    "Setting": Location,
    "Scene": Scene,
    "Block": Block,
    "MenuBlock": MenuBlock,
    "Action": Action,
    "Node": TraversableNode,
    "TraversableNode": TraversableNode,
}


# Allowed ``details`` keys per issue code. Keep this close to the compiler
# helpers so the JSON-like payload shape stays explicit and testable.
_COMPILE_ISSUE_DETAIL_KEYS: dict[str, tuple[str, ...]] = {
    ISSUE_DUPLICATE_LABEL: ("normalized_label", "occurrences"),
    ISSUE_DANGLING_SUCCESSOR_REF: ("field", "authored_ref", "canonical_ref"),
    ISSUE_DANGLING_ACTOR_REF: ("reference_key", "missing_ref"),
    ISSUE_DANGLING_LOCATION_REF: ("reference_key", "missing_ref"),
    ISSUE_EMPTY_ENTRY_RESOLUTION: ("requested_entry_ids", "resolution_strategy"),
    ISSUE_PAYLOAD_CONSTRUCTION_FAILED: ("kind", "fallback_kind", "error", "hint"),
    ISSUE_UNKNOWN_AUTHORED_KEY: ("key", "kind", "hint"),
    ISSUE_UNRESOLVED_KIND: ("kind", "fallback_kind", "known_kinds", "error"),
    ISSUE_INVALID_DIALOG_CALLOUT: ("header",),
    ISSUE_SHADOWED_SYMBOL: ("name", "field"),
}


@dataclass(slots=True)
class _DeclaredTemplate:
    template_label: str
    payload_label: str | None
    payload_kind: type[Entity]
    source_ref: AuthoredRef | None


@dataclass(slots=True)
class _PendingDiagnostic:
    code: str
    subject_label: str | None
    source_ref: AuthoredRef | None
    related_identifiers: list[str] = field(default_factory=list)
    details: dict[str, JsonValue] = field(default_factory=dict)


@dataclass(slots=True)
class _CompileCollector:
    """Compiler-internal declaration and reference tracker.

    This collector is intentionally ephemeral. It exists only during
    compilation so validation can reason about normalized labels before lookup
    behavior hides collisions. Only ``CompileIssue`` records persist on the
    returned bundle.
    """

    default_source_path: str | None = None
    default_story_key: str | None = None
    declarations: list[_DeclaredTemplate] = field(default_factory=list)
    declarations_by_template_label: dict[str, list[_DeclaredTemplate]] = field(default_factory=dict)
    pending: list[_PendingDiagnostic] = field(default_factory=list)
    settled: list[CompileIssue] = field(default_factory=list)
    # Entity classes contributed by the world's domain module. Authored
    # ``kind`` names resolve through this after the cardinal vocabulary.
    class_registry: dict[str, type] = field(default_factory=dict)

    @classmethod
    def from_source_map(
        cls,
        source_map: dict[str, Any] | None,
        *,
        class_registry: dict[str, type] | None = None,
    ) -> "_CompileCollector":
        registry = dict(class_registry or {})
        if not isinstance(source_map, dict):
            return cls(class_registry=registry)
        refs = source_map.get("__source_files__")
        if isinstance(refs, list):
            if len(refs) != 1:
                return cls(class_registry=registry)
            first = refs[0]
        elif refs is not None:
            first = refs
        else:
            return cls(class_registry=registry)
        if isinstance(first, dict):
            return cls(
                default_source_path=_coerce_text(first.get("path")),
                default_story_key=_coerce_text(first.get("story_key")),
                class_registry=registry,
            )
        return cls(
            default_source_path=_coerce_text(getattr(first, "path", None)),
            default_story_key=_coerce_text(getattr(first, "story_key", None)),
            class_registry=registry,
        )

    def build_source_ref(
        self,
        *,
        authored_path: str | None,
        label: str | None,
        note: str | None = None,
    ) -> AuthoredRef | None:
        source_ref = AuthoredRef(
            path=self.default_source_path,
            story_key=self.default_story_key,
            authored_path=authored_path,
            label=label,
            note=note,
        )
        if any(
            (
                source_ref.path,
                source_ref.story_key,
                source_ref.authored_path,
                source_ref.label,
                source_ref.note,
            )
        ):
            return source_ref
        return None

    def add_declaration(
        self,
        *,
        template_label: str,
        payload: Entity,
        authored_path: str,
    ) -> None:
        declared = _DeclaredTemplate(
            template_label=template_label,
            payload_label=_coerce_text(payload.get_label() if hasattr(payload, "get_label") else None),
            payload_kind=payload.__class__,
            source_ref=self.build_source_ref(
                authored_path=authored_path,
                label=template_label,
            ),
        )
        self.declarations.append(declared)
        self.declarations_by_template_label.setdefault(template_label, []).append(declared)

    def add_pending(
        self,
        *,
        code: str,
        subject_label: str | None,
        authored_path: str,
        related_identifiers: list[str] | None = None,
        details: dict[str, JsonValue] | None = None,
    ) -> None:
        self.pending.append(
            _PendingDiagnostic(
                code=code,
                subject_label=subject_label,
                source_ref=self.build_source_ref(
                    authored_path=authored_path,
                    label=subject_label,
                ),
                related_identifiers=list(related_identifiers or []),
                details=_sanitize_issue_details(code, details or {}),
            )
        )

    def add_settled(
        self,
        *,
        code: str,
        severity: CompileSeverity,
        message: str,
        subject_label: str | None,
        authored_path: str,
        details: dict[str, JsonValue] | None = None,
    ) -> None:
        """Record a diagnostic that is already final at the point it is found.

        Unlike :meth:`add_pending`, these issues describe the authored payload
        itself rather than a reference, so nothing declared later can resolve
        them away.
        """
        self.settled.append(
            CompileIssue(
                code=code,
                severity=severity,
                message=message,
                subject_label=subject_label,
                source_ref=self.build_source_ref(
                    authored_path=authored_path,
                    label=subject_label,
                ),
                details=_sanitize_issue_details(code, details or {}),
            )
        )

    def has_candidate(self, identifier: str, *, kind: type[Entity]) -> bool:
        for declaration in self.declarations:
            if not issubclass(declaration.payload_kind, kind):
                continue
            if identifier == declaration.template_label:
                return True
            if declaration.payload_label and identifier == declaration.payload_label:
                return True
        return False

    def build_issues(
        self,
        *,
        story_label: str,
        entry_template_ids: list[str],
        resolution_strategy: str,
    ) -> list[CompileIssue]:
        issues: list[CompileIssue] = []
        issues.extend(self._build_duplicate_issues())
        issues.extend(self.settled)
        issues.extend(self._build_pending_issues())
        entry_issue = self._build_entry_issue(
            story_label=story_label,
            entry_template_ids=entry_template_ids,
            resolution_strategy=resolution_strategy,
        )
        if entry_issue is not None:
            issues.append(entry_issue)
        return sorted(issues, key=_compile_issue_sort_key)

    def _build_duplicate_issues(self) -> list[CompileIssue]:
        issues: list[CompileIssue] = []
        for template_label, declarations in self.declarations_by_template_label.items():
            if len(declarations) < 2:
                continue
            occurrences = [
                source_ref.authored_path
                for declaration in declarations
                if (source_ref := declaration.source_ref) is not None and source_ref.authored_path
            ]
            issue = CompileIssue(
                code=ISSUE_DUPLICATE_LABEL,
                severity=CompileSeverity.ERROR,
                message=(
                    f"Compile label {template_label!r} was declared more than once "
                    "in the compiled bundle namespace."
                ),
                subject_label=template_label,
                source_ref=declarations[0].source_ref,
                details=_sanitize_issue_details(
                    ISSUE_DUPLICATE_LABEL,
                    {
                    "normalized_label": template_label,
                    "occurrences": occurrences,
                    },
                ),
            )
            issues.append(issue)
        return issues

    def _build_pending_issues(self) -> list[CompileIssue]:
        issues: list[CompileIssue] = []
        for pending in self.pending:
            missing_identifier = next(iter(pending.related_identifiers), None)
            if missing_identifier is None:
                continue
            required_kind = _required_kind_for_issue_code(pending.code)
            if self.has_candidate(missing_identifier, kind=required_kind):
                continue
            issues.append(
                CompileIssue(
                    code=pending.code,
                    severity=CompileSeverity.ERROR,
                    message=_message_for_pending_issue(
                        code=pending.code,
                        subject_label=pending.subject_label,
                        identifier=missing_identifier,
                    ),
                    subject_label=pending.subject_label,
                    source_ref=pending.source_ref,
                    related_identifiers=list(pending.related_identifiers),
                    details=dict(pending.details),
                )
            )
        return issues

    def _build_entry_issue(
        self,
        *,
        story_label: str,
        entry_template_ids: list[str],
        resolution_strategy: str,
    ) -> CompileIssue | None:
        if entry_template_ids and any(
            self.has_candidate(identifier, kind=TraversableNode)
            for identifier in entry_template_ids
        ):
            return None

        authored_path = "metadata.start_at" if resolution_strategy == "metadata.start_at" else "metadata"
        return CompileIssue(
            code=ISSUE_EMPTY_ENTRY_RESOLUTION,
            severity=CompileSeverity.ERROR,
            message=(
                f"Story {story_label!r} resolved no usable entry templates during compile "
                "normalization."
            ),
            subject_label=story_label,
            source_ref=self.build_source_ref(
                authored_path=authored_path,
                label=story_label,
            ),
            details=_sanitize_issue_details(
                ISSUE_EMPTY_ENTRY_RESOLUTION,
                {
                    "requested_entry_ids": list(entry_template_ids),
                    "resolution_strategy": resolution_strategy,
                },
            ),
        )


def _compile_issue_sort_key(issue: CompileIssue) -> tuple[str, str, str, str, str]:
    source_ref = issue.source_ref
    return (
        _coerce_text(source_ref.path if source_ref is not None else None) or "",
        _coerce_text(source_ref.authored_path if source_ref is not None else None) or "",
        issue.subject_label or "",
        issue.code,
        issue.message,
    )


def _message_for_pending_issue(*, code: str, subject_label: str | None, identifier: str) -> str:
    subject = subject_label or "unknown"
    if code == ISSUE_DANGLING_SUCCESSOR_REF:
        return f"Successor reference {identifier!r} from {subject!r} does not resolve in this bundle."
    if code == ISSUE_DANGLING_ACTOR_REF:
        return f"Actor reference {identifier!r} from {subject!r} does not resolve in this bundle."
    if code == ISSUE_DANGLING_LOCATION_REF:
        return f"Location reference {identifier!r} from {subject!r} does not resolve in this bundle."
    return f"Compile diagnostic {code!r} for {subject!r} references {identifier!r}."


def _required_kind_for_issue_code(code: str) -> type[Entity]:
    if code == ISSUE_DANGLING_SUCCESSOR_REF:
        return TraversableNode
    if code == ISSUE_DANGLING_ACTOR_REF:
        return Actor
    if code == ISSUE_DANGLING_LOCATION_REF:
        return Location
    return Entity


# Authored gating is spelled ``conditions:`` (see ``BaseScriptItem`` in the IR
# schema and the near-native authoring docs). ``availability`` is the runtime
# field name and takes ``Predicate`` mappings, so a bare list of expression
# strings authored there fails validation instead of gating anything.
_CONDITIONS_AUTHORING_HINT = (
    "Author gating as 'conditions:' (a list of expression strings); "
    "'availability:' is the runtime field and takes Predicate mappings."
)


def _summarize_construction_error(error: Exception) -> str:
    """Flatten a payload construction error into one diagnostic line."""

    lines = [
        stripped
        for line in str(error).splitlines()
        if (stripped := line.strip())
        and not stripped.startswith("For further information visit")
    ]
    return " ".join(lines) or error.__class__.__name__


def _authoring_hint_for_payload(payload: dict[str, Any]) -> str | None:
    """Return an authoring hint for construction failures we recognize."""

    availability = payload.get("availability")
    if isinstance(availability, list) and any(
        isinstance(item, str) for item in availability
    ):
        return _CONDITIONS_AUTHORING_HINT
    return None


def _report_payload_construction_failure(
    *,
    collector: _CompileCollector,
    authored_path: str,
    label: str,
    kind: type[Entity],
    payload: dict[str, Any],
    error: Exception,
) -> None:
    """Record the structural downgrade applied when a payload will not build.

    The compiler still falls back to a bare :class:`TraversableNode` so one bad
    block does not abort the whole compile, but the downgrade is lossy: the
    authored kind, its gating, and its role/setting scopes are all dropped. That
    must never be silent, so it is logged for the authoring loop and collected
    as an error for bundle preflight.
    """

    summary = _summarize_construction_error(error)
    hint = _authoring_hint_for_payload(payload)
    message = (
        f"Authored payload {label!r} could not be constructed as "
        f"{kind.__name__} and was compiled as a degraded "
        f"{TraversableNode.__name__}: {summary}"
    )
    if hint:
        message = f"{message} {hint}"
    logger.warning("%s (authored at %s)", message, authored_path)
    details: dict[str, JsonValue] = {
        "kind": kind.__name__,
        "fallback_kind": TraversableNode.__name__,
        "error": summary,
    }
    if hint:
        details["hint"] = hint
    collector.add_settled(
        code=ISSUE_PAYLOAD_CONSTRUCTION_FAILED,
        severity=CompileSeverity.ERROR,
        message=message,
        subject_label=label,
        authored_path=authored_path,
        details=details,
    )


def _report_invalid_dialog_callout(
    *,
    collector: _CompileCollector,
    authored_path: str,
    label: str,
    content: str,
) -> None:
    """Report malformed prose that explicitly claims dialog callout syntax."""

    header = DialogHandler.find_malformed_header(content)
    if header is None:
        return
    message = f"Block {label!r} contains malformed Obsidian callout markup: {header!r}."
    logger.warning("%s (authored at %s.content)", message, authored_path)
    collector.add_settled(
        code=ISSUE_INVALID_DIALOG_CALLOUT,
        severity=CompileSeverity.ERROR,
        message=message,
        subject_label=label,
        authored_path=f"{authored_path}.content",
        details={"header": header},
    )


# Authored keys the compiler consumes outside the payload model. Anything else
# that survives normalization is authored data with no home on the payload kind,
# so it is reported rather than dropped in silence.
_COMPILER_HANDLED_KEYS = frozenset(
    {
        # Resolved into the payload class itself by ``_resolve_kind``.
        "kind",
        "block_cls",
        # Structural children compiled into their own templates.
        "blocks",
        "templates",
        # IR record bookkeeping emitted by ``StoryScript.model_dump`` on the
        # ``validate_ir`` path. No runtime payload carries these.
        "ancestor_tags",
        "forbid_ancestor_tags",
        "path_pattern",
        "template_names",
        "locked",
        "seq",
        "origin_id",
        "parent",
    }
)


# The vocabulary of a role or setting spec, by the scene/block field that
# holds it: reference keys, the criteria key, and any keys only that dependency
# kind carries. The materializer lowers each spec to one Requirement, so a key
# outside this vocabulary is authored intent nothing honours.
_DEPENDENCY_SPEC_KEYS = frozenset({"label", "policy", "requirement_policy", "hard"})
_PROVIDER_SPECS: dict[str, tuple[tuple[str, str], str, frozenset[str]]] = {
    "roles": (("actor_ref", "actor_template_ref"), "actor_criteria", frozenset({"grants"})),
    "settings": (("location_ref", "location_template_ref"), "location_criteria", frozenset()),
}
# Criteria narrow a provider. They may not restate what the dependency kind and
# the reference keys own, and may not name a Requirement field: those are
# bookkeeping (``provider_id``, ``resolution_reason``...), so the Requirement
# would take the value as its own state rather than as a provider criterion,
# and neither may a key the matcher skips (``Requirement.NON_CRITERIA_KEYS``).
_RESERVED_CRITERIA = frozenset(
    {"has_kind", "is_instance", "identifier", "alias",
     *Requirement.NON_CRITERIA_KEYS, *Requirement.model_fields}
)


def _is_empty_authored_value(value: Any) -> bool:
    """Return ``True`` for authored values that carry nothing to lose.

    Call sites hand ``_build_payload`` normalized containers whether or not the
    author wrote them, so an empty one says nothing about authoring intent.
    ``False`` and ``0`` are authored content and are deliberately not empty.
    """

    if value is None:
        return True
    if isinstance(value, (str, list, tuple, set, dict)):
        return len(value) == 0
    return False


def _dropped_key_hint(*, key: str, kind: type[Entity], allowed: set[str]) -> str | None:
    """Return an authoring hint for a dropped key we recognize."""

    if key in ("conditions", "availability") and "availability" not in allowed:
        return (
            f"{kind.__name__} is not a traversable node and carries no "
            "availability gate; author gating on the block, scene, or action "
            "that uses it."
        )
    near = difflib.get_close_matches(key, sorted(allowed), n=1, cutoff=0.8)
    if near:
        return f"Did you mean {near[0]!r}?"
    return None


def _report_dropped_authored_keys(
    *,
    collector: _CompileCollector,
    authored_path: str,
    label: str,
    kind: type[Entity],
    payload: dict[str, Any],
    allowed: set[str],
) -> None:
    """Report authored keys this payload kind cannot carry.

    ``_build_payload`` filters the authored mapping down to the payload kind's
    own fields. Keys the compiler folded elsewhere have been popped by the time
    this runs, so whatever is left is authored data that has no home on ``kind``
    and is about to be discarded. That stays a warning rather than an error: the
    bundle still compiles and the rest of the payload is unaffected, but the
    author asked for something they are not getting.
    """

    for key in sorted(payload):
        if (
            key in allowed
            or key in _COMPILER_HANDLED_KEYS
            or key.startswith("_")
            or _is_empty_authored_value(payload[key])
        ):
            continue
        hint = _dropped_key_hint(key=key, kind=kind, allowed=allowed)
        message = (
            f"Authored key {key!r} on {label!r} is not a field of "
            f"{kind.__name__} and was discarded."
        )
        if hint:
            message = f"{message} {hint}"
        key_path = f"{authored_path}.{key}"
        logger.warning("%s (authored at %s)", message, key_path)
        details: dict[str, JsonValue] = {"key": key, "kind": kind.__name__}
        if hint:
            details["hint"] = hint
        collector.add_settled(
            code=ISSUE_UNKNOWN_AUTHORED_KEY,
            severity=CompileSeverity.WARNING,
            message=message,
            subject_label=label,
            authored_path=key_path,
            details=details,
        )


def _assigned_names(expr: str) -> set[str]:
    """Bare names an effect expression assigns; ``a.b = ...`` and ``a[k] = ...`` assign none."""
    try:
        tree = ast.parse(expr)
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            targets = [node.target]
        else:
            continue
        for target in targets:
            names.update(
                n.id for n in ast.walk(target)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
            )
    return names


def _report_shadowed_symbols(
    collector: _CompileCollector,
    *,
    data: Mapping[str, Any],
    outer: set[str],
    subject_label: str,
    authored_path: str,
) -> None:
    """Report names in *data* that reuse a symbol an enclosing scope declares.

    A node's namespace writes land in its own layer, so redeclaring or bare
    assigning an outer name makes a silent node-local shadow (#512). Write
    outer state through its owner instead, e.g. ``graph.locals['x'] = ...``.

    Only the node's own effects are checked. Edge effects run on the arrival
    node, whose scope is not known here, so they are a usage rule, not checked.
    """
    own = set(data.get("locals") or {})
    found = [(name, "locals") for name in sorted(own & outer)]
    for field_name in ("pre_effects", "effects", "post_effects"):
        for index, effect in enumerate(data.get(field_name) or ()):
            expr = effect.get("expr") if isinstance(effect, Mapping) else effect
            if isinstance(expr, str):
                found.extend(
                    (name, f"{field_name}[{index}]")
                    for name in sorted(_assigned_names(expr) & (outer - own))
                )
    for name, field_name in found:
        collector.add_settled(
            code=ISSUE_SHADOWED_SYMBOL,
            severity=CompileSeverity.ERROR,
            message=(
                f"{name!r} is declared in an enclosing scope; this {field_name} entry "
                f"would shadow it on {subject_label!r}."
            ),
            subject_label=subject_label,
            authored_path=f"{authored_path}.{field_name}",
            details={"name": name, "field": field_name},
        )


def _sanitize_issue_details(code: str, details: dict[str, JsonValue]) -> dict[str, JsonValue]:
    allowed_keys = _COMPILE_ISSUE_DETAIL_KEYS.get(code)
    if not allowed_keys:
        return dict(details)
    return {key: details[key] for key in allowed_keys if key in details}


def _authored_item_path(prefix: str, index: int, label: str | None) -> str:
    if label:
        return f"{prefix}[{index}].{label}"
    return f"{prefix}[{index}]"


def _coerce_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text or None


def _template_mapping_key(
    template: EntityTemplate,
    *,
    parent: TemplateGroup | None = None,
) -> str:
    """Return the authored mapping key represented by one template label."""

    label = template.get_label()
    if parent is None:
        return label
    prefix = f"{parent.get_label()}."
    if not label.startswith(prefix):
        raise ValueError(f"Template {label!r} is not scoped beneath {parent.get_label()!r}")
    return label.removeprefix(prefix)


def _insert_decompiled_template(
    templates: dict[str, dict[str, Any]],
    *,
    key: str,
    data: dict[str, Any],
) -> None:
    """Insert one emitted template while preserving distinct compiled identities."""

    if key in templates:
        raise ValueError(f"Cannot decompile templates with duplicate key {key!r}")
    templates[key] = data


def _decompile_source_value(value: Any) -> Any:
    """Convert decompiled constructor-form values into portable source values."""

    if isinstance(value, type):
        return f"{value.__module__}.{value.__qualname__}"
    if isinstance(value, Enum):
        return _decompile_source_value(value.value)
    if isinstance(value, UUID | Path):
        return str(value)
    if isinstance(value, Mapping):
        normalized: dict[str, Any] = {}
        for key, item in value.items():
            normalized_key = str(key)
            if normalized_key in normalized:
                raise ValueError(
                    f"Cannot decompile mapping with colliding key {normalized_key!r}",
                )
            normalized[normalized_key] = _decompile_source_value(item)
        return dict(sorted(normalized.items()))
    if isinstance(value, list | tuple):
        return [_decompile_source_value(item) for item in value]
    if isinstance(value, set | frozenset):
        items = [_decompile_source_value(item) for item in value]
        return sorted(items, key=repr)
    return value


@dataclass(slots=True)
class StoryTemplateBundle:
    """StoryTemplateBundle()

    Canonical output of :class:`StoryCompiler`.

    Why
    ----
    Separating compilation from materialization lets one validated script bundle
    produce many independent story graphs without reparsing authored input.

    Key Features
    ------------
    * Carries the validated :class:`~tangl.core.TemplateRegistry` tree used by
      the materializer.
    * Preserves ``metadata``, story ``locals``, source mapping, and codec state
      alongside the template hierarchy.
    * Records ``entry_template_ids`` so materialization can resolve the graph's
      initial cursor positions deterministically.
    * Stores structured compiler diagnostics for cheap bundle-local integrity
      problems without forcing materialization first.

    API
    ---
    - :attr:`metadata` stores story-level metadata used by runtime setup.
    - :attr:`locals` stores authored top-level namespace values.
    - :attr:`template_registry` contains the validated template hierarchy.
    - :attr:`entry_template_ids` lists the template ids used for initial cursor
      resolution.
    - :attr:`root_scene_labels` names the root scenes (``scenes`` entries and actor
      episodes) a bare successor name resolves to absolutely, at compile and at wiring.
    - :attr:`issues` stores structured compile diagnostics for later inspection.
    - :attr:`source_map`, :attr:`codec_state`, and :attr:`codec_id` preserve
      compile-time provenance and codec context.
    """

    metadata: dict[str, Any]
    locals: dict[str, Any]
    template_registry: TemplateRegistry
    entry_template_ids: list[str]
    source_map: dict[str, Any]
    codec_state: dict[str, Any]
    codec_id: str | None
    issues: list[CompileIssue] = field(default_factory=list)
    root_scene_labels: list[str] = field(default_factory=list)


class StoryCompiler:
    """StoryCompiler()

    Validate and normalize authored story script data into a
    :class:`StoryTemplateBundle`.

    Why
    ----
    Authored story scripts are intentionally lightweight. The compiler turns
    that loose authoring shape into a typed, scoped template tree that runtime
    materialization and provisioning can trust.

    Key Features
    ------------
    * Accepts raw dicts or validated :class:`~tangl.ir.story_ir.StoryScript`
      instances.
    * Builds scene and block template hierarchy used by runtime scope matching.
    * Canonicalizes action references so authored shorthand and qualified
      references resolve into a stable form.
    * Attempts to resolve authored ``kind`` references during compilation when
      an override cannot be imported.

    API
    ---
    - :meth:`compile` is the supported public entry point.
    - :meth:`decompile` projects a compiled bundle into cardinal story data.
    """

    @staticmethod
    def validate_ir(script_data: dict[str, Any]) -> StoryScript:
        """Validate raw script data against the near-native IR schema.

        Use this when authored near-native YAML should be linted explicitly.
        Compilation itself accepts runtime-ready dicts directly so codecs are
        not forced through the at-rest IR model.
        """
        return StoryScript.model_validate(script_data)

    def compile(
        self,
        script_data: dict[str, Any] | StoryScript,
        *,
        source_map: dict[str, Any] | None = None,
        codec_state: dict[str, Any] | None = None,
        codec_id: str | None = None,
        class_registry: dict[str, type] | None = None,
    ) -> StoryTemplateBundle:
        """Compile authored story data into a reusable template bundle.

        Accepts raw script dictionaries or validated
        :class:`~tangl.ir.story_ir.StoryScript` objects.

        Raw dicts are compiled directly. Use :meth:`validate_ir` separately
        when authored near-native data should be linted against the IR schema.

        ``class_registry`` carries the Entity classes contributed by the
        world's domain module. Authored ``kind`` names resolve against it after
        the cardinal vocabulary, which is how a bundle contributes its own
        block kinds without subclassing this compiler.
        """
        if isinstance(script_data, StoryScript):
            data = script_data.model_dump(by_alias=True, exclude_none=True)
            label = script_data.label
        else:
            data = dict(script_data)
            label = str(data.get("label") or "story")

        metadata = dict(data.get("metadata") or {})
        locals_ns = dict(data.get("globals") or data.get("locals") or {})
        collector = _CompileCollector.from_source_map(
            source_map,
            class_registry=class_registry,
        )

        registry = TemplateRegistry(label=f"{label}_templates")
        root = TemplateGroup(
            label=label,
            payload=Entity(label=label),
            registry=registry,
        )

        self._compile_section(
            parent=root,
            items=data.get("templates"),
            fallback_kind=TraversableNode,
            collector=collector,
            authored_path_prefix="templates",
        )
        actor_items = self._normalize_mapping(data.get("actors"))
        actor_payloads = [
            {key: value for key, value in actor.items() if key != "episodes"}
            for _, _, actor in actor_items
        ]
        actor_section = (
            {label: payload for (_, label, _), payload in zip(actor_items, actor_payloads)}
            if isinstance(data.get("actors"), dict)
            else actor_payloads
        )
        self._compile_section(
            parent=root,
            items=actor_section,
            fallback_kind=Actor,
            collector=collector,
            authored_path_prefix="actors",
        )
        self._compile_section(
            parent=root,
            items=data.get("locations"),
            fallback_kind=Location,
            collector=collector,
            authored_path_prefix="locations",
        )

        scenes = [
            (scene_label, scene_data, _authored_item_path("scenes", scene_index, scene_label))
            for scene_index, scene_label, scene_data in self._normalize_mapping(data.get("scenes"))
        ]
        for actor_index, actor_label, actor_data in actor_items:
            prefix = f"{_authored_item_path('actors', actor_index, actor_label)}.episodes"
            episodes = actor_data.get("episodes")
            if episodes is not None and not isinstance(episodes, (dict, list)):
                raise ValueError(f"{prefix} must be a mapping or list of scenes")
            for index, episode_label, episode_data in self._normalize_mapping(episodes):
                qualified = f"{actor_label}.{episode_label}"
                if episode_data.get("owner_ref") not in (None, actor_label):
                    path = _authored_item_path(prefix, index, episode_label)
                    raise ValueError(f"{path} has conflicting owner_ref")
                scenes.append((
                    qualified,
                    {**episode_data, "label": qualified, "owner_ref": actor_label},
                    _authored_item_path(prefix, index, episode_label),
                ))
        root_scene_labels = {scene_label for scene_label, _, _ in scenes}
        for scene_label, scene_data, scene_authored_path in scenes:
            owner_ref = scene_data.get("owner_ref")
            if owner_ref is not None and (not isinstance(owner_ref, str) or not owner_ref):
                raise ValueError(f"{scene_authored_path}.owner_ref must be a nonempty string")
            scene_kind = self._resolve_kind(
                scene_data.get("kind"),
                fallback=Scene,
                collector=collector,
                authored_path=scene_authored_path,
            )
            scene_kind_fields = getattr(scene_kind, "model_fields", {})
            scene_roles = self._dependency_specs(
                scene_data.get("roles"), field_name="roles",
                authored_path=f"{scene_authored_path}.roles",
            )
            scene_settings = self._dependency_specs(
                scene_data.get("settings"), field_name="settings",
                authored_path=f"{scene_authored_path}.settings",
            )
            receiver = self._receiver_criteria(
                scene_data.get("receiver"), authored_path=f"{scene_authored_path}.receiver",
            )
            scene_payload_data: dict[str, Any] = {
                **{key: value for key, value in scene_data.items() if key != "receiver"},
                "label": scene_data.get("label") or scene_label,
                "roles": scene_roles,
                "settings": scene_settings,
            }
            if "title" in scene_kind_fields:
                # ``text`` is an accepted authored spelling of a scene
                # ``title``. Fold it in, then drop it so it is not reported as
                # an ignored key -- unless the resolved kind declares its own
                # ``text`` field, which keeps the authored value.
                scene_payload_data["title"] = (
                    scene_data.get("title") or scene_data.get("text") or ""
                )
                if "text" not in scene_kind_fields:
                    scene_payload_data.pop("text", None)
            scene_payload = self._build_payload(
                kind=scene_kind,
                payload=scene_payload_data,
                default_label=scene_label,
                collector=collector,
                authored_path=scene_authored_path,
            )
            collector.add_declaration(
                template_label=scene_label,
                payload=scene_payload,
                authored_path=scene_authored_path,
            )
            scene_templ = root.declare(
                TemplateGroup, label=scene_label, payload=scene_payload,
                receiver=receiver,
            )
            self._collect_provider_ref_issues(
                collector=collector,
                specs=scene_roles,
                source_label=scene_label,
                authored_path_prefix=f"{scene_authored_path}.roles",
                field_name="roles",
                issue_code=ISSUE_DANGLING_ACTOR_REF,
                reference_keys=("actor_ref", "actor_template_ref"),
            )
            self._collect_provider_ref_issues(
                collector=collector,
                specs=scene_settings,
                source_label=scene_label,
                authored_path_prefix=f"{scene_authored_path}.settings",
                field_name="settings",
                issue_code=ISSUE_DANGLING_LOCATION_REF,
                reference_keys=("location_ref", "location_template_ref"),
            )

            self._compile_section(
                parent=scene_templ,
                items=scene_data.get("templates"),
                fallback_kind=TraversableNode,
                collector=collector,
                authored_path_prefix=f"{scene_authored_path}.templates",
            )

            _report_shadowed_symbols(
                collector,
                data=scene_data,
                outer=set(locals_ns),
                subject_label=scene_label,
                authored_path=scene_authored_path,
            )
            blocks = self._normalize_mapping(scene_data.get("blocks"))
            for block_index, block_label, block_data in blocks:
                block_authored_path = _authored_item_path(
                    f"{scene_authored_path}.blocks",
                    block_index,
                    block_label,
                )
                qualified_label = f"{scene_label}.{block_label}"
                _report_shadowed_symbols(
                    collector,
                    data=block_data,
                    outer=set(locals_ns) | set(scene_data.get("locals") or {}),
                    subject_label=qualified_label,
                    authored_path=block_authored_path,
                )
                actions = self._canonicalize_action_specs(
                    self._normalize_list(block_data.get("actions")),
                    default_activation=DEFAULT_ACTIVATION_BY_FIELD["actions"],
                )
                continues = self._canonicalize_action_specs(
                    self._normalize_list(block_data.get("continues")),
                    default_activation=DEFAULT_ACTIVATION_BY_FIELD["continues"],
                )
                redirects = self._canonicalize_action_specs(
                    self._normalize_list(block_data.get("redirects")),
                    default_activation=DEFAULT_ACTIVATION_BY_FIELD["redirects"],
                )
                offered_actions = self._canonicalize_action_specs(
                    self._normalize_list(block_data.get("offered_actions")),
                )
                next_qualified = self._next_block_label(blocks, block_index, scene_label)
                for spec_list in (actions, continues, redirects):
                    for spec in spec_list:
                        if not spec.get("successor_ref") and next_qualified is not None:
                            spec["successor_ref"] = next_qualified
                            spec["successor_is_absolute"] = False
                            spec["successor_is_inferred"] = True
                self._collect_successor_issues(
                    scene_label=scene_label,
                    root_scene_labels=root_scene_labels,
                    collector=collector,
                    specs=actions,
                    source_label=qualified_label,
                    authored_path_prefix=f"{block_authored_path}.actions",
                    field_name="actions",
                )
                self._collect_successor_issues(
                    scene_label=scene_label,
                    root_scene_labels=root_scene_labels,
                    collector=collector,
                    specs=continues,
                    source_label=qualified_label,
                    authored_path_prefix=f"{block_authored_path}.continues",
                    field_name="continues",
                )
                self._collect_successor_issues(
                    scene_label=scene_label,
                    root_scene_labels=root_scene_labels,
                    collector=collector,
                    specs=redirects,
                    source_label=qualified_label,
                    authored_path_prefix=f"{block_authored_path}.redirects",
                    field_name="redirects",
                )
                self._collect_successor_issues(
                    scene_label=scene_label,
                    root_scene_labels=root_scene_labels,
                    collector=collector, specs=offered_actions, source_label=qualified_label,
                    authored_path_prefix=f"{block_authored_path}.offered_actions",
                    field_name="offered_actions",
                )

                block_roles = self._dependency_specs(
                    block_data.get("roles"), field_name="roles",
                    authored_path=f"{block_authored_path}.roles",
                )
                block_settings = self._dependency_specs(
                    block_data.get("settings"), field_name="settings",
                    authored_path=f"{block_authored_path}.settings",
                )
                block_kind = self._resolve_kind(
                    block_data.get("kind") or block_data.get("block_cls"),
                    fallback=Block, collector=collector, authored_path=block_authored_path,
                )
                block_input = {
                    **block_data,
                    "label": block_data.get("label") or block_label,
                    "actions": actions, "continues": continues, "redirects": redirects,
                    "offered_actions": offered_actions,
                    "roles": block_roles, "settings": block_settings,
                    "media": self._normalize_list(block_data.get("media")),
                }
                declarations = (
                    self._block_declarations(block_input)
                    if issubclass(block_kind, Block) else {}
                )
                block_payload = self._build_payload(
                    kind=block_kind,
                    payload=block_input,
                    default_label=block_label,
                    collector=collector,
                    authored_path=block_authored_path,
                )
                collector.add_declaration(
                    template_label=qualified_label,
                    payload=block_payload,
                    authored_path=block_authored_path,
                )
                template_kind = BlockTemplate if isinstance(block_payload, Block) else TemplateGroup
                if template_kind is TemplateGroup:
                    declarations = {}
                block_templ = scene_templ.declare(
                    template_kind, label=qualified_label, payload=block_payload,
                    **declarations,
                )
                self._collect_provider_ref_issues(
                    collector=collector,
                    specs=block_roles,
                    source_label=qualified_label,
                    authored_path_prefix=f"{block_authored_path}.roles",
                    field_name="roles",
                    issue_code=ISSUE_DANGLING_ACTOR_REF,
                    reference_keys=("actor_ref", "actor_template_ref"),
                )
                self._collect_provider_ref_issues(
                    collector=collector,
                    specs=block_settings,
                    source_label=qualified_label,
                    authored_path_prefix=f"{block_authored_path}.settings",
                    field_name="settings",
                    issue_code=ISSUE_DANGLING_LOCATION_REF,
                    reference_keys=("location_ref", "location_template_ref"),
                )

                self._compile_section(
                    parent=block_templ,
                    items=block_data.get("templates"),
                    fallback_kind=TraversableNode,
                    collector=collector,
                    authored_path_prefix=f"{block_authored_path}.templates",
                )

        role_addresses: dict[str, int] = {}
        for declaring_scene, declaring_data, _ in scenes:
            for role in self._normalize_list(declaring_data.get("roles")):
                role_label = role.get("label")
                if role_label:
                    address = f"{declaring_scene}.roles.{role_label}"
                    role_addresses[address] = role_addresses.get(address, 0) + 1

        for scene_label, scene_data, scene_path in scenes:
            reference = scene_data.get("owner_ref")
            if reference is None:
                continue
            candidates = list(registry.find_all(Selector(
                has_payload_kind=GraphItem, has_identifier=reference,
            )))
            owner_count = len(candidates) + role_addresses.get(reference, 0)
            if owner_count != 1:
                collector.add_settled(
                    code="compile:invalid_episode_owner", severity=CompileSeverity.ERROR,
                    message=(
                        f"Owner reference {reference!r} resolves to {owner_count} graph items."
                    ),
                    subject_label=scene_label, authored_path=f"{scene_path}.owner_ref",
                )

        entry_template_ids, resolution_strategy = self._resolve_entry_template_ids(
            metadata=metadata,
            registry=registry,
        )
        issues = collector.build_issues(
            story_label=label,
            entry_template_ids=entry_template_ids,
            resolution_strategy=resolution_strategy,
        )

        return StoryTemplateBundle(
            metadata=metadata,
            locals=locals_ns,
            template_registry=registry,
            entry_template_ids=entry_template_ids,
            issues=issues,
            root_scene_labels=sorted(root_scene_labels),
            source_map=source_map or {},
            codec_state=codec_state or {},
            codec_id=codec_id,
        )

    def decompile(self, bundle: StoryTemplateBundle) -> dict[str, Any]:
        """Project compiled templates into deterministic cardinal story data.

        This canonical authoring form deliberately preserves story semantics,
        not original source-file placement or section sugar. Codecs may encode
        the returned mapping into their own source formats later.
        """

        root = next(
            template
            for template in bundle.template_registry.values()
            if isinstance(template, TemplateGroup) and template.parent is None
        )
        metadata = _decompile_source_value(bundle.metadata)
        if bundle.entry_template_ids and "start_at" not in metadata:
            metadata["start_at"] = (
                bundle.entry_template_ids[0]
                if len(bundle.entry_template_ids) == 1
                else list(bundle.entry_template_ids)
            )

        data: dict[str, Any] = {
            "label": root.payload.get_label(),
            "metadata": metadata,
        }
        if bundle.locals:
            data["globals"] = _decompile_source_value(bundle.locals)

        actors: dict[str, dict[str, Any]] = {}
        locations: dict[str, dict[str, Any]] = {}
        scenes: dict[str, dict[str, Any]] = {}
        templates: dict[str, dict[str, Any]] = {}
        for child in root.members():
            child_data = self._decompile_template(child)
            child_key = _template_mapping_key(child)
            if isinstance(child.payload, Actor):
                _insert_decompiled_template(actors, key=child_key, data=child_data)
            elif isinstance(child.payload, Location):
                _insert_decompiled_template(locations, key=child_key, data=child_data)
            elif isinstance(child.payload, Scene):
                _insert_decompiled_template(
                    scenes,
                    key=child_key,
                    data=self._decompile_scene(child, child_data),
                )
            else:
                _insert_decompiled_template(templates, key=child_key, data=child_data)

        if templates:
            data["templates"] = templates
        if actors:
            data["actors"] = actors
        if locations:
            data["locations"] = locations
        if scenes:
            data["scenes"] = scenes
        return data

    def _decompile_scene(
        self,
        scene: TemplateGroup,
        scene_data: dict[str, Any],
    ) -> dict[str, Any]:
        scene_data.pop("templates", None)
        blocks: dict[str, dict[str, Any]] = {}
        templates: dict[str, dict[str, Any]] = {}
        for child in scene.members():
            child_data = self._decompile_template(child)
            child_key = _template_mapping_key(child, parent=scene)
            if isinstance(child.payload, Block):
                _insert_decompiled_template(blocks, key=child_key, data=child_data)
            else:
                _insert_decompiled_template(templates, key=child_key, data=child_data)
        if blocks:
            scene_data["blocks"] = blocks
        if templates:
            scene_data["templates"] = templates
        return scene_data

    @staticmethod
    def _decompile_block_effects(data: dict[str, Any]) -> None:
        """Recover Block's author-facing timing names from VM effect annotations."""
        effects = data.pop("effects", None)
        if not isinstance(effects, list):
            if effects is not None:
                data["effects"] = effects
            return

        pre_effects: list[Any] = []
        post_effects: list[Any] = []
        for effect in effects:
            if not isinstance(effect, dict):
                pre_effects.append(effect)
                continue
            source_effect = dict(effect)
            phase = source_effect.pop("trigger_phase", ResolutionPhase.UPDATE)
            if phase == ResolutionPhase.UPDATE or phase == ResolutionPhase.UPDATE.value:
                pre_effects.append(source_effect)
            elif phase == ResolutionPhase.FINALIZE or phase == ResolutionPhase.FINALIZE.value:
                post_effects.append(source_effect)
            else:
                raise ValueError(f"Cannot decompile Block effect phase {phase!r}.")

        if pre_effects:
            data["effects"] = pre_effects
        if post_effects:
            data["post_effects"] = post_effects

    def _decompile_template(self, template: EntityTemplate) -> dict[str, Any]:
        data = _decompile_source_value(EntityTemplate.decompile(template))
        if template.receiver is not None:
            data["receiver"] = _decompile_source_value(template.receiver)
        if template.phenotypes:
            data["phenotypes"] = _decompile_source_value(template.phenotypes)
        if template.phenotype is not None:
            data["phenotype"] = _decompile_source_value(template.phenotype)
        if isinstance(template.payload, Block):
            if isinstance(template, BlockTemplate):
                data.update({key: _decompile_source_value(value)
                             for key, value in template.action_specs.items() if value})
            self._decompile_block_effects(data)
        if isinstance(template, TemplateGroup):
            children = list(template.members())
            if children:
                templates: dict[str, dict[str, Any]] = {}
                for child in children:
                    _insert_decompiled_template(
                        templates,
                        key=_template_mapping_key(child, parent=template),
                        data=self._decompile_template(child),
                    )
                data["templates"] = templates
        return data

    def _compile_section(
        self,
        *,
        parent: TemplateGroup,
        items: Any,
        fallback_kind: type[Entity],
        collector: _CompileCollector,
        authored_path_prefix: str,
    ) -> None:
        for item_index, label, item_data in self._normalize_mapping(items):
            parent_label = parent.get_label()
            scoped_label = (
                label
                if getattr(parent, "parent", None) is None
                else f"{parent_label}.{label}"
            )
            item_authored_path = _authored_item_path(
                authored_path_prefix,
                item_index,
                label,
            )
            kind = self._resolve_kind(
                item_data.get("kind"),
                fallback=fallback_kind,
                collector=collector,
                authored_path=item_authored_path,
            )
            item_input = {**item_data, "label": item_data.get("label") or label}
            phenotypes = {
                key: item_input.pop(key) for key in ("phenotypes", "phenotype") if key in item_input
            }
            declarations = (
                self._block_declarations(item_input) if issubclass(kind, Block) else {}
            )
            payload = self._build_payload(
                kind=kind,
                payload=item_input,
                default_label=label,
                collector=collector,
                authored_path=item_authored_path,
            )
            collector.add_declaration(
                template_label=scoped_label,
                payload=payload,
                authored_path=item_authored_path,
            )
            template_kind = BlockTemplate if isinstance(payload, Block) else TemplateGroup
            if template_kind is TemplateGroup:
                declarations = {}
            templ = parent.declare(
                template_kind, label=scoped_label, payload=payload, **phenotypes, **declarations,
            )
            self._compile_section(
                parent=templ,
                items=item_data.get("templates"),
                fallback_kind=fallback_kind,
                collector=collector,
                authored_path_prefix=f"{item_authored_path}.templates",
            )

    @staticmethod
    def _receiver_criteria(value: Any, *, authored_path: str) -> dict[str, Any] | None:
        """Check authored receiver criteria now, not at the first runtime match.

        Criteria are ``Selector`` criteria over a live node, so each must name
        an attribute every story node has (``has_tags``, ``label``,
        ``has_kind``...) and must evaluate against one.
        """
        if value is None:
            return None
        if not isinstance(value, dict) or not value or not all(isinstance(key, str) for key in value):
            raise ValueError(f"{authored_path} must be a nonempty mapping of selector criteria")
        fields = TraversableNode.model_fields
        unknown = [key for key in value if key not in fields and not hasattr(TraversableNode, key)]
        if unknown:
            raise ValueError(f"{authored_path} names criteria story nodes do not have: {unknown}")
        probe = TraversableNode(label="receiver_probe")
        for key, criterion in value.items():  # one at a time: a miss must not hide the rest
            try:
                Selector(**{key: criterion}).matches(probe)
            except Exception as exc:
                raise ValueError(f"{authored_path}.{key} does not evaluate: {exc}") from exc
        return dict(value)

    @staticmethod
    def _dependency_specs(value: Any, *, field_name: str, authored_path: str) -> list[dict[str, Any]]:
        """Normalize role or setting specs, refusing keys nothing honours.

        A spec names its provider by reference, by criteria, or both, and the
        materializer lowers it to one Requirement. Criteria are ``Selector``
        criteria over the provider. They are not checked against a base kind's
        fields, because a world's provider kinds carry their own; a criterion
        a provider lacks fails closed, as an unresolved dependency.
        """
        reference_keys, criteria_key, own_keys = _PROVIDER_SPECS[field_name]
        allowed = _DEPENDENCY_SPEC_KEYS | set(reference_keys) | {criteria_key} | own_keys
        specs = StoryCompiler._normalize_list(value)
        for index, spec in enumerate(specs):
            path = f"{authored_path}[{index}]"
            unknown = sorted(
                key for key, item in spec.items()
                if key not in allowed
                and key not in _COMPILER_HANDLED_KEYS
                and not key.startswith("_")
                and not _is_empty_authored_value(item)
            )
            if unknown:
                raise ValueError(f"{path} has keys no {field_name} spec honours: {unknown}; "
                                 f"criteria go under {criteria_key!r}")
            criteria = spec.get(criteria_key)
            if criteria is None:
                continue
            if not isinstance(criteria, dict) or not criteria or not all(isinstance(key, str) for key in criteria):
                raise ValueError(f"{path}.{criteria_key} must be a nonempty mapping of selector criteria")
            claimed = sorted(_RESERVED_CRITERIA & set(criteria))
            if claimed:
                raise ValueError(f"{path}.{criteria_key} cannot set {claimed}: provider kind and "
                                 f"identity belong to the dependency kind and {reference_keys[0]!r}, "
                                 f"and Requirement fields are not provider criteria")
        return specs

    @staticmethod
    def _normalize_mapping(value: Any) -> list[tuple[int, str, dict[str, Any]]]:
        if not value:
            return []
        if isinstance(value, dict):
            items: list[tuple[int, str, dict[str, Any]]] = []
            for index, (label, data) in enumerate(value.items()):
                if isinstance(data, dict):
                    payload = dict(data)
                else:
                    payload = dict(getattr(data, "model_dump", lambda **_: {})())
                payload.setdefault("label", label)
                items.append((index, str(label), payload))
            return items
        items = []
        anon_counter = 0
        for index, item in enumerate(value):
            if isinstance(item, dict):
                payload = dict(item)
            else:
                payload = dict(getattr(item, "model_dump", lambda **_: {})())
            label = payload.get("label")
            if not label:
                label = f"_anon_{anon_counter}"
                anon_counter += 1
                payload["label"] = label
                payload["_is_anonymous"] = True
            items.append((index, str(label), payload))
        return items

    @staticmethod
    def _normalize_list(value: Any) -> list[dict[str, Any]]:
        if not value:
            return []
        if isinstance(value, dict):
            out: list[dict[str, Any]] = []
            for label, data in value.items():
                if isinstance(data, dict):
                    payload = dict(data)
                else:
                    payload = dict(getattr(data, "model_dump", lambda **_: {})())
                payload.setdefault("label", label)
                out.append(payload)
            return out
        out = []
        for item in value:
            if isinstance(item, dict):
                out.append(dict(item))
            else:
                out.append(dict(getattr(item, "model_dump", lambda **_: {})()))
        return out

    @staticmethod
    def _canonicalize_action_specs(
        specs: list[dict[str, Any]],
        *,
        default_activation: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return canonical action specs for one scene.

        A bare successor name defers to the scope it is wired in, so it stays
        bare here; :func:`qualify_successor_ref` places it at wiring.

        ``default_activation`` is what the block's field name already says -
        a continue follows on its own, a redirect fires first - applied when
        the entry does not name its own trigger, by the same rule the script
        models use.
        """
        normalized: list[dict[str, Any]] = []
        for spec in specs:
            payload = with_default_activation(dict(spec), default_activation)
            inferred = payload.get("successor_is_inferred") is True
            authored = None if inferred else payload.get("authored_successor_ref")
            if inferred:
                payload.pop("authored_successor_ref", None)
            elif not (isinstance(authored, str) and authored):
                authored = payload.get("successor_ref")
                if authored is None:
                    authored = (
                        payload.get("successor")
                        or payload.get("next")
                        or payload.get("target_ref")
                        or payload.get("target_node")
                    )
                if isinstance(authored, str) and authored:
                    payload["authored_successor_ref"] = authored

            canonical = payload.get("successor_ref")
            if not (isinstance(canonical, str) and canonical):
                canonical = authored
            if isinstance(canonical, str) and canonical:
                payload["successor_ref"] = canonical
                payload["successor_is_absolute"] = False
            normalized.append(payload)
        return normalized

    @staticmethod
    def _collect_successor_issues(
        *,
        collector: _CompileCollector,
        specs: list[dict[str, Any]],
        source_label: str,
        scene_label: str,
        root_scene_labels: set[str],
        authored_path_prefix: str,
        field_name: str,
    ) -> None:
        from .materializer import qualify_successor_ref

        for index, spec in enumerate(specs):
            canonical_ref = _coerce_text(spec.get("successor_ref"))
            if not canonical_ref or canonical_ref == "current":
                continue
            canonical_ref, _ = qualify_successor_ref(
                canonical_ref, scene_label=scene_label, root_scene_labels=root_scene_labels,
            )
            authored_ref = _coerce_text(spec.get("authored_successor_ref")) or canonical_ref
            subject_label = StoryCompiler._diagnostic_subject_label(
                source_label=source_label,
                spec=spec,
                field_name=field_name,
                index=index,
            )
            collector.add_pending(
                code=ISSUE_DANGLING_SUCCESSOR_REF,
                subject_label=subject_label,
                authored_path=f"{authored_path_prefix}[{index}]",
                related_identifiers=[canonical_ref],
                details={
                    "field": field_name,
                    "authored_ref": authored_ref,
                    "canonical_ref": canonical_ref,
                },
            )

    @staticmethod
    def _collect_provider_ref_issues(
        *,
        collector: _CompileCollector,
        specs: list[dict[str, Any]],
        source_label: str,
        authored_path_prefix: str,
        field_name: str,
        issue_code: str,
        reference_keys: tuple[str, str],
    ) -> None:
        for index, spec in enumerate(specs):
            reference_key, identifier = StoryCompiler._first_reference(spec, *reference_keys)
            if not identifier:
                continue
            subject_label = StoryCompiler._diagnostic_subject_label(
                source_label=source_label,
                spec=spec,
                field_name=field_name,
                index=index,
            )
            collector.add_pending(
                code=issue_code,
                subject_label=subject_label,
                authored_path=f"{authored_path_prefix}[{index}]",
                related_identifiers=[identifier],
                details={
                    "reference_key": reference_key,
                    "missing_ref": identifier,
                },
            )

    @staticmethod
    def _first_reference(spec: dict[str, Any], *keys: str) -> tuple[str, str | None]:
        for key in keys:
            value = _coerce_text(spec.get(key))
            if value:
                return key, value
        return keys[0], None

    @staticmethod
    def _diagnostic_subject_label(
        *,
        source_label: str,
        spec: dict[str, Any],
        field_name: str,
        index: int,
    ) -> str:
        explicit_label = _coerce_text(spec.get("label"))
        if explicit_label:
            return f"{source_label}.{explicit_label}"
        return f"{source_label}.{field_name}[{index}]"

    @staticmethod
    def _resolve_entry_template_ids(
        *,
        metadata: dict[str, Any],
        registry: TemplateRegistry,
    ) -> tuple[list[str], str]:
        """Resolve compile-time entry template ids using authored priority rules."""
        start_at = metadata.get("start_at")
        if isinstance(start_at, str) and start_at:
            return [start_at], "metadata.start_at"
        if isinstance(start_at, list):
            values = [str(v) for v in start_at if str(v)]
            if values:
                return values, "metadata.start_at"

        block_templates = [
            template
            for template in registry.values()
            if hasattr(template, "has_payload_kind") and template.has_payload_kind(Block)
            and not (
                isinstance(template.parent, TemplateGroup)
                and isinstance(template.parent.payload, Scene)
                and template.parent.payload.owner_ref is not None
            )
        ]

        for tag_name in ("start", "entry"):
            for template in block_templates:
                if template.has_tags({tag_name}):
                    return [template.get_label()], f"tag:{tag_name}"

        for template in block_templates:
            payload = getattr(template, "payload", None)
            if payload is None:
                continue
            block_locals = getattr(payload, "locals", None) or {}
            if isinstance(block_locals, dict) and (
                block_locals.get("is_start") or block_locals.get("start_at")
            ):
                return [template.get_label()], "locals:start"

        for template in block_templates:
            label = template.get_label()
            short_label = label.rsplit(".", 1)[-1] if "." in label else label
            if short_label.lower() == "start":
                return [label], "label:start"

        first_block = block_templates[0] if block_templates else None
        if first_block is not None:
            return [first_block.get_label()], "first_block"

        return [], "none"

    @staticmethod
    def _next_block_label(
        blocks: list[tuple[int, str, dict[str, Any]]],
        current_index: int,
        scene_label: str,
    ) -> str | None:
        next_index = current_index + 1
        if next_index >= len(blocks):
            return None
        return f"{scene_label}.{blocks[next_index][1]}"

    def _resolve_kind(
        self,
        raw_kind: Any,
        *,
        fallback: type[Entity],
        collector: "_CompileCollector",
        authored_path: str,
    ) -> type[Entity]:
        """Resolve an authored ``kind`` to an Entity class.

        Explicit class objects and dotted paths identify an Entity subclass
        exactly. Bare strings resolve through the cardinal vocabulary before
        the world's contributed ``class_registry``, so a bundle cannot quietly
        redefine ``Block`` or ``Scene`` while explicit forms remain unambiguous.

        An authored name that resolves to nothing is reported rather than
        silently downgraded to ``fallback``. A world losing its own block kinds
        should not look like a world that never declared any.
        """
        if isinstance(raw_kind, type):
            if issubclass(raw_kind, Entity):
                return raw_kind
            return fallback

        if isinstance(raw_kind, str):
            import_error: Exception | None = None
            if "." in raw_kind:
                try:
                    module_name, class_name = raw_kind.rsplit(".", 1)
                    cls = getattr(import_module(module_name), class_name)
                except Exception as exc:  # noqa: BLE001 - reported, not swallowed
                    import_error = exc
                else:
                    if isinstance(cls, type) and issubclass(cls, Entity):
                        return cls
                    import_error = TypeError(
                        f"Imported target '{raw_kind}' is not an Entity subclass"
                    )
            else:
                cardinal = self._map_external_kind(raw_kind)
                if cardinal is not None:
                    return cardinal
                contributed = self._map_contributed_kind(raw_kind, collector=collector)
                if contributed is not None:
                    return contributed
            self._report_unresolved_kind(
                raw_kind,
                fallback=fallback,
                collector=collector,
                authored_path=authored_path,
                error=import_error,
            )

        return fallback

    @staticmethod
    def _map_contributed_kind(
        kind_name: str,
        *,
        collector: "_CompileCollector",
    ) -> type[Entity] | None:
        """Resolve a name through the world's contributed class registry."""
        candidate = collector.class_registry.get(kind_name)
        if isinstance(candidate, type) and issubclass(candidate, Entity):
            return candidate
        return None

    @staticmethod
    def _report_unresolved_kind(
        raw_kind: str,
        *,
        fallback: type[Entity],
        collector: "_CompileCollector",
        authored_path: str,
        error: Exception | None = None,
    ) -> None:
        details: dict[str, JsonValue] = {
            "kind": raw_kind,
            "fallback_kind": fallback.__name__,
            "known_kinds": sorted(collector.class_registry),
        }
        # A dotted path that failed to import or named a non-Entity target is a
        # different authoring problem from a bare name nobody declared. Carry
        # the reason so the author can tell them apart.
        if error is not None:
            details["error"] = f"{type(error).__name__}: {error}"
        collector.add_settled(
            code=ISSUE_UNRESOLVED_KIND,
            severity=CompileSeverity.WARNING,
            message=(
                f"Authored kind '{raw_kind}' did not resolve; "
                f"compiled as '{fallback.__name__}'."
            ),
            subject_label=raw_kind,
            authored_path=authored_path,
            details=details,
        )

    @staticmethod
    def _map_external_kind(kind_name: str) -> type[Entity] | None:
        """Resolve a cardinal vocabulary name, or ``None`` if the core does not name it.

        Returning ``None`` rather than a fallback keeps "the core does not know
        this name" distinguishable from "the core maps this name to the same
        class the section already defaults to". Collapsing those two made
        ``kind: Block`` inside ``blocks`` look unresolved.
        """
        return _CARDINAL_KINDS.get(kind_name)

    @staticmethod
    def _block_declarations(payload: dict[str, Any]) -> dict[str, Any]:
        from .materializer import action_template_from_spec

        specs_by_field = {}
        templates_by_field = {}
        existing = payload.pop("action_templates", {}) or {}
        for field in ("actions", "continues", "redirects", "offered_actions"):
            specs = StoryCompiler._normalize_list(payload.pop(field, None))
            specs = [with_default_activation(spec, DEFAULT_ACTIVATION_BY_FIELD.get(field))
                     for spec in specs]
            specs_by_field[field] = specs
            templates_by_field[field] = existing[field] if field in existing else [
                action_template_from_spec(
                    {**spec, "successor_ref": _coerce_text(
                        spec.get("successor_ref") or spec.get("successor")
                        or spec.get("next") or spec.get("target_ref") or spec.get("target_node")
                    )},
                ) for spec in specs
            ]
        return {"action_specs": specs_by_field, "action_templates": templates_by_field}

    @staticmethod
    def _build_payload(
        kind: type[Entity],
        payload: dict[str, Any],
        default_label: str,
        *,
        collector: _CompileCollector,
        authored_path: str,
    ) -> Entity:
        payload = dict(payload)

        if issubclass(kind, Block):
            StoryCompiler._lower_node_effects(payload)

        if issubclass(kind, Block) and isinstance(payload.get("content"), str):
            _report_invalid_dialog_callout(
                collector=collector,
                authored_path=authored_path,
                label=str(payload.get("label") or default_label),
                content=payload["content"],
            )

        if isinstance(payload.get("effects"), list):
            normalized_effects: list[dict[str, Any] | TraversableEffect] = []
            for effect in payload["effects"]:
                if isinstance(effect, str):
                    normalized_effects.append({"expr": effect})
                elif isinstance(effect, dict):
                    normalized_effects.append(dict(effect))
                elif isinstance(effect, TraversableEffect):
                    normalized_effects.append(effect)
            payload["effects"] = normalized_effects

        # Authored ``conditions`` are availability predicates: map them onto
        # the entity's ``availability`` field (mirrors the effects path).
        # Without this they would land as an ignored extra attribute and
        # silently gate nothing. Only do this for availability-capable kinds
        # that don't define their own ``conditions`` field, so a custom kind's
        # authored ``conditions`` data is not silently stripped.
        kind_fields = getattr(kind, "model_fields", {})
        if (
            "availability" in kind_fields
            and "conditions" not in kind_fields
            and isinstance(payload.get("conditions"), list)
        ):
            normalized_conditions: list[dict[str, Any]] = []
            for condition in payload["conditions"]:
                if isinstance(condition, str):
                    normalized_conditions.append({"expr": condition})
                elif isinstance(condition, dict):
                    normalized_conditions.append(dict(condition))
            existing = payload.get("availability")
            if isinstance(existing, list):
                payload["availability"] = [*existing, *normalized_conditions]
            else:
                payload["availability"] = normalized_conditions
            payload.pop("conditions", None)

        if kind is Action:
            if payload.get("successor_ref") is None:
                # Same first-truthy-else-last choice the chained ``or`` made,
                # kept as a loop so the consumed spelling can be dropped from
                # the payload instead of being reported as an ignored key.
                mapped_ref = None
                mapped_key = None
                for ref_key in ("successor", "next", "target_ref", "target_node"):
                    mapped_ref = payload.get(ref_key)
                    mapped_key = ref_key
                    if mapped_ref:
                        break
                if mapped_ref is not None:
                    payload["successor_ref"] = mapped_ref
                    payload.pop(mapped_key, None)
            if not payload.get("text") and payload.get("content"):
                payload["text"] = payload.pop("content")

        if issubclass(kind, Block) and payload.get("_is_anonymous"):
            payload["is_anonymous"] = True

        allowed = set(getattr(kind, "model_fields", {}).keys())
        filtered = {k: v for k, v in payload.items() if k in allowed}
        filtered.setdefault("label", payload.get("label") or default_label)

        _report_dropped_authored_keys(
            collector=collector,
            authored_path=authored_path,
            label=filtered.get("label", default_label),
            kind=kind,
            payload=payload,
            allowed=allowed,
        )

        try:
            return kind(**filtered)
        except Exception as error:
            label = filtered.get("label", default_label)
            _report_payload_construction_failure(
                collector=collector,
                authored_path=authored_path,
                label=label,
                kind=kind,
                payload=filtered,
                error=error,
            )
            fallback = TraversableNode(label=label)
            if "locals" in payload and isinstance(payload["locals"], dict):
                fallback.locals.update(payload["locals"])
            return fallback

    @staticmethod
    def _lower_node_effects(payload: dict[str, Any]) -> None:
        """Lower authored node timing names into VM's one phase-tagged effect list."""
        if "effects" in payload and "pre_effects" in payload:
            raise ValueError("Use either 'effects' or 'pre_effects', not both.")

        if "effects" in payload:
            authored_effects = payload.pop("effects")
        else:
            authored_effects = payload.pop("pre_effects", None)
        post_effects = payload.pop("post_effects", None)
        if authored_effects is None and post_effects is None:
            return

        payload["effects"] = [
            *StoryCompiler._phase_effects(authored_effects, ResolutionPhase.UPDATE),
            *StoryCompiler._phase_effects(post_effects, ResolutionPhase.FINALIZE),
        ]

    @staticmethod
    def _phase_effects(
        effects: Any,
        phase: ResolutionPhase,
    ) -> list[TraversableEffect]:
        """Build authored node effects with their field's fixed phase."""
        if effects is None:
            return []
        if not isinstance(effects, list):
            raise ValueError("Node effects must be a list.")

        lowered: list[TraversableEffect] = []
        for effect in effects:
            if isinstance(effect, str):
                lowered.append(TraversableEffect(expr=effect, trigger_phase=phase))
                continue
            if isinstance(effect, dict):
                if "trigger_phase" in effect:
                    raise ValueError(
                        "Node effect timing belongs to 'pre_effects' or 'post_effects', "
                        "not 'trigger_phase'.",
                    )
                lowered.append(
                    TraversableEffect.model_validate(
                        {**effect, "trigger_phase": phase},
                    ),
                )
                continue
            raise ValueError("Each node effect must be an expression string or mapping.")
        return lowered
