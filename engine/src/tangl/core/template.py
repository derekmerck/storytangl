# tangl/core/template.py
# language=markdown
"""Templates (v38): compile/decompile and materialization.

This module defines the authoring boundary for core templates and separates
compile/decompile from runtime materialization.

See Also
--------
:class:`tangl.core.record.Record`
    Template records inherit frozen/content/seq behavior from ``Record``.
:mod:`tangl.core.registry`
    Registry-aware and hierarchical behaviors used by template containers.

Notes
-----
``NONGENERIC_FIELDS`` defines runtime-only fields stripped by ``decompile()``.
"""
from __future__ import annotations

from collections.abc import Container
from copy import deepcopy
from typing import Optional, Iterator, TypeVar, Generic, Type, Self, Any
from uuid import UUID, uuid4, uuid5
import logging
from fnmatch import fnmatch
from random import Random
import re

from pydantic import Field, model_validator

from tangl.type_hints import Hash, UnstructuredData, Identifier
from tangl.utils.reduce_default import reduce_default
from .entity import Entity
from .phenotype import address_draw, overlay, prime, variations
from .selector import Selector
from .registry import Registry, HierarchicalGroup, RegistryAware
from .record import Record

logger = logging.getLogger(__name__)
logger.setLevel(logging.WARNING)

ET = TypeVar("ET", bound=Entity)

NONGENERIC_FIELDS = {'uid', 'seq'}  # discarded when decompiling to script
_BRACE_RE = re.compile(r"\{([^{}]+)\}")
MAX_SCOPE_BRACE_EXPANSIONS = 256
TEMPLATE_NS = UUID("6d1f3c52-5c0e-5b8f-9a51-7a0c2e4b8d13")


def template_uid(content_hash: Hash) -> UUID:
    """Return the definition id of the template whose content hashes to ``content_hash``."""
    return uuid5(TEMPLATE_NS, content_hash.hex())


def registry_namespace(registry: Registry) -> UUID:
    """Return the root declaration id for templates registered by name in ``registry``."""
    return uuid5(TEMPLATE_NS, registry.label) if registry.label else TEMPLATE_NS


def allocate_declaration_uid(declared_in: UUID, label: str, taken: Container[UUID]) -> UUID:
    """Allocate a fresh declaration of ``label`` in ``declared_in``.

    Every fresh declaration takes the lowest occurrence whose id is not in
    ``taken`` (the registry, or what a compile has allocated so far): this is
    the only allocator. A declaration is its place, so a slot freed by removal
    is reused by the next declaration of that label there; ``templ_hash`` still
    tells a revision apart. Replacing a live declaration is ``revise()`` only.
    """
    occurrence = 0
    while (uid := declaration_uid(declared_in, label, occurrence)) in taken:
        occurrence += 1
    return uid


def declaration_uid(declared_in: UUID, label: str, occurrence: int = 0) -> UUID:
    """Return the id of the ``occurrence``-th template declared as ``label`` in ``declared_in``.

    Authors may repeat a label among siblings (the compiler reports it); each
    repetition is its own declaration, so the address counts them.
    """
    return uuid5(declared_in, label if occurrence == 0 else f"{label}\x00{occurrence}")


class _ScopeExpansionLimitError(ValueError):
    """Raised when admission-scope brace expansion exceeds configured limit."""


def _expand_scope_braces(
    pattern: str,
    *,
    max_expansions: int = MAX_SCOPE_BRACE_EXPANSIONS,
) -> list[str]:
    remaining = max_expansions

    def _expand(value: str) -> list[str]:
        nonlocal remaining
        match = _BRACE_RE.search(value)
        if match is None:
            if remaining <= 0:
                raise _ScopeExpansionLimitError(
                    "admission_scope brace expansion exceeds maximum allowed combinations"
                )
            remaining -= 1
            return [value]

        prefix = value[: match.start()]
        suffix = value[match.end() :]
        options = [opt.strip() for opt in match.group(1).split(",")]

        expanded: list[str] = []
        for option in options:
            for tail in _expand(suffix):
                expanded.append(f"{prefix}{option}{tail}")
        return expanded

    return _expand(pattern)


def _split_scope_path(path: str | None) -> list[str]:
    if not isinstance(path, str) or not path:
        return []
    return [segment for segment in path.split(".") if segment]


def _scope_admitted_single(expanded_scope: str, ctx_parts: list[str]) -> bool:
    """Match scope prefix against a placement context with an implicit leaf.

    ``admission_scope`` is interpreted as a prefix over container/context segments.
    The target context must include one additional trailing segment (the placement
    leaf), so a scope like ``a.b`` admits ``a.b.c`` but not ``a.b``.
    """
    scope_parts = _split_scope_path(expanded_scope)
    if not scope_parts:
        return True

    if scope_parts[-1] in ("*", "**"):
        prefix = scope_parts[:-1]
    else:
        prefix = scope_parts

    if len(ctx_parts) <= len(prefix):
        return False

    for expected, actual in zip(prefix, ctx_parts):
        if not fnmatch(actual, expected):
            return False
    return True


def _scope_admitted(template_scope: str | None, target_ctx: str | None) -> bool:
    if template_scope in (None, "", "*"):
        return True
    if not isinstance(target_ctx, str) or not target_ctx:
        return False

    ctx_parts = _split_scope_path(target_ctx)
    if not ctx_parts:
        return False

    try:
        expanded_scopes = _expand_scope_braces(template_scope)
    except _ScopeExpansionLimitError:
        # Fail closed for pathological expansion inputs.
        return False

    for expanded in expanded_scopes:
        if _scope_admitted_single(expanded, ctx_parts):
            return True
    return False


class EntityTemplate(RegistryAware, Record, Generic[ET]):
    """EntityTemplate(payload: Entity)

    Template wrapper around an entity payload.

    Why
    ----
    ``EntityTemplate`` separates authoring-time prototypes from runtime
    entities. A template can be compiled, searched, stored, and materialized
    repeatedly without becoming part of the live graph itself.

    Key Features
    ------------
    * Supports authoring-loop transforms through ``compile`` and ``decompile``.
    * Supports runtime instantiation through :meth:`materialize`.
    * Distinguishes template-kind matching from payload-kind matching so callers
      can query wrapper shape and produced entity kind independently.
    * Can participate in template registries and hierarchical groups used by
      provisioning and materialization.

    API
    ---
    - :meth:`has_template_kind` checks the wrapper record type.
    - :meth:`has_payload_kind` checks the materialized entity kind.
    - :meth:`has_kind` matches either axis as a convenience.
    - :meth:`materialize` creates a live entity from the stored payload.

    Example
    -------
        >>> class PseudoEntity(Entity): ...
        >>> data = {'label': 'abc'}
        >>> templ = EntityTemplate.from_data(data, default_kind=PseudoEntity)
        >>> templ.has_template_kind(EntityTemplate) and templ.has_payload_kind(PseudoEntity)
        True
        >>> templ.materialize()
        <PseudoEntity:abc>
        >>> class PseudoEntity2(PseudoEntity): ...
        >>> templ.materialize(kind=PseudoEntity2, label="def")
        <PseudoEntity2:def>
        >>> templ.materialize().uid != templ.payload.uid  # fresh id by default
        True
    """

    # By default, templates are generic archetypes and may be used without restriction.
    # In some cases, we want to impose other restrictions, for example, only allowing a
    # template to be used within a scope, or once per scope.  That should be captured in
    # metadata.

    payload: ET = Field(
        ...,
        exclude=True,
        json_schema_extra={"unstructurable": True},
    )
    # Excluded from pydantic model_dump; generic unstructurable recursion handles payload.
    admission_scope: str | None = None
    # Optional target-context scope gate for provisioning admission.
    receiver: dict[str, Any] | None = None
    # Which live node receives an instance of this template: the nearest node
    # at or around the requester that matches these ``Selector`` criteria. The instance belongs to it, at
    # ``instance_uid(receiver, template)`` (one lair per town), and a template
    # with a receiver has no instance at its declared site. This gate works in
    # the live graph, as an affordance does; ``admission_scope`` works in
    # declaration space, over templates and concepts that need not exist yet.
    phenotypes: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # Named variants of the payload's defaults, kept as raw data because any
    # value may be a distribution, drawn anew for each instance.
    phenotype: str | list[str] | dict[str, float] | None = None
    # Which one an instance takes when whoever asks does not say: a name, or a
    # mix of names by the same drawing rules.
    declared_in: UUID | None = None
    # Where this template is declared: its group, or the namespace of the registry
    # it was registered in by name. ``None`` for a definition that is never
    # registered by name (an Action template inside a Block, a runtime offer's).

    def __init__(self, registry=None, **kwargs) -> None:
        # Registered by name at construction: a fresh declaration in that
        # registry, allocated its final id before it registers.
        declare = registry is not None and kwargs.get("declared_in") is None and "uid" not in kwargs
        if declare:
            kwargs["declared_in"] = namespace = registry_namespace(registry)
        super().__init__(**kwargs)
        if declare:
            self.__dict__["uid"] = allocate_declaration_uid(
                namespace, self.get_label(), registry.members,
            )
        if registry is not None:
            registry.add(self)

    @model_validator(mode="after")
    def _uid_from_identity(self) -> Self:
        # A declaration's id is its place, fixed at construction (see
        # ``TemplateGroup.declare``) and persisted with it. A definition's id
        # is its content, so a supplied one must match.
        supplied = "uid" in self.model_fields_set
        if self.declared_in is not None:
            if not supplied:
                self.__dict__["uid"] = declaration_uid(self.declared_in, self.get_label())
            return self
        uid = template_uid(self.content_hash())
        if supplied and self.uid != uid:
            raise ValueError(
                f"Template uid {self.uid} is not its content id {uid}; a definition's uid "
                "is derived from its content and cannot be supplied"
            )
        self.__dict__["uid"] = uid
        return self

    @model_validator(mode="after")
    def _check_phenotypes(self) -> Self:
        # Every option is tried now, so a misspelled rare one cannot wait for play.
        if self.phenotype is not None:
            self._check_phenotype_names(self.phenotype)
            if not isinstance(self.phenotype, str):
                reduce_default(self.phenotype, Random(0))  # weights that cannot be drawn fail here
        kind = type(self.payload)
        for name, defaults in self.phenotypes.items():
            try:
                for primed in variations(kind, defaults, uid=self.uid):
                    self.payload.evolve(**overlay(kind, self.payload.unstructure(), primed))
            except (TypeError, ValueError, LookupError) as exc:
                raise ValueError(
                    f"Phenotype {name!r} of template {self.get_label()!r}: {exc}"
                ) from exc
        return self

    def _check_phenotype_names(self, phenotype: str | list[str] | dict[str, float]) -> None:
        names = {phenotype} if isinstance(phenotype, str) else set(phenotype)
        if not names or (unknown := names - self.phenotypes.keys()):
            raise ValueError(
                f"Template {self.get_label()!r} has no phenotype {sorted(unknown) if names else phenotype}; "
                f"it declares {sorted(self.phenotypes)}"
            )

    def revise(self, **payload_updates) -> Self:
        """Return this template with a revised payload and its id re-derived.

        Templates are shapes: revise one by replacement, not by mutating its
        payload in place. A definition gets a new id; a declaration keeps its id
        and carries a new ``content_hash``.
        """
        data = self.unstructure()
        if self.declared_in is None:
            data.pop("uid")  # a definition's id is its content; a declaration keeps its place
        data["payload"] = self.payload.evolve(**payload_updates)
        return self.structure(data)

    def get_label(self):
        """Return template label, falling back to a payload-derived label."""
        return self.label or f"from-{self.payload.get_label()}"

    def get_hashable_content(self):
        """Use generic payload data as content; where it is declared is not content."""
        payload = self.payload.unstructure()
        for f in NONGENERIC_FIELDS:
            payload.pop(f, None)
        content = {"payload": payload, "admission_scope": self.admission_scope}
        if self.receiver is not None:  # who may receive it is shape
            content["receiver"] = self.receiver
        if self.phenotypes:  # so is what an instance may turn out to be
            content["phenotypes"] = self.phenotypes
            content["phenotype"] = self.phenotype
        return content

    @classmethod
    def from_entity(cls, entity: Entity):
        """Build a template from a deep-evolved payload copy."""
        return cls(payload=entity.evolve())  # holds a clean, deep copy

    @classmethod
    def from_data(cls, data: UnstructuredData, default_kind: Type[ET] = None) -> Self:
        """Build a template from constructor-form payload data."""
        payload_data = dict(data)
        if default_kind is not None:
            payload_data.setdefault('kind', default_kind)
        entity = Entity.structure(payload_data)
        return cls.from_entity(entity)

    # conflate/delegate identity matching
    def has_kind(self, kind: Type[Entity]) -> bool:
        """Return ``True`` when kind matches template wrapper or payload kind."""
        return super().has_kind(kind) or self.payload.has_kind(kind)

    def has_template_kind(self, kind: Type[Entity]) -> bool:
        """Return ``True`` when kind matches only the template wrapper kind."""
        return super().has_kind(kind)

    def has_payload_kind(self, kind: Type[Entity]) -> bool:
        """Return ``True`` when kind matches only the payload kind."""
        return self.payload.has_kind(kind)

    def has_tags(self, *tags) -> bool:
        """Match tags against the union of template tags and payload tags."""
        if len(tags) == 0:
            return True
        if len(tags) == 1 and tags[0] is None:
            return True
        if len(tags) == 1 and isinstance(tags[0], (tuple, list, set)):
            tags = tuple(tags[0])
        return set(tags).issubset(self.tags.union(self.payload.tags))

    def get_identifiers(self) -> set[Identifier]:
        """Return combined identifier set from template and payload."""
        return super().get_identifiers().union(self.payload.get_identifiers())

    def received_by(self) -> list[EntityTemplate]:
        """Return this template and the groups it is declared in that name a receiver.

        A member of a received template (a lair's mouth) exists only inside an
        instance of that template, so it needs that instance or a receiver for it.
        """
        found: list[EntityTemplate] = []
        template: EntityTemplate | None = self
        while template is not None:
            if template.receiver is not None:
                found.append(template)
            registry = template.registry
            declared_in = template.declared_in
            template = registry.get(declared_in) if registry is not None and declared_in else None
        return found

    def admitted_to(self, target_ctx: str | None) -> bool:
        """Return whether this template admits provisioning at ``target_ctx``."""
        return _scope_admitted(self.admission_scope, target_ctx)

    # create copies
    def materialize(
        self,
        preserve_uid: bool = False,
        phenotype: str | list[str] | dict[str, float] | None = None,
        **updates,
    ) -> ET:
        """Materialize a payload copy with optional overrides.

        ``kind`` overrides must narrow (subclass) relative to payload kind.

        ``phenotype`` names one of this template's ``phenotypes``, or a mix of
        them, and defaults to the template's own ``phenotype``. Updates win over
        the phenotype, which wins over the payload, which wins over class defaults.
        """
        # if preserve_uid is true
        if 'kind' in updates:
            if not issubclass(updates['kind'], self.payload.__class__):
                raise TypeError(
                    "materialize kind must be a subclass of payload kind "
                    f"{self.payload.__class__.__name__}, got {updates['kind'].__name__}"
                )
        if not preserve_uid:
            uid = updates.setdefault('uid', uuid4())  # create a new uid if not provided
            phenotype = phenotype or self.phenotype
            if phenotype is not None:
                updates = self._primed(phenotype, uid=uid, updates=updates)
            updates['templ_id'] = self.uid  # which template made it
            updates['templ_hash'] = self.content_hash()  # which revision of it
        else:
            updates.pop('uid', None)  # exact copy, discard any override uid
        return self.payload.evolve(**updates)

    def _primed(
        self, phenotype: str | list[str] | dict[str, float], *, uid: UUID, updates: dict[str, Any],
    ) -> dict[str, Any]:
        """Return the payload's data under one phenotype, under ``updates``."""
        self._check_phenotype_names(phenotype)
        kind = updates.get("kind", type(self.payload))
        draw = address_draw(uid)
        name = phenotype if isinstance(phenotype, str) else draw("phenotype", phenotype)
        primed = prime(kind, deepcopy(self.phenotypes[name]), uid=uid, draw=draw)
        return overlay(kind, overlay(kind, self.payload.unstructure(), primed), updates)

    def decompile(self, generify = True) -> UnstructuredData:
        """Return author-facing payload script data.

        When ``generify`` is true, runtime-only fields in ``NONGENERIC_FIELDS`` are removed.
        """
        # typically decompile will be used to go back to an author-facing
        # script format, so we want to generify the payload as much as
        # possible by removing irrelevant live instance fields.
        data = self.payload.unstructure()
        if generify:
            for f in NONGENERIC_FIELDS:
                data.pop(f, None)
            if data.get('kind', None) is Entity:
                # get rid of kind if it's redundant
                # we will track this more extensively with 'explicit_fields'
                # metadata during compile and defaults based on template subtypes
                data.pop('kind', None)
        return data

    @classmethod
    def compile(
        cls, data: UnstructuredData, _ctx=None, declared_in: UUID | None = None,
        taken: set[UUID] | None = None,
    ) -> Self:
        """Compile author-facing payload script data into a template record."""
        # Convenience for `structure(payload=<unstructured entity>)`
        templ = cls.structure({'payload': data, 'declared_in': declared_in}, _ctx=_ctx)
        if declared_in is not None and taken is not None:
            templ.__dict__["uid"] = allocate_declaration_uid(declared_in, templ.get_label(), taken)
            taken.add(templ.uid)
        return templ

class TemplateRegistry(Registry[EntityTemplate]):
    """Registry of templates with convenience materialization and authoring helpers.

    `TemplateRegistry` is the primary container for authoring-loop operations:

    - `compile(script)` builds a flat registry from a list of script dicts.
    - `decompile_all()` emits a list of script dicts from top-level template groups.

    Materialization helpers (`materialize_one`, `materialize_all`) provide a simple bridge
    into runtime, but they are not required for linting/compile/decompile.

    Example:
        >>> tr = TemplateRegistry()
        >>> tr.add(EntityTemplate.from_data({'label': 'abc'}))
        >>> tr.add(EntityTemplate.from_data({'label': 'def'}))
        >>> tr.materialize_one(Selector.from_identifier('abc'))
        <Entity:abc>
        >>> list(tr.materialize_all())
        [<Entity:abc>, <Entity:def>]
    """

    def add(self, value: EntityTemplate, _ctx=None) -> None:
        """Register ``value``; a held id is replaced only by its own revision."""
        existing = self.members.get(value.uid)
        if existing is not None and existing is not value and (
            existing.get_label() != value.get_label()
            or existing.declared_in != value.declared_in
        ):
            raise ValueError(
                f"Template {value.get_label()!r} has the same id as "
                f"{existing.get_label()!r}; registering it would lose the other"
            )
        super().add(value, _ctx=_ctx)

    def materialize_one(self, selector: Selector = None, sort_key=None, update: dict = None) -> Optional[ET]:
        """Materialize the first matching template, or ``None`` when not found."""
        templ = self.find_one(selector=selector, sort_key=sort_key)
        if templ is not None:
            update = update or {}
            return templ.materialize(**update)

    def materialize_all(self, selector: Selector = None, sort_key=None) -> Iterator[ET]:
        """Materialize all matching templates lazily."""
        # If you want to apply an update, do it one at a time.
        templs = self.find_all(selector=selector, sort_key=sort_key)
        return (templ.materialize() for templ in templs)

    @classmethod
    def compile(cls, data: list[UnstructuredData], _ctx=None, **kwargs) -> Self:
        """Compile top-level script list into a flat template registry."""
        # this is 'registry = compile(script)' when script is a list of top-level template groups.
        inst = cls(**kwargs)
        namespace = registry_namespace(inst)
        taken: set[UUID] = set()  # one allocation across every top-level item
        labels = [item.get('label') for item in data]
        if repeated := sorted({str(label) for label in labels if labels.count(label) > 1}):
            logger.warning("Top-level templates share labels %s; each is its own declaration",
                           repeated)
        for item in data:
            item = dict(item)
            factory = TemplateGroup if 'members' in item else EntityTemplate
            template = factory.compile(data=item, _ctx=_ctx, declared_in=namespace, taken=taken)
            if isinstance(template, Iterator):
                # Factory may yield multiple items.
                for t in template:
                    inst.add(t)
            else:
                inst.add(template)
        return inst

    def decompile_all(self, generify = True) -> list[UnstructuredData]:
        """Decompile top-level template groups into author-facing script data."""
        # this is 'script = decompile(registry)' when script is a list of top-level template groups
        data: list[UnstructuredData] = []

        top_level = self.find_all(Selector(
            has_template_kind=TemplateGroup,
            parent=None))
        for item in top_level:
            logger.debug("Decomposing tl item: %r %r", item, item.parent)
            data.append(item.decompile(generify=generify))
        return data


class TemplateGroup(EntityTemplate, HierarchicalGroup):
    """Template + hierarchical group membership for script-shaped trees.

    A `TemplateGroup` is both:

    - an `EntityTemplate` wrapping a payload (the group node), and
    - a `HierarchicalGroup` whose membership is stored as `member_ids: list[UUID]`.

    This enables *tree-shaped* scripts to be compiled into a flat registry and later
    reconstructed.

    ## Representations

    - **tree-IR**: author-facing dicts with inline `members`.
    - **flat registry**: independent templates stored in a `TemplateRegistry`.

    `TemplateGroup.compile()` performs the tree-IR → flat registry conversion:

    - yields templates in **depth-first** order (children first)
    - records **direct** children for each group via `member_ids`

    `TemplateGroup.decompile()` performs the inverse projection:

    - emits the group payload as a script dict
    - recursively decompiles children into inline `members`

    Note: multiple tree-IR shapes can map to the same flat registry unless additional
    annotations are provided (e.g., kind-hints on member fields). v38 keeps the core
    mechanism minimal; higher layers may add richer script parsing.

    Example (tree-IR ⇄ flat registry round-trip):
        >>> script = [
        ...   { 'label': 'chapter-1',
        ...     'members': [
        ...       { 'label': 'scene-1.1',
        ...         'members': [
        ...           {'label': 'block-1.1.1'},
        ...           {'label': 'block-1.1.2'} ]},
        ...       { 'label': 'scene-1.2',
        ...         'members': [ {'label': 'block-1.2.1'} ] } ] } ]
        >>> tr = TemplateRegistry.compile(script)
        >>> len(tr)
        6
        >>> roundtrip = tr.decompile_all()
        >>> assert script == roundtrip
    """

    member_defaults: dict[str, Any] = Field(default_factory=dict)
    # capture things like default-kind for members is "Scene" or scope is "parent-path.*"
    # inject member defaults into members when structuring from payload, and exclude
    # matching values from members when they are unstructured as payloads.

    @model_validator(mode="before")
    @classmethod
    def _root_declaration(cls, data: Any) -> Any:
        # A group's content changes with its members, so it is always a
        # declaration; one built without a parent or registry is its own root.
        if isinstance(data, dict) and data.get("declared_in") is None:
            data = {**data, "declared_in": TEMPLATE_NS}
        return data

    def get_hashable_content(self):
        """A group's shape includes its members' shapes, in order."""
        return {
            **super().get_hashable_content(),
            "members": [member.content_hash() for member in self.members()],
        }

    def declare(self, kind: type[EntityTemplate] | None = None, **kwargs) -> EntityTemplate:
        """Construct a member declared in this group and register it with its final id.

        The id comes from :func:`allocate_declaration_uid`.
        """
        item = (kind or EntityTemplate)(declared_in=self.uid, **kwargs)
        item.__dict__["uid"] = allocate_declaration_uid(
            self.uid, item.get_label(), self.registry.members,
        )
        self.registry.add(item)
        self.add_member(item)
        return item

    @classmethod
    def compile(
        cls, data: UnstructuredData, _ctx=None, declared_in: UUID = TEMPLATE_NS,
        taken: set[UUID] | None = None,
    ) -> Iterator[EntityTemplate]:
        """Flatten a tree-ir payload into flat templates.

        This yields templates in *depth-first* order (children first), while still
        recording *direct* children for each group via `member_ids`.

        Implementation trick: use a nested generator that `return`s the uid of the
        direct root template for a payload subtree. Parent calls `child_id = yield from ...`.
        """

        taken = set() if taken is None else taken

        def _declared(templ: EntityTemplate, declared_in: UUID) -> EntityTemplate:
            templ.__dict__["uid"] = allocate_declaration_uid(declared_in, templ.get_label(), taken)
            taken.add(templ.uid)
            return templ

        def _flatten(subtree: UnstructuredData, declared_in: UUID) -> Iterator[EntityTemplate]:
            subtree = dict(subtree)
            members = subtree.pop('members', None)

            # If this node has members, it is a TemplateGroup.
            if members is not None:
                # IMPORTANT: `member_ids` belong to the TemplateGroup record (HierarchicalGroup),
                # not the payload. Payload stays "near-native". Members are declared in
                # the group, so the group's id comes first.
                group = _declared(cls.structure(
                    {'payload': subtree, 'declared_in': declared_in}, _ctx=_ctx,
                ), declared_in)
                for child in members or []:
                    child_id = yield from _flatten(child, group.uid)
                    group.member_ids.append(child_id)
                yield group
                return group.uid

            # Otherwise this node is a plain EntityTemplate.
            templ = _declared(EntityTemplate.structure(
                {'payload': subtree, 'declared_in': declared_in}, _ctx=_ctx,
            ), declared_in)
            yield templ
            return templ.uid

        # Delegate to the nested generator.
        yield from _flatten(data, declared_in)

    def decompile(self, generify: bool = True) -> UnstructuredData:
        """Decompile this group and recursively inline child member script entries."""
        data = super().decompile(generify=generify)
        data['members'] = []
        for member in self.members():
            data['members'].append(member.decompile(generify=generify))
        return data


class Snapshot(EntityTemplate):
    """Persistence convenience: a template that recreates an entity exactly.

    A `Snapshot` is **not** part of the authoring loop. It is a persistence helper that
    reuses the template/materialization machinery to recreate a live entity with the same
    identifier and state.

    - `materialize()` preserves uid and rejects updates.
    - `decompile()` is not typically meaningful for snapshots.

    Example:
        >>> e = Entity(label='abc')
        >>> s = Snapshot.from_entity(e)
        >>> ee = s.materialize()
        >>> e is not ee and e == ee  # preserves uid
        True
    """

    def get_hashable_content(self):
        """An exact copy's content includes the payload uid it recreates."""
        return self.payload.unstructure()

    def materialize(self, preserve_uid: bool = True, **updates) -> ET:
        """Materialize exact copy semantics; reject updates and uid replacement flags."""
        if updates:
            raise TypeError("Snapshot does not support updates")
        if not preserve_uid:
            raise TypeError("Snapshot does not support preserve_uid != True")
        return super().materialize(preserve_uid=True)
