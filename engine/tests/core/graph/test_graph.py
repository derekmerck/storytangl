"""Contract tests for ``tangl.core.graph``."""

from __future__ import annotations

import copy
import pickle
from collections.abc import Callable

import pytest

from tangl.core.graph import Edge, Graph, GraphItem, HierarchicalNode, Node, Subgraph
from tangl.core.ctx import Ctx
from tangl.core.selector import Selector
from tangl.core.singleton import Singleton
from tangl.persistence.serializers import JsonSerializationHandler


class SubclassNode(Node):
    pass


class WeightedEdge(Edge):
    weight: float = 1.0


class SubclassSubgraph(Subgraph):
    pass


class FactorySingleton(Singleton):
    pass


class TestGraphCreationAndFind:
    def test_add_node_and_edge(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        edge = graph.add_edge(a, b, label="ab")
        assert isinstance(a, Node)
        assert edge.predecessor is a and edge.successor is b

    def test_add_node_custom_kind(self) -> None:
        graph = Graph()
        node = graph.add_node(kind=SubclassNode, label="x")
        assert isinstance(node, SubclassNode)

    def test_add_edge_custom_kind(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        edge = graph.add_edge(a, b, kind=WeightedEdge, weight=2.5)
        assert isinstance(edge, WeightedEdge)
        assert edge.weight == 2.5

    def test_add_edge_dangling_endpoints(self) -> None:
        graph = Graph()
        b = graph.add_node(label="b")
        edge = graph.add_edge(None, b)
        assert edge.predecessor is None
        assert edge.successor is b

    def test_add_subgraph_with_members(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        sg = graph.add_subgraph(members=[a, b], label="sg")
        assert list(sg.members()) == [a, b]

    def test_find_typed_helpers(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        e = graph.add_edge(a, b)
        s = graph.add_subgraph(label="s")
        assert graph.nodes == [a, b]
        assert graph.edges == [e]
        assert graph.subgraphs == [s]
        assert graph.find_node(Selector(label="a")) is a
        assert graph.find_edge(Selector(predecessor=a)) is e
        assert graph.find_subgraph(Selector(label="s")) is s

    def test_find_edge_rejects_non_selector_lookup_input(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        graph.add_edge(a, b)
        with pytest.raises(TypeError, match="Selector"):
            graph.find_edge({"predecessor": a, "successor": b})


class TestEdgeAndNode:
    def test_add_edge_from_direction(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        edge = a.add_edge_from(b)
        assert edge.predecessor is b
        assert edge.successor is a

    def test_node_edge_navigation(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        c = graph.add_node(label="c")
        ab = graph.add_edge(a, b)
        cb = graph.add_edge(c, b)
        assert set(x.uid for x in b.edges_in()) == {ab.uid, cb.uid}
        assert list(a.edges_out()) == [ab]
        assert set(x.uid for x in b.predecessors()) == {a.uid, c.uid}

    def test_endpoint_navigation_preserves_order_loops_and_selectors(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        c = graph.add_node(label="c")
        ab_first = graph.add_edge(a, b, label="ab-first")
        cb = graph.add_edge(c, b, label="cb")
        loop = graph.add_edge(a, a, label="loop")
        ab_second = graph.add_edge(a, b, label="ab-second")

        assert list(a.edges_out()) == [ab_first, loop, ab_second]
        assert list(b.edges_in()) == [ab_first, cb, ab_second]
        assert list(a.edges_out(Selector(successor=b))) == [ab_first, ab_second]

    def test_endpoint_properties_route_uuid_and_none_through_helpers(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        c = graph.add_node(label="c")
        edge = graph.add_edge(a, b)

        edge.predecessor = c.uid
        edge.successor = None

        assert list(a.edges_out()) == []
        assert list(c.edges_out()) == [edge]
        assert list(b.edges_in()) == []
        assert edge.successor is None

    def test_endpoint_lookup_excludes_unrelated_graph_members(self) -> None:
        graph = Graph()
        hub = graph.add_node(label="hub")
        destination = graph.add_node(label="destination")
        chosen = graph.add_edge(hub, destination)
        for index in range(32):
            source = graph.add_node(label=f"source-{index}")
            target = graph.add_node(label=f"target-{index}")
            graph.add_edge(source, target)

        visited = []
        selector = Selector(predicate=lambda edge: visited.append(edge.uid) or True)
        assert list(hub.edges_out(selector)) == [chosen]
        assert visited == [chosen.uid]

    def test_endpoint_index_tracks_overwrite_remove_and_clear(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        c = graph.add_node(label="c")
        edge = graph.add_edge(a, b)
        replacement = Edge(uid=edge.uid, predecessor_id=c.uid, successor_id=b.uid)

        graph.add(replacement)
        assert list(a.edges_out()) == []
        assert list(c.edges_out()) == [replacement]
        graph.remove(replacement.uid)
        assert list(c.edges_out()) == []
        graph.add_edge(a, b)
        graph.clear()
        assert list(a.edges_out()) == []

    def test_endpoint_index_preserves_graph_order_after_rebuild_and_mutation(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        first = graph.add_edge(a, b, label="first")
        restored = pickle.loads(pickle.dumps(graph))
        restored_a = restored.find_node(Selector(label="a"))
        restored_b = restored.find_node(Selector(label="b"))
        second = restored.add_edge(restored_a, restored_b, label="second")

        assert list(restored_a.edges_out()) == [
            restored.find_edge(Selector(label="first")),
            second,
        ]
        restored.remove(second.uid)
        third = restored.add_edge(restored_a, restored_b, label="third")
        assert list(restored_a.edges_out()) == [restored.find_edge(Selector(label="first")), third]

    def test_stale_replaced_edge_cannot_rewrite_endpoint_index(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        original = graph.add_edge(a, b)
        replacement = Edge(uid=original.uid, predecessor_id=a.uid, successor_id=b.uid)
        graph.add(replacement)

        original.set_predecessor(b)
        original.set_successor(a)

        assert list(a.edges_out()) == [replacement]
        assert list(b.edges_in()) == [replacement]

    def test_remove_earlier_edge_then_append_and_rewire_preserves_order(self) -> None:
        graph = Graph()
        a = graph.add_node()
        b = graph.add_node()
        first = graph.add_edge(a, b)
        second = graph.add_edge(a, b)
        graph.remove(first.uid)
        third = graph.add_edge(a, b)
        second.set_predecessor(a)
        indexed = list(a.edges_out())
        scanned = list(graph.find_edges(Selector(predecessor=a)))
        assert [id(edge) for edge in indexed] == [id(second), id(third)]
        assert [id(edge) for edge in indexed] == [id(edge) for edge in scanned]

    @pytest.mark.parametrize("make_copy", [copy.copy, lambda graph: graph.model_copy()])
    def test_shallow_copy_tracks_shared_edge_mutation(
        self, make_copy: Callable[[Graph], Graph],
    ) -> None:
        graph = Graph()
        a = graph.add_node()
        b = graph.add_node()
        edge = graph.add_edge(a, b)
        clone = make_copy(graph)
        edge.set_predecessor(b)
        assert list(clone.find_edges_from(a)) == []
        assert list(clone.find_edges_from(b)) == [edge]
        graph.clear()
        assert list(clone.find_edges_from(b)) == []

    def test_context_add_maintains_index_without_rebuild(self, monkeypatch) -> None:
        graph = Graph()
        a = graph.add_node()
        b = graph.add_node()
        rebuilds = []
        monkeypatch.setattr(Graph, "_rebuild_endpoint_index", lambda self: rebuilds.append(self))
        edges = [Edge(predecessor_id=a.uid, successor_id=b.uid) for _ in range(20)]
        for edge in edges:
            graph.add(edge, _ctx=Ctx())
        assert rebuilds == []
        assert [id(edge) for edge in a.edges_out()] == [id(edge) for edge in edges]

    def test_deep_copy_owns_members_and_supports_navigation_and_new_edges(self) -> None:
        graph = Graph()
        a = graph.add_node()
        b = graph.add_node()
        edge = graph.add_edge(a, b)
        for clone in (copy.deepcopy(graph), graph.model_copy(deep=True)):
            clone_a = clone.members[a.uid]
            clone_b = clone.members[b.uid]
            assert clone_a.graph is clone
            assert list(clone_a.edges_out()) == [clone.members[edge.uid]]
            clone.add_edge(clone_a, clone_b)
            assert len(list(clone_a.edges_out())) == 2

    def test_remove_edge_helpers(self) -> None:
        graph = Graph()
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        a.add_edge_to(b)
        assert graph.find_edge(Selector(predecessor=a, successor=b)) is not None
        a.remove_edge_to(b)
        assert graph.find_edge(Selector(predecessor=a, successor=b)) is None

    def test_edge_repr_dangling(self) -> None:
        graph = Graph()
        edge = Edge(registry=graph)
        assert "anon->anon" in repr(edge)


class TestGraphItemHierarchyAndSerialization:
    def test_graph_item_alias(self) -> None:
        graph = Graph()
        node = Node(label="n")
        graph.add(node)
        assert isinstance(node, GraphItem)
        assert node.graph is graph

    def test_subgraph_membership_does_not_set_parent(self) -> None:
        graph = Graph()
        group = graph.add_subgraph(label="group")
        node = graph.add_node(label="node")

        group.add_member(node)
        assert node.parent is None

        group.remove_member(node)
        assert node.parent is None

    def test_hierarchical_node_reparenting(self) -> None:
        graph = Graph()
        root = HierarchicalNode(label="root", registry=graph)
        left = HierarchicalNode(label="left", registry=graph)
        right = HierarchicalNode(label="right", registry=graph)
        root.add_child(left)
        assert left.path == "root.left"
        right.add_child(left)
        assert left.parent is right
        assert left.path == "right.left"

    def test_graph_roundtrip_preserves_topology(self) -> None:
        graph = Graph(label="g")
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        e = graph.add_edge(a, b, label="ab")
        sg = graph.add_subgraph(label="s", members=[a])

        restored = Graph.structure(graph.unstructure())
        restored_edge = restored.find_edge(Selector(label="ab"))
        restored_subgraph = restored.find_subgraph(Selector(label="s"))

        assert restored.label == "g"
        assert restored_edge.predecessor.get_label() == "a"
        assert restored_edge.successor.get_label() == "b"
        assert len(list(restored_subgraph.members())) == 1
        assert restored == graph

    def test_graph_pickle_roundtrip(self) -> None:
        graph = Graph(label="g")
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        graph.add_edge(a, b)
        restored = pickle.loads(pickle.dumps(graph))
        assert restored == graph

    def test_graph_copies_rebuild_endpoint_indexes(self) -> None:
        graph = Graph(label="g")
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        graph.add_edge(a, b)

        copies = [
            copy.copy(graph),
            copy.deepcopy(graph),
            graph.model_copy(),
            graph.model_copy(deep=True),
            pickle.loads(pickle.dumps(graph)),
        ]
        for clone in copies:
            clone_a = clone.find_node(Selector(label="a"))
            assert len(list(clone.find_edges_from(clone_a))) == 1

    def test_graph_roundtrip_restores_factory_from_json_serialization(self) -> None:
        FactorySingleton.clear_instances()
        factory = FactorySingleton(label="factory")
        graph = Graph(label="g")
        graph.bind_factory(factory)

        payload = JsonSerializationHandler.deserialize(
            JsonSerializationHandler.serialize(graph.unstructure())
        )
        restored = Graph.structure(payload)

        assert restored.factory is factory

        FactorySingleton.clear_instances()

    def test_graph_roundtrip_raises_when_factory_singleton_is_unavailable(self) -> None:
        FactorySingleton.clear_instances()
        factory = FactorySingleton(label="factory")
        graph = Graph(label="g")
        graph.bind_factory(factory)
        payload = graph.unstructure()

        FactorySingleton.clear_instances()

        with pytest.raises(LookupError, match="Persisted graph factory reference could not be resolved"):
            Graph.structure(payload)

    def test_add_edge_validates_linkable(self) -> None:
        graph = Graph()
        other = Graph()
        a = graph.add_node(label="a")
        b = other.add_node(label="b")
        with pytest.raises(ValueError):
            graph.add_edge(a, b)


class TestGraphValueHashContracts:
    def test_value_hash_is_stable_for_unchanged_graph(self) -> None:
        graph = Graph(label="g")
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        graph.add_edge(a, b, label="ab")

        first = graph.value_hash()
        second = graph.value_hash()
        assert first == second

    def test_value_hash_changes_for_graph_membership_mutations(self) -> None:
        graph = Graph(label="g")
        baseline = graph.value_hash()

        node = graph.add_node(label="a")
        after_add = graph.value_hash()
        assert after_add != baseline

        graph.remove(node.uid)
        after_remove = graph.value_hash()
        assert after_remove != after_add
        assert after_remove == baseline

    def test_value_hash_changes_when_member_data_changes(self) -> None:
        graph = Graph(label="g")
        node = graph.add_node(label="a")
        before = graph.value_hash()
        node.label = "renamed"
        after = graph.value_hash()
        assert after != before

    def test_value_hash_preserved_through_unstructure_structure_roundtrip(self) -> None:
        graph = Graph(label="g")
        a = graph.add_node(label="a")
        b = graph.add_node(label="b")
        graph.add_edge(a, b, label="ab")

        restored = Graph.structure(graph.unstructure())
        assert restored.value_hash() == graph.value_hash()


def test_move_edges_to_end_reorders_endpoint_queries_and_survives_restore() -> None:
    graph = Graph()
    a, b = graph.add_node(label="a"), graph.add_node(label="b")
    first, second, third = (graph.add_edge(a, b, label=label) for label in ("1", "2", "3"))
    graph.move_edges_to_end([second, first])
    assert [edge.label for edge in a.edges_out()] == ["3", "2", "1"]
    restored = Graph.structure(graph.unstructure())
    restored_a = restored.find_one(Selector(label="a"))
    assert [edge.label for edge in restored_a.edges_out()] == ["3", "2", "1"]
    with pytest.raises(ValueError):
        graph.move_edges_to_end([Edge(predecessor_id=a.uid, successor_id=b.uid)])
