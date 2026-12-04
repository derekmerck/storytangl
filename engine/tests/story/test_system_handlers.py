"""Story journal handler contract tests."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from tangl.core import BehaviorRegistry, DispatchLayer, Graph, TemplateRegistry
from tangl.core.runtime_op import Effect, Predicate
from tangl.prose import MuBlock
from tangl.prose.dialog import DialogMuBlock
from tangl.prose.naming import ProseBlock, naming_dispatch
from tangl.journal.fragments import (
    AttributedFragment, GroupFragment, fragment_from_dto, fragment_to_dto,
)
from tangl.presentation.hints import PresentationHints
from tangl.journal.media import MediaFragment as JournalMediaFragment
from tangl.lang.body_parts import BodyPart, BodyRegion
from tangl.mechanics.presence.look import BodyPhenotype, EyeColor, HairColor, HairStyle, Look, SkinTone
from tangl.mechanics.presence.look.look import HasLook
from tangl.mechanics.presence.ornaments import Ornament, OrnamentType
from tangl.mechanics.presence.wearable import Wearable, WearableLayer, WearableState, WearableType
from tangl.media.media_data_type import MediaDataType
from tangl.media.media_resource import MediaDep, MediaResourceInventoryTag as MediaRIT
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.persistence.structuring import StructuringHandler
from tangl.service.media import media_fragment_to_payload
from tangl.service.response import RuntimeEnvelope
from tangl.story import Actor, InitMode, Role, Scene, StoryGraph, World
from tangl.story.episode import Action, Block
from tangl.story.fragments import ChoiceFragment, ContentFragment, MediaFragment
from tangl.story.system_handlers import (
    _media_type_for_item,
    render_block,
    render_block_choices,
    render_block_content,
    render_block_media,
)
from tangl.vm.dispatch import do_journal
from tangl.vm import Dependency, Ledger, Requirement, ResolutionPhase
from tangl.vm.runtime.frame import PhaseCtx


@pytest.fixture(autouse=True)
def reset_wearable_types():
    WearableType.clear_instances()
    WorldWearableType.clear_instances()
    yield
    WearableType.clear_instances()
    WorldWearableType.clear_instances()


def _ctx_with_ns(ns: dict[str, object] | None = None) -> PhaseCtx:
    authority = BehaviorRegistry()

    @authority.register(task="gather_ns")
    def gather(**_kw):
        return dict(ns or {})

    return PhaseCtx(graph=Graph(), cursor_id=None, local_authorities=[authority])


@pytest.mark.parametrize("adopted", [False, True])
@pytest.mark.parametrize("wrapper", ["fence", "tilde", "inline", "unclosed"])
@pytest.mark.parametrize("malformed", [False, True])
def test_complete_journal_keeps_callout_looking_code_literal(
    adopted: bool, wrapper: str, malformed: bool,
) -> None:
    from tangl.prose import MuBlock
    from tangl.prose.naming import ProseBlock, naming_dispatch

    header = "> [!npc host" if malformed else "> [!npc] host"
    body = f"Rin #intro\n\n{header}\n> spoken code"
    if wrapper == "fence":
        text = f"```python\n{body}\n```"
    elif wrapper == "tilde":
        text = f"~~~\n{body}\n~~~"
    elif wrapper == "inline":
        text = f"``{body}``"
    else:
        text = f"```\n{body}"
    graph = StoryGraph()
    block = ProseBlock(prose=[MuBlock(text=text)], registry=graph) if adopted else Block(
        content=text, registry=graph,
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)
    if adopted:
        ctx.local_authorities.append(naming_dispatch)
    ctx._ns_cache[block.uid] = {"link_prose": adopted}
    before = graph.value_hash()
    result = do_journal(block, ctx=ctx)
    fragments = [result] if isinstance(result, ContentFragment) else result
    assert len(fragments) == 1
    assert fragments[0].content == text
    assert not isinstance(fragments[0], AttributedFragment)
    assert fragments[0].source_id == block.uid
    assert graph.value_hash() == before
    assert (block.prose[0].text if adopted else block.content) == text


@pytest.mark.parametrize("adopted", [False, True])
def test_complete_journal_protects_code_while_projecting_callouts_outside_it(
    adopted: bool,
) -> None:
    from tangl.prose import MuBlock
    from tangl.prose.naming import ProseBlock, naming_dispatch

    code = "```\nRin #intro\n\n> [!npc malformed\n> literal\n```"
    inline = "``> [!npc] host`` stays code."
    text = f"{code}\n\n> [!npc|host.happy]+\n> Welcome.\n\n{inline}"
    graph = StoryGraph()
    actor = DemoGuide(label="guide", name="Guide", registry=graph,
                      look=Look(hair_color=HairColor.AUBURN))
    block = ProseBlock(prose=[MuBlock(text=text)], registry=graph) if adopted else Block(
        content=text, registry=graph,
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)
    if adopted:
        ctx.local_authorities.append(naming_dispatch)
    ctx._ns_cache[block.uid] = {"host": actor, "link_prose": adopted}
    before = graph.value_hash()
    result = do_journal(block, ctx=ctx)
    fragments = [result] if isinstance(result, ContentFragment) else result
    assert [f.content for f in fragments] == [code, "Welcome.", inline]
    speaker = fragments[1]
    assert isinstance(speaker, AttributedFragment)
    assert speaker.speaker_id == str(actor.uid)
    assert speaker.speaker_name == "Guide"
    assert speaker.how == "npc.happy" and speaker.speaker_attitude == "happy"
    assert speaker.presentation_hints.style_dict == {"font-weight": "600"}
    assert speaker.media == "dialog_im"
    assert speaker.media_payload["media_role"] == "dialog_im"
    assert speaker.media_payload["attitude"] == "happy"
    assert graph.value_hash() == before


class DemoGuide(Actor, HasLook):
    """Story actor with visual presence used by JOURNAL handler tests."""

    def goes_by(self, alias: str) -> bool:
        alias = alias.strip().casefold()
        return alias in {
            self.name.casefold(),
            self.get_label().casefold(),
            "guide",
        }

    def get_dialog_style(self, dialog_class: str | None = None) -> dict[str, str]:
        if dialog_class and dialog_class.lower().endswith(".annoyed"):
            return {"font-weight": "700", "letter-spacing": "0.02em"}
        return {"font-weight": "600"}


class WorldWearableType(WearableType):
    """World-specific wearable definition for transport identity."""


WorldWearable = Wearable._create_wrapper_cls(WorldWearableType, "WorldWearable")


def _build_outfit(actor: HasLook) -> None:
    shirt_type = WearableType(
        label="journal_shirt",
        noun="shirt",
        covers={BodyRegion.TOP},
        layer=WearableLayer.OUTER,
    )
    coat_type = WearableType(
        label="journal_coat",
        noun="coat",
        covers={BodyRegion.TOP},
        layer=WearableLayer.OVER,
    )

    actor.outfit.assign("top_60", Wearable(token_from=shirt_type.label))
    actor.outfit.assign("top_80", Wearable(token_from=coat_type.label))


def _build_ornaments(actor: HasLook) -> None:
    actor.ornamentation.add_ornament(
        Ornament(
            body_part=BodyPart.LEFT_ARM,
            ornament_type=OrnamentType.TATTOO,
            text="a dragon",
        )
    )


def _presence_story(
    *,
    content: str = "",
    media: list[dict[str, object]] | None = None,
    with_outfit: bool = True,
    with_ornaments: bool = True,
) -> tuple[StoryGraph, Block, DemoGuide]:
    graph = StoryGraph(label="presence_story")
    scene = Scene(label="scene")
    block = Block(label="start", content=content, media=media or [])
    guide = DemoGuide(
        label="guide_actor",
        name="Guide",
        look=Look(
            hair_color=HairColor.AUBURN,
            hair_style=HairStyle.BRAID,
            eye_color=EyeColor.GRAY,
            skin_tone=SkinTone.OLIVE,
            body_phenotype=BodyPhenotype.FIT,
        ),
    )
    role = Role(
        label="guide",
        predecessor_id=scene.uid,
        requirement=Requirement(has_kind=Actor, hard_requirement=False),
    )

    graph.add(scene)
    graph.add(block)
    graph.add(guide)
    graph.add(role)
    scene.add_child(block)
    role.set_provider(guide)

    if with_outfit:
        _build_outfit(guide)
    if with_ornaments:
        _build_ornaments(guide)

    return graph, block, guide


def test_media_item_type_uses_extension_inference_only_without_explicit_type() -> None:
    assert _media_type_for_item({"kind": "IMAGE"}) is MediaDataType.IMAGE
    assert _media_type_for_item({"url": "portrait.PNG"}) is MediaDataType.IMAGE

    with pytest.raises(ValueError):
        _media_type_for_item({"kind": "png"})


def test_render_block_emits_content_media_and_choice_fragments() -> None:
    graph = Graph()
    start = Block(label="start", content="Hello {name}", media=[{"kind": "image", "src": "a.svg"}])
    end = Block(label="end", content="bye")
    graph.add(start)
    graph.add(end)
    graph.add(Action(predecessor_id=start.uid, successor_id=end.uid, text="Continue"))

    fragments = render_block(caller=start, ctx=_ctx_with_ns({"name": "Joe"}))
    assert fragments is not None
    assert isinstance(fragments[0], ContentFragment)
    assert fragments[0].content == "Hello Joe"
    assert any(isinstance(fragment, MediaFragment) for fragment in fragments)

    choices = [fragment for fragment in fragments if isinstance(fragment, ChoiceFragment)]
    assert len(choices) == 1
    assert choices[0].available is True
    assert choices[0].unavailable_reason is None


def test_render_block_emits_selected_action_journal_text_before_block_content() -> None:
    graph = Graph()
    start = Block(label="start")
    room = Block(label="room", content="You are back in the room.")
    graph.add(start)
    graph.add(room)
    action = Action(
        predecessor_id=start.uid,
        successor_id=room.uid,
        text="Unlock door",
        journal_text="The key turns with a click. The door unlocks.",
    )
    graph.add(action)
    ctx = SimpleNamespace(
        selected_edge=action,
        get_meta=lambda: {},
        get_ns=lambda _caller: {},
    )

    fragments = render_block(caller=room, ctx=ctx)

    assert fragments is not None
    content = [fragment.content for fragment in fragments if isinstance(fragment, ContentFragment)]
    assert content[:2] == [
        "The key turns with a click. The door unlocks.",
        "You are back in the room.",
    ]


def test_reentrant_action_effect_updates_room_before_journal() -> None:
    graph = StoryGraph()
    room = Block(
        label="room",
        content="The door is {door_status}.",
        locals={"door_locked": True, "door_status": "locked", "player_inv": {"key"}},
    )
    graph.add(room)
    action = Action(
        predecessor_id=room.uid,
        successor_id=room.uid,
        text="Unlock door",
        availability=[Predicate(expr="door_locked and 'key' in player_inv")],
        effects=[
            Effect(expr="door_locked = False"),
            Effect(expr="door_status = 'unlocked'"),
        ],
        journal_text="The key turns with a click. The door unlocks.",
    )
    graph.add(action)
    ledger = Ledger(graph=graph, cursor_id=room.uid)

    ledger.resolve_choice(action.uid)

    assert room.locals["door_locked"] is False
    content = [
        fragment.content
        for fragment in ledger.get_journal()
        if isinstance(fragment, ContentFragment)
    ]
    assert content[:2] == [
        "The key turns with a click. The door unlocks.",
        "The door is unlocked.",
    ]


def test_render_block_choice_unavailable_reason_missing_successor() -> None:
    graph = Graph()
    start = Block(label="start")
    graph.add(start)
    graph.add(Action(predecessor_id=start.uid, text="Broken"))

    fragments = render_block(caller=start, ctx=_ctx_with_ns())
    assert fragments is not None
    choice = next(fragment for fragment in fragments if isinstance(fragment, ChoiceFragment))
    assert choice.available is False
    assert choice.unavailable_reason == "missing_successor"
    assert choice.blockers is not None
    assert choice.blockers[0].code == "missing_successor"
    assert choice.blockers[0].message == "No destination is currently available."


def test_render_block_choice_missing_successor_uses_preview_blockers_when_dependency_exists() -> None:
    graph = StoryGraph()
    start = Block(label="start")
    graph.add(start)
    action = Action(predecessor_id=start.uid, text="Broken")
    graph.add(action)
    requirement = Requirement(has_identifier="missing", hard_requirement=True)
    graph.add(Dependency(predecessor_id=action.uid, label="destination", requirement=requirement))
    # No templates available for resolution.
    graph.factory = TemplateRegistry(label="empty")

    ctx = PhaseCtx(graph=graph, cursor_id=start.uid)
    fragments = render_block(caller=start, ctx=ctx)
    assert fragments is not None
    choice = next(fragment for fragment in fragments if isinstance(fragment, ChoiceFragment))
    assert choice.available is False
    assert choice.unavailable_reason == "missing_successor"
    assert choice.blockers is not None
    assert choice.blockers[0].model_dump(exclude_none=True) == {
        "code": "no_template",
        "message": "No template.",
        "refs": [],
        "replaces_text": False,
    }


def test_render_block_choice_unavailable_reason_missing_dependency() -> None:
    graph = Graph()
    start = Block(label="start")
    locked = Block(label="locked", availability=[Predicate(expr="False")])
    graph.add(start)
    graph.add(locked)
    graph.add(Action(predecessor_id=start.uid, successor_id=locked.uid, text="Try door"))
    requirement = Requirement(has_label="key")
    requirement.resolution_reason = "no_offers"
    requirement.resolution_meta = {"alternatives": []}
    graph.add(Dependency(predecessor_id=locked.uid, requirement=requirement))

    fragments = render_block(caller=start, ctx=_ctx_with_ns())
    assert fragments is not None
    choice = next(fragment for fragment in fragments if isinstance(fragment, ChoiceFragment))
    assert choice.available is False
    assert choice.unavailable_reason == "missing_dependency"
    assert choice.blockers is not None
    assert choice.blockers[0].code == "no_offers"
    assert choice.blockers[0].message == "No matching option is currently available."
    assert choice.blockers[0].model_extra == {}


def test_engine_blocker_text_is_data_even_when_a_label_looks_like_a_template() -> None:
    # Only authored blocker messages are template text. A dependency label the
    # engine quotes in its own diagnostic is shown as written, never evaluated.
    graph = Graph()
    start = Block(label="start")
    door = Block(label="door")
    graph.add(start)
    graph.add(door)
    graph.add(Action(predecessor_id=start.uid, successor_id=door.uid, text="Open"))
    requirement = Requirement(has_label="key", hard_requirement=True)
    requirement.resolution_reason = "no_offers"
    graph.add(Dependency(predecessor_id=door.uid, requirement=requirement, label="{secret}_key"))

    fragments = render_block(caller=start, ctx=_ctx_with_ns({"secret": "LEAKED"}))
    assert fragments is not None
    choice = next(fragment for fragment in fragments if isinstance(fragment, ChoiceFragment))
    assert choice.blockers[0].message == "{secret} key is unavailable."


def test_render_block_choice_hard_dependency_blocks_even_when_guard_is_true() -> None:
    graph = Graph()
    start = Block(label="start")
    reachable = Block(label="reachable")
    graph.add(start)
    graph.add(reachable)
    graph.add(Action(predecessor_id=start.uid, successor_id=reachable.uid, text="Open"))
    requirement = Requirement(has_label="key", hard_requirement=True)
    requirement.resolution_reason = "no_offers"
    graph.add(Dependency(predecessor_id=reachable.uid, requirement=requirement))

    fragments = render_block(caller=start, ctx=_ctx_with_ns())
    assert fragments is not None
    choice = next(fragment for fragment in fragments if isinstance(fragment, ChoiceFragment))
    assert choice.available is False
    assert choice.unavailable_reason == "missing_dependency"


def test_render_block_choice_unavailable_reason_guard_failed() -> None:
    graph = Graph()
    start = Block(label="start")
    locked = Block(label="locked", availability=[Predicate(expr="False")])
    graph.add(start)
    graph.add(locked)
    graph.add(Action(predecessor_id=start.uid, successor_id=locked.uid, text="Try door"))

    fragments = render_block(caller=start, ctx=_ctx_with_ns())
    assert fragments is not None
    choice = next(fragment for fragment in fragments if isinstance(fragment, ChoiceFragment))
    assert choice.available is False
    assert choice.unavailable_reason == "guard_failed_or_unavailable"


def test_render_block_emits_choice_payload_accepts_and_ui_hints() -> None:
    graph = Graph()
    start = Block(label="start")
    end = Block(label="end")
    graph.add(start)
    graph.add(end)
    action = Action(
        predecessor_id=start.uid,
        successor_id=end.uid,
        text="Pick a color",
        accepts={
            "kind": "text",
            "validators": [{"kind": "enum", "values": ["red", "blue", "green"]}],
        },
        ui_hints={
            "source_kind": "select",
            "contribution": "vuetify",
            "cost_previews": [
                {"ledger_key": "purse", "delta": -40, "unit": "silver"},
            ],
        },
    )
    graph.add(action)

    fragments = render_block(caller=start, ctx=_ctx_with_ns())
    assert fragments is not None
    choice = next(fragment for fragment in fragments if isinstance(fragment, ChoiceFragment))
    payload = choice.model_dump(mode="json")

    assert choice.edge_id == action.uid
    assert choice.accepts is not None
    assert choice.accepts.kind == "text"
    assert choice.ui_hints is not None
    assert choice.ui_hints.source_kind == "select"
    assert payload["fragment_type"] == "choice"
    assert payload["edge_id"] == str(action.uid)
    assert payload["accepts"] == {
        "kind": "text",
        "required": True,
        "validators": [
            {
                "kind": "enum",
                "values": ["red", "blue", "green"],
                "case_sensitive": False,
            }
        ],
    }
    assert payload["ui_hints"] == {
        "source_kind": "select",
        "contribution": "vuetify",
        "cost_previews": [
            {"ledger_key": "purse", "delta": -40, "unit": "silver"},
        ],
    }


def test_render_block_compatibility_facade_merges_split_handlers() -> None:
    graph = Graph()
    start = Block(label="start", content="Hello {name}", media=[{"kind": "image", "src": "a.svg"}])
    end = Block(label="end")
    graph.add(start)
    graph.add(end)
    graph.add(Action(predecessor_id=start.uid, successor_id=end.uid, text="Continue"))

    ctx = _ctx_with_ns({"name": "Joe"})
    content = render_block_content(caller=start, ctx=ctx)
    media = render_block_media(caller=start, ctx=ctx)
    choices = render_block_choices(caller=start, ctx=ctx)

    fragments = render_block(caller=start, ctx=ctx)
    assert fragments is not None
    expected_len = (
        (1 if content is not None else 0)
        + (len(media) if media else 0)
        + (len(choices) if choices else 0)
    )
    assert len(fragments) == expected_len
    assert isinstance(fragments[0], ContentFragment)
    assert fragments[0].content == "Hello Joe"
    assert any(isinstance(fragment, MediaFragment) for fragment in fragments)
    assert any(isinstance(fragment, ChoiceFragment) for fragment in fragments)


def test_dispatch_journal_allows_custom_handler_injection() -> None:
    graph = StoryGraph()
    start = Block(label="start", content="Hello {name}", media=[{"kind": "image", "src": "a.svg"}])
    end = Block(label="end")
    graph.add(start)
    graph.add(end)
    graph.add(Action(predecessor_id=start.uid, successor_id=end.uid, text="Continue"))

    custom_registry = BehaviorRegistry(
        label="custom.story.journal",
        default_dispatch_layer=DispatchLayer.AUTHOR,
    )

    def _custom_overlay(*, caller, ctx, **_kw):
        if isinstance(caller, Block):
            return ContentFragment(content="overlay", source_id=caller.uid)
        return None
    custom_registry.register(_custom_overlay, task="render_journal", priority=0)

    graph.world = SimpleNamespace(get_authorities=lambda: [custom_registry])
    ctx = PhaseCtx(graph=graph, cursor_id=start.uid)
    ctx._ns_cache[start.uid] = {"name": "Joe"}  # bypass gather_ns wiring for focused journal test

    fragments = do_journal(start, ctx=ctx)
    assert isinstance(fragments, list)

    contents = [fragment.content for fragment in fragments if isinstance(fragment, ContentFragment)]
    assert "overlay" in contents
    assert "Hello Joe" in contents


def test_dispatch_journal_allows_compose_handler_injection() -> None:
    graph = StoryGraph()
    start = Block(label="start", content="Hello {name}", media=[{"kind": "image", "src": "a.svg"}])
    end = Block(label="end")
    graph.add(start)
    graph.add(end)
    graph.add(Action(predecessor_id=start.uid, successor_id=end.uid, text="Continue"))

    custom_registry = BehaviorRegistry(
        label="custom.story.compose",
        default_dispatch_layer=DispatchLayer.AUTHOR,
    )
    seen: dict[str, list[str]] = {}

    def _compose(*, caller, ctx, fragments, **_kw):
        if isinstance(caller, Block):
            seen["types"] = [type(fragment).__name__ for fragment in fragments]
            return [ContentFragment(content="summary", source_id=caller.uid), *fragments]
        return None

    custom_registry.register(_compose, task="compose_journal", priority=0)

    graph.world = SimpleNamespace(get_authorities=lambda: [custom_registry])
    ctx = PhaseCtx(graph=graph, cursor_id=start.uid)
    ctx._ns_cache[start.uid] = {"name": "Joe"}  # focused test bypass

    fragments = do_journal(start, ctx=ctx)
    assert isinstance(fragments, list)

    assert seen["types"] == ["ContentFragment", "MediaFragment", "ChoiceFragment"]
    assert isinstance(fragments[0], ContentFragment)
    assert fragments[0].content == "summary"
    assert any(
        isinstance(fragment, ContentFragment) and fragment.content == "Hello Joe"
        for fragment in fragments
    )


def test_dispatch_journal_composes_explicit_dialog_markup_into_attributed_fragments() -> None:
    graph, block, _guide = _presence_story(
        content=(
            "> [!spoken|] {guide_name}\n"
            "> Welcome to the room.\n\n"
            "A hush fell over the room."
        ),
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = do_journal(block, ctx=ctx)
    assert isinstance(fragments, list)

    assert isinstance(fragments[0], AttributedFragment)
    assert fragments[0].who == "Guide"
    assert fragments[0].how == "spoken"
    assert fragments[0].content == "Welcome to the room."
    assert not isinstance(fragments[1], AttributedFragment)
    assert fragments[1].content == "A hush fell over the room."


def test_dispatch_journal_dialog_composition_leaves_plain_content_unchanged() -> None:
    graph = StoryGraph()
    block = Block(label="start", content="Hello there.")
    graph.add(block)
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = do_journal(block, ctx=ctx)
    assert isinstance(fragments, ContentFragment)
    assert fragments.content == "Hello there."


def test_block_content_carries_its_authored_hints_from_the_script_and_after_restore() -> None:
    # A block's content can say how a client is meant to read it: here, that it
    # restates the status's scene. The hints reach its content fragment from
    # the script, and again after the story is saved and restored.
    world = World.from_script_data(script_data={
        "label": "hinted", "metadata": {"start_at": "s.one"},
        "scenes": {"s": {"blocks": {"one": {
            "content": "**Orientation**", "content_hints": {"style_tags": ["status:scene"]},
        }}}},
    })
    graph = world.create_story("hinted", init_mode=InitMode.EAGER).graph
    restored = type(graph).structure(Json.deserialize(Json.serialize(graph.unstructure())))
    for story in (graph, restored):
        block = next(node for node in story.values()
                     if isinstance(node, Block) and node.label == "one")
        fragment = do_journal(block, ctx=PhaseCtx(graph=story, cursor_id=block.uid))
        assert isinstance(fragment, ContentFragment)
        assert fragment.presentation_hints.style_tags == ["status:scene"]


@pytest.mark.parametrize("block", [
    Block(label="plain", content="Scene title"),
    Block(label="callout", content="> [!note|]\n> Scene title"),
    ProseBlock(label="stored", prose=[MuBlock(text="Scene title")]),
], ids=["plain", "callout", "stored prose"])
def test_a_blocks_content_hints_reach_the_line_its_content_is_journaled_as(block: Block) -> None:
    # However the content is written -- plain, a callout composed into a line
    # of its own, or a prose block's stored units -- the line it ends as keeps
    # its own say and adds the block's, so a client can still read it.
    block = block.model_copy(update={"content_hints": PresentationHints(
        style_tags=["status:scene"], style_dict={"color": "rust"})})
    graph = StoryGraph()
    graph.add(block)
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid, current_phase=ResolutionPhase.JOURNAL)
    ctx.local_authorities.append(naming_dispatch)
    journaled = do_journal(block, ctx=ctx)
    (line,) = [fragment for fragment in (journaled if isinstance(journaled, list) else [journaled])
               if isinstance(fragment, ContentFragment) and fragment.content]
    assert line.content == "Scene title"
    assert "status:scene" in line.presentation_hints.style_tags
    assert line.presentation_hints.style_dict["color"] == "rust"
    if block.label == "callout":
        assert line.presentation_hints.style_name == "note"


def test_dispatch_journal_dialog_composition_preserves_media_and_choice_order() -> None:
    graph, block, _guide = _presence_story(
        content="> [!spoken|] {guide_name}\n> Welcome.",
        media=[{"kind": "image", "src": "a.svg"}],
    )
    end = Block(label="end")
    graph.add(end)
    graph.add(Action(predecessor_id=block.uid, successor_id=end.uid, text="Continue"))
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = do_journal(block, ctx=ctx)
    assert isinstance(fragments, list)

    types = [type(fragment).__name__ for fragment in fragments]
    assert types == ["AttributedFragment", "MediaFragment", "ChoiceFragment"]


def test_dispatch_journal_dialog_composition_enriches_speaker_formatting() -> None:
    graph, block, _guide = _presence_story(
        content="> [!NPC|guide.annoyed]\n> Welcome.",
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = do_journal(block, ctx=ctx)
    fragment = fragments[0] if isinstance(fragments, list) else fragments
    assert isinstance(fragment, AttributedFragment)
    assert fragment.who == "Guide"
    assert fragment.how == "NPC.annoyed"
    assert fragment.dialog_mode == "NPC"
    assert fragment.speaker_attitude == "annoyed"
    assert fragment.speaker_key == "guide"
    assert fragment.speaker_label == "guide_actor"
    assert fragment.presentation_hints.style_name == "npc"
    assert "dialog_class:npc_annoyed" in fragment.tags
    assert "dialog_mode:npc" in fragment.tags
    assert "dialog_class:npc_annoyed" in fragment.presentation_hints.style_tags
    assert "speaker_key:guide" in fragment.presentation_hints.style_tags
    assert "attitude:annoyed" in fragment.presentation_hints.style_tags
    assert fragment.presentation_hints.style_dict == {
        "font-weight": "700",
        "letter-spacing": "0.02em",
    }
    assert fragment.media == "dialog_im"
    assert fragment.media_payload["media_role"] == "dialog_im"
    assert fragment.media_payload["attitude"] == "annoyed"


def test_dialog_mu_block_projection_is_fresh_and_sanitizes_tags() -> None:
    _graph, _block, guide = _presence_story()
    mu_block = DialogMuBlock(
        text="Welcome.",
        label="Guide Actor",
        dialog_mode="NPC", dialog_class=".annoyed",
    )

    before = mu_block.unstructure()
    fragment = mu_block.prepare_fragment(ns={"Guide Actor": guide})
    assert "dialog_class:npc_annoyed" in fragment.presentation_hints.style_tags
    assert "speaker_key:guide_actor" in fragment.presentation_hints.style_tags
    assert fragment.speaker_id == str(guide.uid)
    assert fragment.media_payload is not None
    unbound = mu_block.prepare_fragment(ns={})
    assert unbound.speaker_id is None
    assert unbound.speaker_key is None
    assert unbound.speaker_label is None
    assert unbound.media_payload is None
    assert "speaker:guide_actor" in unbound.presentation_hints.style_tags
    assert "speaker:guide_actor" in unbound.tags
    assert mu_block.unstructure() == before


def test_parsed_and_stored_dialog_use_the_same_projection_metadata() -> None:
    from tangl.prose import DialogHandler
    from tangl.prose.naming import ProseBlock

    graph, block, guide = _presence_story()
    parsed = DialogHandler.parse(
        "> [!NPC|guide.annoyed]+\n> Welcome.", source_id=block.uid,
    )
    parsed[0].style_cls = "custom"
    parsed[0].style_dict = {"font-weight": "800"}
    owner = ProseBlock(label="stored", prose=parsed, registry=graph)
    restored = StoryGraph.structure(graph.unstructure())
    stored = restored.get(owner.uid).prose
    before = [unit.unstructure() for unit in stored]
    actual = DialogHandler.render(parsed, ns={"guide": guide})[0]
    equivalent = DialogHandler.render(stored, ns={"guide": guide})[0]
    for field in ("content", "who", "how", "source_id", "speaker_key", "speaker_id",
                  "speaker_label", "speaker_name", "speaker_attitude", "dialog_mode",
                  "media_payload", "tags", "presentation_hints"):
        assert getattr(actual, field) == getattr(equivalent, field)
    assert equivalent.source_id == block.uid
    assert equivalent.how == "NPC.annoyed"
    assert equivalent.presentation_hints.style_name == "custom"
    assert equivalent.presentation_hints.style_dict == {
        "font-weight": "800", "letter-spacing": "0.02em",
    }
    assert equivalent.media_payload["attitude"] == "annoyed"
    assert [unit.unstructure() for unit in stored] == before


def test_render_block_facade_uses_compose_journal_with_phase_ctx() -> None:
    graph, block, _guide = _presence_story(
        content="> [!spoken|] {guide_name}\n> Welcome.",
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = render_block(caller=block, ctx=ctx)
    assert fragments is not None
    assert isinstance(fragments[0], AttributedFragment)
    assert fragments[0].who == "Guide"
    assert fragments[0].how == "spoken"


def test_compose_journal_rewrite_preserves_fragment_metadata() -> None:
    graph = StoryGraph()
    start = Block(label="start")
    graph.add(start)

    original = ContentFragment(
        content="Hello there",
        source_id=start.uid,
        origin_id=start.uid,
        step=7,
        tags={"speaker:guide"},
        hints=PresentationHints(style_name="narration"),
    )
    custom_registry = BehaviorRegistry(
        label="custom.story.metadata",
        default_dispatch_layer=DispatchLayer.AUTHOR,
    )

    def _compose(*, caller, ctx, fragments, **_kw):
        fragment = fragments[0]
        return [
            AttributedFragment(
                content=fragment.content,
                who="Guide",
                how="spoken",
                media="dialog_im",
                source_id=fragment.source_id,
                origin_id=fragment.origin_id,
                step=fragment.step,
                tags=set(fragment.tags),
                hints=fragment.presentation_hints,
            )
        ]

    custom_registry.register(_compose, task="compose_journal", priority=0)
    graph.world = SimpleNamespace(get_authorities=lambda: [custom_registry])
    ctx = PhaseCtx(graph=graph, cursor_id=start.uid)

    from tangl.vm.dispatch import do_compose_journal

    fragments = do_compose_journal(start, ctx=ctx, fragments=[original])
    assert isinstance(fragments, list)
    rewritten = fragments[0]

    assert isinstance(rewritten, AttributedFragment)
    assert rewritten.step == 7
    assert rewritten.source_id == start.uid
    assert rewritten.origin_id == start.uid
    assert rewritten.tags == {"speaker:guide"}
    assert rewritten.presentation_hints.style_name == "narration"


def test_compose_journal_additive_enrichment_keeps_text_and_choices_intact() -> None:
    graph = StoryGraph()
    start = Block(label="start", content="Hello {name}")
    end = Block(label="end")
    graph.add(start)
    graph.add(end)
    graph.add(Action(predecessor_id=start.uid, successor_id=end.uid, text="Continue"))

    custom_registry = BehaviorRegistry(
        label="custom.story.enrichment",
        default_dispatch_layer=DispatchLayer.AUTHOR,
    )

    def _compose(*, caller, ctx, fragments, **_kw):
        base_content = next(fragment for fragment in fragments if isinstance(fragment, ContentFragment))
        base_choice = next(fragment for fragment in fragments if isinstance(fragment, ChoiceFragment))
        overlay = GroupFragment(member_ids=[base_content.uid, base_choice.uid], group_type="summary")
        return [*fragments, overlay]

    custom_registry.register(_compose, task="compose_journal", priority=0)
    graph.world = SimpleNamespace(get_authorities=lambda: [custom_registry])
    ctx = PhaseCtx(graph=graph, cursor_id=start.uid)
    ctx._ns_cache[start.uid] = {"name": "Joe"}

    fragments = do_journal(start, ctx=ctx)
    assert isinstance(fragments, list)
    assert any(isinstance(fragment, ContentFragment) and fragment.content == "Hello Joe" for fragment in fragments)
    assert any(isinstance(fragment, ChoiceFragment) and fragment.text == "Continue" for fragment in fragments)
    assert any(isinstance(fragment, GroupFragment) and fragment.group_type == "summary" for fragment in fragments)


def test_render_block_content_includes_graph_locals_from_gather_ns() -> None:
    graph = StoryGraph(locals={"gold": 10})
    graph.world = SimpleNamespace(locals={"gold": 3})
    start = Block(label="start", content="Gold: {gold}")
    graph.add(start)
    graph.initial_cursor_id = start.uid
    ctx = PhaseCtx(graph=graph, cursor_id=start.uid)

    fragments = do_journal(start, ctx=ctx)
    if isinstance(fragments, ContentFragment):
        content = fragments
    else:
        assert isinstance(fragments, list)
        content = next(fragment for fragment in fragments if isinstance(fragment, ContentFragment))
    assert content.content == "Gold: 10"


def test_render_block_content_uses_role_prefixed_presence_symbols() -> None:
    graph, block, _guide = _presence_story(
        content=(
            "Look: {guide_look_description} | "
            "Outfit: {guide_outfit_description} | "
            "Marks: {guide_ornament_description}"
        ),
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = do_journal(block, ctx=ctx)
    if isinstance(fragments, ContentFragment):
        content = fragments
    else:
        assert isinstance(fragments, list)
        content = next(fragment for fragment in fragments if isinstance(fragment, ContentFragment))
    assert "olive skin" in content.content
    assert "shirt and coat" in content.content
    assert "a dragon tattoo on their left arm" not in content.content


def test_render_block_media_emits_canonical_formats(tmp_path) -> None:
    graph = StoryGraph()
    block = Block(
        label="start",
        media=[
            {"url": "https://example.com/poster.svg", "source_kind": "url"},
            {"data": "<svg xmlns='http://www.w3.org/2000/svg'></svg>", "source_kind": "data"},
            {"name": "cover.svg", "source_kind": "inventory"},
        ],
    )
    graph.add(block)

    asset = tmp_path / "cover.svg"
    asset.write_text("<svg xmlns='http://www.w3.org/2000/svg'></svg>", encoding="utf-8")
    rit = MediaRIT(path=asset, label="cover.svg", tags={"scope:world"})
    graph.add(rit)
    dep = MediaDep(registry=graph, predecessor_id=block.uid, media_id="cover.svg", scope="world")
    dep.set_provider(rit)
    block.media[2]["dependency_id"] = dep.uid

    fragments = render_block_media(caller=block, ctx=_ctx_with_ns())

    assert fragments is not None
    assert isinstance(fragments[0], JournalMediaFragment)
    assert fragments[0].fragment_type == "media"
    assert fragments[0].content_format == "url"
    assert isinstance(fragments[1], JournalMediaFragment)
    assert fragments[1].fragment_type == "media"
    assert fragments[1].content_format == "data"
    assert isinstance(fragments[2], JournalMediaFragment)
    assert fragments[2].fragment_type == "media"
    assert fragments[2].content_format == "rit"
    assert fragments[2].content == rit


def test_render_block_media_supports_facet_source_kind() -> None:
    graph, block, _guide = _presence_story(
        media=[
            {"source_kind": "facet", "subject": "guide", "facet": "look", "media_role": "avatar_im"},
            {"source_kind": "facet", "subject": "guide", "facet": "outfit", "media_role": "paperdoll_im"},
            {
                "source_kind": "facet",
                "subject": "guide",
                "facet": "ornamentation",
                "media_role": "detail_im",
            },
        ],
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = render_block_media(caller=block, ctx=ctx)

    assert fragments is not None
    assert len(fragments) == 3
    assert all(isinstance(fragment, JournalMediaFragment) for fragment in fragments)
    assert fragments[0].media_role == "avatar_im"
    assert fragments[0].content["traits"]["hair_color"] == "auburn"
    assert fragments[0].content["outfit_tokens"] == ["shirt", "coat"]
    assert fragments[1].media_role == "paperdoll_im"
    assert fragments[1].content["items"] == ["shirt", "coat"]
    assert fragments[2].media_role == "detail_im"
    assert fragments[2].content.get("items", []) == []


def test_look_facet_runtime_envelope_serializes_world_wearable() -> None:
    graph, block, guide = _presence_story(
        media=[{"source_kind": "facet", "subject": "guide", "facet": "look"}],
        with_outfit=False,
    )
    definition = WorldWearableType(
        label="world_coat", noun="mantle", color="blue",
        covers={BodyRegion.TOP}, layer=WearableLayer.OVER,
    )
    garment = WorldWearable(token_from=definition.label, state=WearableState.OPEN)
    guide.outfit.assign("top_80", garment)

    fragments = render_block_media(caller=block, ctx=PhaseCtx(graph=graph, cursor_id=block.uid))
    payload = json.loads(json.dumps(RuntimeEnvelope(fragments=fragments).to_dto()))
    wearable = payload["fragments"][0]["content"]["wearables"][0]
    assert wearable["instance_id"] == str(garment.uid)
    assert wearable["type_kind"] == WorldWearableType.__fqn__()
    assert wearable["type_label"] == "world_coat"
    assert wearable["state"] == WearableState.OPEN.value
    assert wearable["covers"] == [BodyRegion.TOP.value]
    assert wearable["layer"] == WearableLayer.OVER.value
    assert wearable["color"] == "blue"


def test_render_block_media_facet_missing_subject_uses_fallback_text() -> None:
    graph = StoryGraph()
    block = Block(
        label="start",
        media=[
            {
                "source_kind": "facet",
                "subject": "missing",
                "facet": "look",
                "fallback_text": "No portrait available.",
            }
        ],
    )
    graph.add(block)

    fragments = render_block_media(caller=block, ctx=_ctx_with_ns())

    assert fragments is not None
    assert len(fragments) == 1
    assert isinstance(fragments[0], ContentFragment)
    assert fragments[0].content == "No portrait available."


def test_render_block_media_facet_unsupported_facet_emits_placeholder() -> None:
    graph, block, _guide = _presence_story(
        media=[{"source_kind": "facet", "subject": "guide", "facet": "voice"}],
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = render_block_media(caller=block, ctx=ctx)

    assert fragments is not None
    assert len(fragments) == 1
    assert isinstance(fragments[0], JournalMediaFragment)
    assert fragments[0].content["source_kind"] == "facet"
    assert fragments[0].content["unresolved_reason"] == "unsupported_facet"
    assert fragments[0].content["facet"] == "voice"


def test_render_block_media_facet_empty_payload_emits_placeholder() -> None:
    graph, block, _guide = _presence_story(
        media=[{"source_kind": "facet", "subject": "guide", "facet": "outfit"}],
        with_outfit=False,
        with_ornaments=False,
    )
    ctx = PhaseCtx(graph=graph, cursor_id=block.uid)

    fragments = render_block_media(caller=block, ctx=ctx)

    assert fragments is not None
    assert len(fragments) == 1
    assert isinstance(fragments[0], JournalMediaFragment)
    assert fragments[0].content["source_kind"] == "facet"
    assert fragments[0].content["unresolved_reason"] == "empty_facet_payload"


def test_render_block_media_facet_metadata_only_payload_uses_fallback_text() -> None:
    graph = StoryGraph()
    block = Block(
        label="start",
        media=[
            {
                "source_kind": "facet",
                "subject": "guide",
                "facet": "look",
                "fallback_text": "No portrait available.",
            }
        ],
    )
    graph.add(block)

    subject = SimpleNamespace(adapt_look_media_spec=lambda **_kw: {"media_role": "avatar_im"})
    fragments = render_block_media(caller=block, ctx=_ctx_with_ns({"guide": subject}))

    assert fragments is not None
    assert len(fragments) == 1
    assert isinstance(fragments[0], ContentFragment)
    assert fragments[0].content == "No portrait available."


@pytest.mark.parametrize("name, role", [("missing.svg", "narrative_im"), ("audio/theme.mp3", "music")])
def test_render_block_media_emits_placeholder_for_unresolved_inventory_without_fallback(
    name: str, role: str,
) -> None:
    graph = StoryGraph()
    block = Block(
        label="start",
        media=[{"name": name, "source_kind": "inventory", "media_role": role}],
    )
    graph.add(block)

    dep = MediaDep(registry=graph, predecessor_id=block.uid, media_id=name, scope="world")
    dep.requirement.resolution_reason = "no_offers"
    metadata = {"alternatives": [{"scope": "world", "accepted": False}]}
    dep.requirement.resolution_meta = metadata
    block.media[0]["dependency_id"] = dep.uid

    fragments = render_block_media(caller=block, ctx=_ctx_with_ns())

    assert fragments is not None
    assert len(fragments) == 1
    assert isinstance(fragments[0], JournalMediaFragment)
    assert fragments[0].fragment_type == "media"
    assert fragments[0].content_format == "json"
    assert fragments[0].scope == "world"
    assert fragments[0].content["name"] == name
    assert fragments[0].content["source_kind"] == "inventory"
    assert fragments[0].content["unresolved_reason"] == "no_offers"
    assert fragments[0].content["resolution_meta"] == metadata

    fragment = fragments[0]
    dto = json.loads(json.dumps(fragment_to_dto(fragment)))
    assert dto["content"] == fragment.content
    assert fragment_from_dto(dto).content == fragment.content
    restored = StructuringHandler.structure(
        Json.deserialize(Json.serialize(fragment.unstructure())),
        kind_map={JournalMediaFragment.__fqn__(): JournalMediaFragment},
    )
    assert restored.content == fragment.content
    payload = media_fragment_to_payload(fragment)
    assert payload["name"] == name
    assert payload["unresolved_reason"] == "no_offers"
    assert payload["resolution_meta"] == metadata
    assert payload["content_format"] == "json"
    assert not {"content", "url", "path", "data"} & payload.keys()


def test_render_block_media_emits_placeholder_for_unresolved_potential_without_fallback() -> None:
    graph = StoryGraph()
    block = Block(
        label="start",
        media=[
            {
                "name": "dream_portrait",
                "source_kind": "potential",
                "kind": "image",
                "media_role": "avatar_im",
                "scope": "story",
                "subject": "guide",
                "facet": "look",
            }
        ],
    )
    graph.add(block)

    fragments = render_block_media(caller=block, ctx=_ctx_with_ns())

    assert fragments is not None
    assert len(fragments) == 1
    assert isinstance(fragments[0], JournalMediaFragment)
    assert fragments[0].fragment_type == "media"
    assert fragments[0].content_format == "json"
    assert fragments[0].media_role == "avatar_im"
    assert fragments[0].scope == "story"
    assert fragments[0].content_type.value == "image"
    assert fragments[0].content == {
        "name": "dream_portrait",
        "source_kind": "potential",
        "unresolved_reason": "unsupported_media_spec",
        "facet": "look",
        "subject": "guide",
    }
