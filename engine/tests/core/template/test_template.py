"""Contract tests for ``tangl.core.template``."""

from __future__ import annotations

from typing import Iterator
from uuid import uuid4

import pytest
from pydantic import ValidationError

from tangl.core.dispatch import on_create
from tangl.core.entity import Entity
from tangl.core.selector import Selector
from tangl.core.template import (
    MAX_SCOPE_BRACE_EXPANSIONS,
    EntityTemplate,
    Snapshot,
    TemplateGroup,
    TemplateRegistry,
    template_uid,
)

from ..conftest import Block, Scene, SpecialScene


class TestEntityTemplateCreation:
    def test_from_entity(self) -> None:
        entity = Scene(label="scene-a", location="forest")
        templ = EntityTemplate.from_entity(entity)
        assert templ.payload.label == "scene-a"

    def test_from_entity_payload_is_copy(self) -> None:
        entity = Scene(label="scene-a")
        templ = EntityTemplate.from_entity(entity)
        assert templ.payload is not entity

    def test_from_data_with_default_kind(self) -> None:
        templ = EntityTemplate.from_data({"label": "scene-a"}, default_kind=Scene)
        assert isinstance(templ.payload, Scene)

    def test_from_data_without_kind_defaults_to_entity(self) -> None:
        templ = EntityTemplate.from_data({"label": "plain"})
        assert isinstance(templ.payload, Entity)

    def test_from_data_does_not_mutate_input(self) -> None:
        payload = {"label": "scene-a"}
        EntityTemplate.from_data(payload, default_kind=Scene)
        assert payload == {"label": "scene-a"}

    def test_payload_field_excluded_from_model_dump(self) -> None:
        templ = EntityTemplate.from_data({"label": "scene-a"}, default_kind=Scene)
        assert "payload" not in templ.model_dump()

    def test_get_label_from_template(self) -> None:
        templ = EntityTemplate(label="templ", payload=Scene(label="scene-a"))
        assert templ.get_label() == "templ"

    def test_get_label_fallback_to_payload(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.get_label() == "from-scene-a"

    def test_admission_scope_defaults_to_none(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.admission_scope is None


class TestEntityTemplateMatching:
    def test_has_kind_matches_template_type(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.has_kind(EntityTemplate)

    def test_has_kind_matches_payload_type(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.has_kind(Scene)

    def test_has_kind_rejects_wrong_type(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert not templ.has_kind(Block)

    def test_has_template_kind(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.has_template_kind(EntityTemplate)

    def test_has_payload_kind(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.has_payload_kind(Scene)

    def test_has_tags_union(self) -> None:
        templ = EntityTemplate(tags={"templ"}, payload=Scene(label="scene-a", tags={"scene"}))
        assert templ.has_tags("templ", "scene")

    def test_has_tags_single_set_arg(self) -> None:
        templ = EntityTemplate(tags={"templ"}, payload=Scene(label="scene-a", tags={"scene"}))
        assert templ.has_tags({"templ", "scene"})

    def test_get_identifiers_union(self) -> None:
        templ = EntityTemplate(label="templ", payload=Scene(label="scene-a"))
        ids = templ.get_identifiers()
        assert "templ" in ids and "scene-a" in ids

    def test_admitted_to_matches_scope_prefix(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"), admission_scope="castle.*")
        assert templ.admitted_to("castle.guard")
        assert not templ.admitted_to("village.square")

    def test_admitted_to_non_wildcard_scope_requires_leaf_segment(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"), admission_scope="a.b")
        assert templ.admitted_to("a.b") is False
        assert templ.admitted_to("a.b.c") is True

    def test_admitted_to_rejects_over_expansive_brace_scope(self) -> None:
        depth = 1
        while (1 << depth) <= MAX_SCOPE_BRACE_EXPANSIONS:
            depth += 1

        templ = EntityTemplate(
            payload=Scene(label="scene-a"),
            admission_scope=("{a,b}" * depth) + ".*",
        )
        assert templ.admitted_to(("a" * depth) + ".guard") is False

    def test_selector_can_filter_with_admitted_to(self) -> None:
        reg = TemplateRegistry()
        castle = EntityTemplate(
            label="castle.scene",
            payload=Scene(label="scene-a"),
            admission_scope="castle.*",
        )
        village = EntityTemplate(
            label="village.scene",
            payload=Scene(label="scene-b"),
            admission_scope="village.*",
        )
        reg.add(castle)
        reg.add(village)

        matches = list(reg.find_all(Selector(admitted_to="castle.guard")))
        assert matches == [castle]

    def test_selector_finds_by_payload_kind(self) -> None:
        reg = TemplateRegistry()
        scene = EntityTemplate(payload=Scene(label="scene-a"))
        block = EntityTemplate(payload=Block(label="block-a"))
        reg.add(scene)
        reg.add(block)
        assert list(reg.find_all(Selector(has_payload_kind=Scene))) == [scene]


class TestEntityTemplateMaterialize:
    def test_materialize_creates_entity(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        ent = templ.materialize()
        assert isinstance(ent, Scene)

    def test_materialize_fresh_uid(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.materialize().uid != templ.payload.uid

    def test_materialize_preserves_uid(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.materialize(preserve_uid=True).uid == templ.payload.uid

    def test_materialize_stamps_templ_hash_when_uid_is_fresh(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        ent = templ.materialize()
        assert ent.templ_hash == templ.content_hash()

    def test_materialize_preserve_uid_does_not_add_fresh_templ_hash(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        ent = templ.materialize(preserve_uid=True)
        assert ent.templ_hash is None

    def test_materialize_with_updates(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        ent = templ.materialize(label="scene-b")
        assert ent.label == "scene-b"

    def test_materialize_kind_narrowing(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        ent = templ.materialize(kind=SpecialScene, difficulty=5)
        assert isinstance(ent, SpecialScene)
        assert ent.difficulty == 5

    def test_materialize_kind_widening_raises(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        with pytest.raises(TypeError, match="must be a subclass"):
            templ.materialize(kind=Block)

    def test_materialize_does_not_mutate_payload(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        _ = templ.materialize(label="scene-b")
        assert templ.payload.label == "scene-a"


class TestEntityTemplateCompileDecompileSerialization:
    def test_compile_from_dict(self) -> None:
        templ = EntityTemplate.compile({"label": "scene-a", "kind": Scene})
        assert isinstance(templ.payload, Scene)

    def test_compile_forwards_ctx_to_payload_create_hooks(self, null_ctx) -> None:
        on_create(func=lambda *, data, **_: {"label": "mutated"})

        templ = EntityTemplate.compile({"label": "scene-a", "kind": Scene}, _ctx=null_ctx)

        assert templ.payload.label == "mutated"

    def test_decompile_strips_uid_and_seq(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        data = templ.decompile()
        assert "uid" not in data and "seq" not in data

    def test_decompile_strips_redundant_entity_kind(self) -> None:
        templ = EntityTemplate(payload=Entity(label="plain"))
        assert "kind" not in templ.decompile()

    def test_decompile_preserves_specific_kind(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert templ.decompile()["kind"] is Scene

    def test_unstructure_structure_roundtrip(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a", location="cave"))
        restored = EntityTemplate.structure(templ.unstructure())
        assert restored == templ

    def test_content_hash_from_generic_payload(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        payload = templ.payload.unstructure()
        payload.pop("uid")
        assert templ.get_hashable_content()["payload"] == payload
        assert templ.get_hashable_content()["admission_scope"] is None

    def test_uid_is_content_id(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        twin = EntityTemplate(payload=Scene(label="scene-a"))
        named = EntityTemplate(label="castle.scene-a", payload=Scene(label="scene-a"))
        assert templ.payload.uid != twin.payload.uid
        assert templ.uid == twin.uid == template_uid(templ.content_hash())
        assert named.uid == templ.uid  # a definition's name is not its shape

    def test_uid_cannot_be_supplied(self) -> None:
        templ = EntityTemplate(payload=Scene(label="scene-a"))
        assert EntityTemplate.structure(templ.unstructure()).uid == templ.uid
        with pytest.raises(ValueError, match="content id"):
            EntityTemplate(uid=uuid4(), payload=Scene(label="scene-a"))

    def test_content_hash_includes_admission_scope(self) -> None:
        plain = EntityTemplate(payload=Scene(label="scene-a"), admission_scope=None)
        scoped = EntityTemplate(payload=Scene(label="scene-a"), admission_scope="castle.*")
        assert plain.content_hash() != scoped.content_hash()


class TestSnapshot:
    def test_materialize_preserves_uid(self) -> None:
        entity = Scene(label="scene-a")
        snap = Snapshot.from_entity(entity)
        copy = snap.materialize()
        assert copy.uid == entity.uid

    def test_materialize_rejects_updates(self) -> None:
        snap = Snapshot.from_entity(Scene(label="scene-a"))
        with pytest.raises(TypeError):
            snap.materialize(label="scene-b")

    def test_materialize_rejects_preserve_uid_false(self) -> None:
        snap = Snapshot.from_entity(Scene(label="scene-a"))
        with pytest.raises(TypeError):
            snap.materialize(preserve_uid=False)


class TestTemplateGroupAndRegistry:
    def test_template_group_compile_yields_depth_first(self) -> None:
        script = {
            "label": "chapter",
            "members": [
                {"label": "scene-1", "members": [{"label": "block-1"}]},
                {"label": "scene-2"},
            ],
        }
        items = list(TemplateGroup.compile(script))
        labels = [item.payload.label for item in items]
        assert labels == ["block-1", "scene-1", "scene-2", "chapter"]

    def test_template_group_decompile_roundtrip(self) -> None:
        script = [
            {
                "label": "chapter-1",
                "members": [
                    {"label": "scene-1.1", "members": [{"label": "block-1.1.1"}]},
                    {"label": "scene-1.2"},
                ],
            }
        ]
        reg = TemplateRegistry.compile(script)
        assert reg.decompile_all() == script

    def test_template_registry_materialize_one(self) -> None:
        reg = TemplateRegistry()
        reg.add(EntityTemplate.from_data({"label": "scene-a", "kind": Scene}))
        assert isinstance(reg.materialize_one(Selector(has_payload_kind=Scene)), Scene)

    def test_template_registry_materialize_one_not_found(self) -> None:
        reg = TemplateRegistry()
        assert reg.materialize_one(Selector(label="missing")) is None

    def test_template_registry_materialize_all(self) -> None:
        reg = TemplateRegistry()
        reg.add(EntityTemplate.from_data({"label": "a", "kind": Scene}))
        reg.add(EntityTemplate.from_data({"label": "b", "kind": Block}))
        mats = list(reg.materialize_all())
        assert len(mats) == 2

    def test_template_registry_compile_mixed_groups_and_leaves(self) -> None:
        script = [
            {"label": "group", "members": [{"label": "leaf"}]},
            {"label": "plain-leaf"},
        ]
        reg = TemplateRegistry.compile(script)
        assert isinstance(reg, TemplateRegistry)
        assert len(reg) == 3

    def test_template_registry_decompile_all_returns_top_level_groups(self) -> None:
        script = [{"label": "group", "members": [{"label": "leaf"}]}]
        reg = TemplateRegistry.compile(script)
        assert reg.decompile_all() == script

    def test_template_group_member_defaults_field(self) -> None:
        grp = TemplateGroup(payload=Scene(label="group"), member_defaults={"kind": Scene})
        assert grp.member_defaults == {"kind": Scene}


class TestDeclarationAndDefinitionIds:
    """Hierarchy members are declarations (placed); everything else is a definition."""

    @staticmethod
    def _rooms(left_child: str, right_child: str) -> list[dict]:
        return [
            {"label": "left", "members": [
                {"label": "room", "members": [{"label": left_child}]}]},
            {"label": "right", "members": [
                {"label": "room", "members": [{"label": right_child}]}]},
        ]

    def test_groups_with_different_children_both_survive(self) -> None:
        script = self._rooms("left-only", "right-only")
        registry = TemplateRegistry.compile(script)
        rooms = [t for t in registry.values() if t.payload.label == "room"]
        assert len(rooms) == 2
        assert rooms[0].content_hash() != rooms[1].content_hash()
        assert registry.decompile_all() == script

    def test_identical_declarations_both_survive_under_their_own_parents(self) -> None:
        script = self._rooms("bed", "bed")
        registry = TemplateRegistry.compile(script)
        rooms = [t for t in registry.values() if t.payload.label == "room"]
        assert len(rooms) == 2 and rooms[0].uid != rooms[1].uid
        assert rooms[0].content_hash() == rooms[1].content_hash()
        assert {room.parent.payload.label for room in rooms} == {"left", "right"}
        assert registry.decompile_all() == script
        recompiled = TemplateRegistry.compile(script)
        assert set(recompiled.keys()) == set(registry.keys())

    def test_declare_registers_members_with_their_final_ids(self) -> None:
        registry = TemplateRegistry()
        left = TemplateGroup(label="left", payload=Scene(label="left"), registry=registry)
        right = TemplateGroup(label="right", payload=Scene(label="right"), registry=registry)
        registered = []
        real_add = TemplateRegistry.add

        def watched(self, value, _ctx=None):
            registered.append(value.uid)
            real_add(self, value, _ctx=_ctx)

        rooms = []
        TemplateRegistry.add = watched
        try:
            for parent in (left, right):
                room = parent.declare(TemplateGroup, label="room", payload=Scene(label="room"))
                room.declare(label="bed", payload=Block(label="bed"))
                rooms.append(room)
        finally:
            TemplateRegistry.add = real_add
        assert len(registry) == 6 and set(registered) <= set(registry.keys())
        assert rooms[0].uid != rooms[1].uid
        assert [room.parent for room in rooms] == [left, right]
        assert all(registry.get(room.member_ids[0]).declared_in == room.uid for room in rooms)
        restored = TemplateRegistry.structure(registry.unstructure())
        assert set(restored.keys()) == set(registry.keys())

    def test_revising_a_repeated_declaration_keeps_its_occurrence(self) -> None:
        registry = TemplateRegistry.compile([
            {"label": "house", "members": [{"label": "room"}, {"label": "room"}]},
        ])
        house = next(t for t in registry.values() if t.payload.label == "house")
        first, second = house.members()
        assert first.uid != second.uid
        registry.add(second.revise(tags={"edited"}))
        assert [t.uid for t in house.members()] == [first.uid, second.uid]
        assert registry.get(first.uid) is first
        assert registry.get(second.uid).payload.tags == {"edited"}

    def test_names_registered_for_one_definition_stay_two_declarations(self) -> None:
        registry = TemplateRegistry(label="shared")
        left = EntityTemplate(label="left", payload=Block(label="room"), registry=registry)
        right = EntityTemplate(label="right", payload=Block(label="room"), registry=registry)
        assert registry.find_one(Selector(label="left")) is left
        assert registry.find_one(Selector(label="right")) is right
        assert left.content_hash() == right.content_hash()  # one definition
        assert left.uid != right.uid  # two declarations

    def test_registry_refuses_to_lose_a_differently_named_template(self) -> None:
        registry = TemplateRegistry()
        left = EntityTemplate(label="left", payload=Block(label="room"))
        right = EntityTemplate(label="right", payload=Block(label="room"))
        registry.add(left)
        with pytest.raises(ValueError, match="would lose"):
            registry.add(right)
        assert registry.get(left.uid) is left

    def test_definition_is_replaced_not_mutated(self) -> None:
        template = EntityTemplate(payload=Block(label="room", content="Before"))
        before = template.uid
        revised = template.revise(content="After")
        assert template.payload.content == "Before" and template.uid == before
        assert revised.uid == template_uid(revised.content_hash()) != before
        assert EntityTemplate.structure(revised.unstructure()).uid == revised.uid
        assert revised.materialize().content == "After"

        template.payload.content = "Mutated"  # unsupported: the id no longer matches
        assert template_uid(template.content_hash()) != template.uid
        with pytest.raises(ValueError, match="content id"):
            EntityTemplate.structure(template.unstructure())

    def test_declaration_revision_keeps_its_place(self) -> None:
        registry = TemplateRegistry()
        root = TemplateGroup(label="root", payload=Scene(label="root"), registry=registry)
        room = EntityTemplate(label="room", payload=Block(label="room"), registry=registry)
        root.add_child(room)
        revised = room.revise(content="After")
        assert revised.uid == room.uid and revised.content_hash() != room.content_hash()

    def test_ids_never_cycle(self) -> None:
        """Hashes derive upward and declaration ids downward, so a child edit stays local."""
        registry = TemplateRegistry.compile([
            {"label": "house", "members": [
                {"label": "room"},
                {"label": "hall"},
                {"label": "wing", "members": [{"label": "bed"}]},
            ]},
        ])
        house = next(t for t in registry.values() if t.payload.label == "house")
        room, hall, wing = house.members()
        before = {t.uid: t.content_hash() for t in registry.values()}
        ids = set(registry.keys())

        registry.add(room.revise(tags={"edited"}))  # replace one declaration

        assert set(registry.keys()) == ids  # no id moved, the parent's included
        assert house.content_hash() != before[house.uid]  # the parent's shape did
        assert all(t.content_hash() == before[t.uid] for t in (hall, wing, *wing.members()))
        assert "declared_in" not in str(room.get_hashable_content())

    def test_repeated_top_level_roots_both_survive_with_a_warning(self, caplog) -> None:
        script = [{"label": "root", "members": [{"label": "left"}]},
                  {"label": "root", "members": [{"label": "right"}]}]
        with caplog.at_level("WARNING", logger="tangl.core.template"):
            registry = TemplateRegistry.compile(script)
        assert "share labels ['root']" in caplog.text
        assert registry.decompile_all() == script

    def test_redeclaring_a_removed_label_never_replaces_a_survivor(self) -> None:
        registry = TemplateRegistry()
        house = TemplateGroup(label="house", payload=Scene(label="house"), registry=registry)
        first = house.declare(label="room", payload=Block(label="room"))
        second = house.declare(label="room", payload=Block(label="room"))
        house.remove_child(first)
        registry.remove(first.uid)
        third = house.declare(label="room", payload=Block(label="room"))
        assert registry.get(second.uid) is second
        assert third.uid == first.uid  # the freed slot: a declaration is its place
        assert [m.uid for m in house.members()] == [second.uid, third.uid]
