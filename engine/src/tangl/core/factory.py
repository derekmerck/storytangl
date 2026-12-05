from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Iterator
from uuid import UUID

from pydantic import Field

from tangl.type_hints import Hash, Identifier

from .registry import HierarchicalGroup
from .singleton import Singleton
from .graph import Graph, GraphItem, Subgraph, Node, Edge, _ancestor_list, instance_uid
from .selector import Selector
from .behavior import BehaviorRegistry
from .template import TemplateRegistry, EntityTemplate, TemplateGroup
from .token import TokenCatalog


def _resolve_single_match[T](matches: list[T], description: str) -> T:
    if not matches:
        raise ValueError(f"{description} did not resolve")
    if len(matches) > 1:
        raise ValueError(f"{description} resolved ambiguously ({len(matches)} matches)")
    return matches[0]


def _attach_to_parent(parent: GraphItem, child: GraphItem) -> None:
    if isinstance(parent, (Subgraph, HierarchicalGroup)):
        parent.add_member(child)
        return
    raise TypeError(f"Parent {parent.__class__.__name__} does not support child membership")


class _TemplateIndex:
    """Per-materialization lookup cache for immutable template providers."""

    def __init__(self, templates: Iterable[EntityTemplate]) -> None:
        self.templates = list(templates)
        self.by_identifier: dict[Identifier, list[EntityTemplate]] = defaultdict(list)
        self.hash_by_uid: dict[UUID, Hash] = {}
        self.parent_by_child_uid: dict[UUID, TemplateGroup] = {}
        self.materialized_by_uid: dict[UUID, list[GraphItem]] = defaultdict(list)
        # Membership keys per identifier, so indexing is O(1) per insert. Many
        # templates share an identifier (a scene label, say), so the old linear
        # ``templ not in matches`` scan was quadratic, and each comparison ran
        # two full content hashes through ``eq_by_content``.
        self._index_keys: dict[Identifier, set[tuple[type, UUID]]] = defaultdict(set)

        for templ in self.templates:
            templ_hash = templ.content_hash()
            self.hash_by_uid[templ.uid] = templ_hash
            self._index_identifier(templ_hash, templ)
            for identifier in templ.get_identifiers():
                self._index_identifier(identifier, templ)

        for templ in self.templates:
            if isinstance(templ, TemplateGroup):
                for member_id in templ.member_ids:
                    self.parent_by_child_uid.setdefault(member_id, templ)

    def _index_identifier(self, identifier: Identifier, templ: EntityTemplate) -> None:
        # A template's uid is its identity: a declaration's place, or a
        # definition's content. Identical declarations stay distinct.
        key = (type(templ), templ.uid)
        seen = self._index_keys[identifier]
        if key not in seen:
            seen.add(key)
            self.by_identifier[identifier].append(templ)

    def template_hash(self, templ: EntityTemplate) -> Hash:
        templ_hash = self.hash_by_uid.get(templ.uid)
        if templ_hash is None:
            templ_hash = templ.content_hash()
            self.hash_by_uid[templ.uid] = templ_hash
            self._index_identifier(templ_hash, templ)
        return templ_hash

    def parent_template(self, templ: EntityTemplate) -> TemplateGroup | None:
        parent = self.parent_by_child_uid.get(templ.uid)
        if parent is not None:
            return parent

        registry = templ.registry
        if registry is None:
            return None
        parent = registry.find_one(Selector(has_kind=TemplateGroup, has_member=templ))
        if not isinstance(parent, TemplateGroup):
            return None
        self.parent_by_child_uid[templ.uid] = parent
        self.template_hash(parent)
        return parent

    def template_depth(self, templ: EntityTemplate) -> int:
        depth = 0
        seen: set[UUID] = set()
        parent = self.parent_template(templ)
        while parent is not None:
            if parent.uid in seen:
                raise ValueError(f"template hierarchy cycle at {parent.get_label()!r}")
            seen.add(parent.uid)
            depth += 1
            parent = self.parent_template(parent)
        return depth

    def graph_groups(self) -> list[TemplateGroup]:
        return sorted(
            (
                templ
                for templ in self.templates
                if isinstance(templ, TemplateGroup) and templ.has_payload_kind(GraphItem)
            ),
            key=self.template_depth,
        )

    def node_templates(self) -> Iterator[EntityTemplate]:
        return (
            templ
            for templ in self.templates
            if not isinstance(templ, TemplateGroup) and templ.has_kind(Node)
        )

    def edge_templates(self) -> Iterator[EntityTemplate]:
        return (templ for templ in self.templates if templ.has_kind(Edge))

    def remember_materialized(self, templ: EntityTemplate, item: GraphItem) -> None:
        self.materialized_by_uid[templ.uid].append(item)

    def parent_instances(self, templ: EntityTemplate, *, graph: Graph) -> list[GraphItem | None]:
        """Return each runtime instance ``templ`` is applied in; ``[None]`` at top level.

        A template with a receiver has none here: its receivers get one in play.
        """
        if templ.receiver is not None:
            return []
        parent = self.parent_template(templ)
        if parent is None or not parent.has_payload_kind(GraphItem):
            return [None]  # declared in the world: the graph is its instance
        return self.materialized_by_uid.get(parent.uid) or list(
            graph.find_all(Selector(templ_id=parent.uid))
        )

    def resolve_template(
        self,
        *,
        identifier: Identifier,
        kind: type[GraphItem],
        description: str,
    ) -> EntityTemplate:
        return _resolve_single_match(
            [
                templ
                for templ in self.by_identifier.get(identifier, [])
                if templ.has_kind(kind)
            ],
            description,
        )

    def resolve_materialized_node(
        self,
        *,
        templ: EntityTemplate,
        description: str,
    ) -> Node:
        return _resolve_single_match(
            [
                item
                for item in self.materialized_by_uid[templ.uid]
                if isinstance(item, Node)
            ],
            description,
        )


class GraphFactory(Singleton):
    """GraphFactory(label: str)

    Shape and behavior authority for a graph.

    Why
    ----
    ``GraphFactory`` centralizes the minimal core contract for eager topology
    materialization: create containers, create nodes, then wire edges against an
    already-resolved template bundle. It is a singleton by design so graphs can
    persist a factory reference by ``kind`` and ``label``, then recover the same
    behavior authority after structuring.

    This explicit graph/factory round-trip wrapper is the core analogue of the
    current ``StoryGraph.world`` persistence shim. It exists until core gains
    generic recursive handling for entity-shaped fields during structuring.

    Key Features
    ------------
    * Acts as the shape and behavior authority for a materialized graph.
    * Exposes deterministic eager materialization through
      :meth:`materialize_graph`.
    * Preserves authority identity across graph persistence through singleton
      structuring rules.

    API
    ---
    - :meth:`materialize_graph` expands already-resolved template topology.
    - :meth:`get_authorities` exposes bound behavior registries.
    - :meth:`get_entry_cursor` finds the shallowest entry-like graph item.

    Notes
    -----
    ``GraphFactory`` is not a resolver and not yet a story materializer
    replacement. Story-layer authorities may subclass it later; ``World`` is an
    expected future candidate.
    """

    dispatch: BehaviorRegistry = Field(default_factory=BehaviorRegistry)

    token_types: list[type[Singleton]] = Field(default_factory=list)
    template_types: list[type[GraphItem]] = Field(default_factory=list)
    graph_type: type[Graph] = Graph

    templates: TemplateRegistry = Field(default_factory=TemplateRegistry)
    default_entry_ref: str = "start"

    def get_authorities(self) -> list[BehaviorRegistry]:
        return [self.dispatch]

    def get_template_scope_groups(
        self,
        *,
        caller: GraphItem | None = None,
        graph: Graph | None = None,
    ) -> list[TemplateRegistry]:
        """Return the template registries authoritative for factory-built graphs."""
        _ = caller, graph
        return [self.templates]

    def get_entry_cursor(self, graph: Graph) -> GraphItem | None:
        s = Selector.chain_or(
            Selector(has_identifier=self.default_entry_ref),
            Selector(has_tags={self.default_entry_ref}),
        )
        return graph.find_one(s, sort_key=lambda x: len(_ancestor_list(x)))

    @property
    def _kind_map(self) -> dict[str, type[GraphItem]]:
        return {
            kind.__name__: kind for kind in (
                *self.template_types,
                *self.token_types,
                self.graph_type)
        }

    def _dereference_kind(self, data: dict, **kwargs):
        if 'kind' in data and data['kind'] in self._kind_map:
            data['kind'] = self._kind_map.get(data['kind'])

    def _provide_templates(self, **kwargs) -> list[TemplateRegistry]:
        return [self.templates]

    def _provide_token_catalogs(self, **kwargs) -> list[TokenCatalog]:
        return [TokenCatalog(wst=cls) for cls in self.token_types]

    def get_token_catalogs(
        self,
        *,
        caller: GraphItem | None = None,
        requirement: object | None = None,
        graph: Graph | None = None,
    ) -> list[TokenCatalog]:
        """Return the bounded token catalogs authoritative for this factory."""
        _ = caller, requirement, graph
        return self._provide_token_catalogs()

    def resolve_token_definition(
        self,
        wrapped_cls: type[Singleton],
        token_from: str,
        *,
        graph: Graph | None = None,
    ) -> Singleton | None:
        """Resolve one token definition from this factory's bounded catalogs."""
        matches: list[Singleton] = []
        catalogs = [
            catalog
            for catalog in self.get_token_catalogs(graph=graph)
            if catalog.has_kind(wrapped_cls)
        ]
        if not catalogs:
            return None
        for catalog in catalogs:
            for definition in catalog.find_all(Selector(has_identifier=token_from)):
                if isinstance(definition, wrapped_cls) and all(
                    definition is not match for match in matches
                ):
                    matches.append(definition)
        if not matches:
            raise LookupError(
                f"No {wrapped_cls.__name__} definition found for token ref {token_from!r}."
            )
        if len(matches) > 1:
            raise ValueError(
                f"Token ref {token_from!r} resolved ambiguously across "
                f"{len(matches)} authoritative catalog definitions."
            )
        return matches[0]

    def _resolve_edge_ref(self, edge: Edge, field_name: str) -> object:
        if not hasattr(edge, field_name):
            raise TypeError(
                f"Edge {edge.__class__.__name__} must define {field_name} "
                "for GraphFactory materialization"
            )
        value = getattr(edge, field_name)
        if value in (None, ""):
            raise ValueError(f"Edge {edge.get_label()!r} is missing {field_name}")
        return value

    def _resolve_predecessor(
        self,
        *,
        edge: Edge,
        template_index: _TemplateIndex,
    ) -> Node:
        predecessor_ref = self._resolve_edge_ref(edge, "predecessor_ref")
        ref_templ = template_index.resolve_template(
            identifier=predecessor_ref,
            kind=Node,
            description=(
                f"predecessor template {predecessor_ref!r} "
                f"for edge {edge.get_label()!r}"
            ),
        )
        return template_index.resolve_materialized_node(
            templ=ref_templ,
            description=f"materialized predecessor for edge {edge.get_label()!r}",
        )

    def _resolve_successor(
        self,
        *,
        edge: Edge,
        predecessor: Node,
        graph: Graph,
    ) -> Node:
        successor_ref = self._resolve_edge_ref(edge, "successor_ref")
        selector = Selector.chain_or(
            Selector(has_identifier=successor_ref),
            Selector(has_path=successor_ref),
        )
        candidates = list(graph.find_nodes(selector))
        if not candidates:
            raise ValueError(
                f"successor {successor_ref!r} for edge {edge.get_label()!r} did not resolve"
            )

        ranked = sorted(candidates, key=lambda node: graph.path_dist(predecessor, node))
        if len(ranked) > 1:
            best = graph.path_dist(predecessor, ranked[0])
            next_best = graph.path_dist(predecessor, ranked[1])
            if best == next_best:
                raise ValueError(
                    f"successor {successor_ref!r} for edge {edge.get_label()!r} "
                    "resolved ambiguously"
                )
        return ranked[0]

    def materialize_graph(
        self,
        graph: Graph | None = None,
        *,
        template_groups: Iterable[object] | None = None,
        **kwargs,
    ) -> Graph:
        """Materialize a graph from already-resolved template topology.

        Assumptions
        -----------
        - all template payloads already have the correct concrete kind;
        - container membership is already encoded in the template hierarchy;
        - edge refs are already canonicalized for deterministic lookup;
        - any ``template_groups`` override provides ``find_all`` / ``find_one``
          over an already-resolved template subset;
        - this method does not infer scope, compile policy, or token provision.
        """
        if graph is None:
            graph = self.graph_type(**kwargs)
        graph.bind_factory(self)

        templ_regs = (
            list(template_groups)
            if template_groups is not None
            else self._provide_templates()
        )
        template_indexes = [
            (templs, _TemplateIndex(templs.find_all()))
            for templs in templ_regs
        ]

        for _templs, template_index in template_indexes:
            for templ in template_index.graph_groups():
                for parent in template_index.parent_instances(templ, graph=graph):
                    uid = instance_uid((parent or graph).uid, templ.uid)
                    if uid in graph:
                        template_index.remember_materialized(templ, graph.get(uid))
                        continue
                    group: GraphItem = templ.materialize(uid=uid)
                    graph.add(group)
                    template_index.remember_materialized(templ, group)
                    if parent:
                        _attach_to_parent(parent, group)

        for _templs, template_index in template_indexes:
            for templ in template_index.node_templates():
                for parent in template_index.parent_instances(templ, graph=graph):
                    uid = instance_uid((parent or graph).uid, templ.uid)
                    if uid in graph:
                        template_index.remember_materialized(templ, graph.get(uid))
                        continue
                    node: Node = templ.materialize(uid=uid)
                    graph.add(node)
                    template_index.remember_materialized(templ, node)
                    if parent:
                        _attach_to_parent(parent, node)

        for templs, template_index in template_indexes:
            for templ in template_index.edge_templates():
                edge: Edge = templ.materialize()
                predecessor = self._resolve_predecessor(
                    edge=edge,
                    template_index=template_index,
                )
                successor = self._resolve_successor(
                    edge=edge,
                    predecessor=predecessor,
                    graph=graph,
                )

                graph.add(edge)
                edge.set_predecessor(predecessor)
                edge.set_successor(successor)

        return graph
