"""Seeded random declare/remove/revise sequences keep declaration identity sound.

One property test in place of more one-off repros: after every step,

(a) no live declaration is replaced except by ``revise()`` of that declaration;
(b) every live declaration is findable by its label path, and the registry holds
    exactly the live declarations;
(c) compiling the decompiled form reproduces every id while no declaration has
    been removed. A removal frees its slot and leaves later siblings' ids alone,
    as (a) requires, so ids then depend on history that an order-only script does
    not record: the decompiled shape still round-trips, and recompiling it is a
    fixed point;
(d) no template's hash includes its parent's hash (revising a parent leaves its
    members' hashes alone).
"""
from __future__ import annotations

import random
from uuid import UUID

import pytest

from tangl.core import Entity
from tangl.core.template import EntityTemplate, TemplateGroup, TemplateRegistry, registry_namespace

LABELS = ("a", "b", "room")


class _World:
    def __init__(self) -> None:
        self.registry = TemplateRegistry(label="prop")
        self.live: dict[UUID, EntityTemplate] = {}
        self.removed = False

    # operations -----------------------------------------------------------
    def declare_root(self, label: str) -> None:
        group = TemplateGroup(payload=Entity(label=label), registry=self.registry)
        self.live[group.uid] = group

    def declare_child(self, parent: TemplateGroup, label: str, group: bool) -> None:
        kind = TemplateGroup if group else EntityTemplate
        child = parent.declare(kind, payload=Entity(label=label))
        self.live[child.uid] = child

    def remove(self, templ: EntityTemplate) -> None:
        parent = self._parent(templ)
        if parent is not None:
            parent.remove_child(templ)
        for uid in self._subtree(templ):
            self.registry.remove(uid)
            del self.live[uid]
        self.removed = True

    def revise(self, templ: EntityTemplate, tag: str) -> None:
        members = list(templ.members()) if isinstance(templ, TemplateGroup) else []
        before = [member.content_hash() for member in members]
        revised = templ.revise(tags={tag})
        self.registry.add(revised)
        self.live[templ.uid] = revised
        # (d) a member's hash never includes its parent's
        assert [member.content_hash() for member in members] == before

    # helpers --------------------------------------------------------------
    def _parent(self, templ: EntityTemplate) -> TemplateGroup | None:
        return self.registry.get(templ.declared_in)

    def _subtree(self, templ: EntityTemplate) -> list[UUID]:
        uids = [templ.uid]
        if isinstance(templ, TemplateGroup):
            for member in templ.members():
                uids.extend(self._subtree(member))
        return uids

    def _path(self, templ: EntityTemplate) -> list[str]:
        path = []
        while templ is not None:
            path.append(templ.get_label())
            templ = self._parent(templ)
        return path[::-1]

    def groups(self) -> list[TemplateGroup]:
        return [t for t in self.live.values() if isinstance(t, TemplateGroup)]

    # invariants -----------------------------------------------------------
    def check(self) -> None:
        registry = self.registry
        # (a) every live declaration is the object last declared or revised there
        assert len(registry) == len(self.live)
        assert all(registry.get(uid) is templ for uid, templ in self.live.items())
        # (b) findable by label path
        namespace = registry_namespace(registry)
        for templ in self.live.values():
            root_label, *rest = self._path(templ)
            found = [t for t in registry.values()
                     if t.declared_in == namespace and t.get_label() == root_label]
            for label in rest:
                found = [m for t in found if isinstance(t, TemplateGroup)
                         for m in t.members() if m.get_label() == label]
            assert any(t is templ for t in found)
            parent = self._parent(templ)
            if isinstance(templ, TemplateGroup) and parent is not None:
                assert parent.content_hash() not in templ.get_hashable_content()["members"]
        # (c) compile(decompile) reproduces every id, or after a removal is a fixed point
        script = registry.decompile_all()
        recompiled = TemplateRegistry.compile(script, label=registry.label)
        assert recompiled.decompile_all() == script
        if self.removed:
            again = TemplateRegistry.compile(recompiled.decompile_all(), label=registry.label)
            assert set(again.keys()) == set(recompiled.keys())
        else:
            assert set(recompiled.keys()) == set(registry.keys())


@pytest.mark.parametrize("seed", range(40))
def test_random_declaration_sequences_keep_identity_sound(seed: int) -> None:
    rng = random.Random(seed)
    world = _World()
    world.declare_root(rng.choice(LABELS))
    for step in range(40):
        groups = world.groups()
        roll = rng.random()
        if roll < 0.15 or not groups:
            world.declare_root(rng.choice(LABELS))
        elif roll < 0.6:
            world.declare_child(rng.choice(groups), rng.choice(LABELS), group=rng.random() < 0.4)
        elif roll < 0.8 and len(world.live) > 1:
            world.remove(rng.choice(list(world.live.values())))
        else:
            world.revise(rng.choice(list(world.live.values())), tag=f"r{step}")
        world.check()
