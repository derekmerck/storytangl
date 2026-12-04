"""A called episode reads who invoked it through ``call``: the innermost open call.

Aria donates one conversation to every tavern block. Inside it, ``call.venue`` is
the block it was taken at and ``call.owner`` is Aria, through return, restore and
a context read between steps. Firing her writes to the owner itself, so back at
the venue her offer is shut.
"""
from tangl.core import Selector
from tangl.journal.fragments import ContentFragment
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.story import Action, InitMode, World, invocation
from tangl.vm import Ledger
from tangl.vm.runtime.frame import PhaseCtx


def _world():
    return World.from_script_data(script_data={
        "label": "invoked", "globals": {"text_template": "jinja"},
        "metadata": {"start_at": "inn.bar"},
        "actors": {"aria": {"name": "Aria", "episodes": {"chat": {
            "action_name": "Talk to Aria",
            "offer": {"source_requirement": {"has_tags": ["tavern"]},
                      "availability": [{"expr": "'fired' not in bard.tags"}]},
            "blocks": {
                "message": {"content": "{{ call.owner.name }} sits with you at the {{ call.venue.label }}.",
                            "actions": [{"text": "Fire her", "successor": "parting",
                                         "effects": ["call.owner.tags = call.owner.tags | {'fired'}"]},
                                        {"text": "Show her the map", "successor": "study.map", "return": True},
                                        {"text": "Say goodbye", "successor": "parting"}]},
                "parting": {"content": "She goes back to her stool."},
            },
        }}}},
        "scenes": {"inn": {"tags": ["tavern"], "roles": {"bard": "aria"}, "blocks": {
            "bar": {"content": "The bar.", "actions": [{"text": "Go to the hearth", "successor": "hearth"}]},
            "hearth": {"content": "The hearth."},
        }}, "study": {"blocks": {
            "map": {"content": "The map.", "actions": [{"text": "Fold it away", "successor": "folded"}]},
            "folded": {"content": "Folded."},
        }}},
    })


def _start():
    graph = _world().create_story("invoked", init_mode=InitMode.EAGER).graph
    ledger = Ledger.from_graph(graph, entry_id=graph.initial_cursor_id)
    ledger.resolve_choice(_choice(ledger, "Go to the hearth").uid)
    return ledger


def _choice(ledger, text):
    return next(edge for edge in ledger.cursor.edges_out(Selector(has_kind=Action)) if edge.text == text)


def _talk(ledger):
    return next(edge for edge in ledger.cursor.edges_out(Selector(has_kind=Action)) if edge.offer_id)


def _said(ledger):
    return [f.content for f in ledger.get_journal() if isinstance(f, ContentFragment)]


def test_the_callee_reads_its_venue_and_owner_across_blocks_and_restore():
    ledger = _start()
    ledger.resolve_choice(_talk(ledger).uid, choice_payload={"venue": "not a venue"})
    assert "Aria sits with you at the hearth." in _said(ledger)
    restored = Ledger.structure(Json.deserialize(Json.serialize(ledger.unstructure())))
    between_steps = PhaseCtx(graph=restored.graph, cursor_id=restored.cursor_id,
                             step=restored.step, meta=restored.frame_meta())
    call = invocation(between_steps)
    assert (call.venue.label, call.owner.label, call.args) == ("hearth", "aria", {}), \
        "args are the Action's own payload, never what the client sent"
    restored.resolve_choice(_choice(restored, "Say goodbye").uid)
    assert restored.cursor.label == "hearth", "the conversation returned to where it was taken"
    assert invocation(restored.get_frame()._make_ctx()) is None


def test_a_write_through_call_owner_closes_the_owners_offer_at_the_venue():
    ledger = _start()
    ledger.resolve_choice(_talk(ledger).uid)
    ledger.resolve_choice(_choice(ledger, "Fire her").uid)
    assert ledger.cursor.label == "hearth"
    aria = ledger.graph.find_one(Selector(label="aria"))
    assert "fired" in aria.tags
    assert not _talk(ledger).available(ctx=ledger.get_frame()._make_ctx())


def test_withdrawing_the_offer_mid_call_keeps_the_invocation_until_return():
    """The declarer withdraws its offer while the call it produced is open.

    The call's Action is pinned; so is the declaration it names, so ``call.owner`` and
    ``call.args`` stay what they were when the call was taken, through restore. On
    return both are released and cleaned up like any retired projection.
    """
    from tangl.story.scoped_offers import ScopedActionOffer, withdraw_offer

    ledger = _start()
    talk = _talk(ledger)
    ledger.resolve_choice(talk.uid)
    offer = ledger.graph.get(talk.offer_id)
    withdraw_offer(offer, ctx=ledger.get_frame()._make_ctx())
    restored = Ledger.structure(Json.deserialize(Json.serialize(ledger.unstructure())))
    call = invocation(restored.get_frame()._make_ctx())
    assert (call.venue.label, call.owner.label, call.args) == ("hearth", "aria", {})
    restored.resolve_choice(_choice(restored, "Say goodbye").uid)
    assert restored.cursor.label == "hearth"
    assert restored.graph.get(talk.uid) is None and restored.graph.get(offer.uid) is None
    assert not [edge for edge in restored.cursor.edges_out(Selector(has_kind=Action)) if edge.offer_id]


def test_a_receiver_authored_call_has_no_owner_and_a_jump_has_no_invocation():
    world = World.from_script_data(script_data={
        "label": "plain_call", "metadata": {"start_at": "inn.bar"},
        "scenes": {
            "inn": {"blocks": {"bar": {"content": "The bar.", "actions": [
                {"text": "Ask about the road", "successor": "talk.road", "return": True,
                 "payload": {"topic": "road"}},
                {"text": "Walk over", "successor": "talk.road"}]}}},
            "talk": {"blocks": {"road": {"content": "The road is open.", "actions": [
                {"text": "Nod", "successor": "nod"}]}, "nod": {"content": "You nod."}}},
        },
    })
    for text, expected in (("Ask about the road", ("bar", None, {"topic": "road"})), ("Walk over", None)):
        graph = world.create_story("plain", init_mode=InitMode.EAGER).graph
        ledger = Ledger.from_graph(graph, entry_id=graph.initial_cursor_id)
        ledger.resolve_choice(_choice(ledger, text).uid)
        call = invocation(ledger.get_frame()._make_ctx())
        assert (None if call is None else (call.venue.label, call.owner, call.args)) == expected


def test_nested_calls_see_only_the_innermost():
    ledger = _start()
    ledger.resolve_choice(_talk(ledger).uid)
    ledger.resolve_choice(_choice(ledger, "Show her the map").uid)
    inner = invocation(ledger.get_frame()._make_ctx())
    assert (inner.venue.label, inner.owner) == ("message", None)
    ledger.resolve_choice(_choice(ledger, "Fold it away").uid)
    assert ledger.cursor.label == "message", "the inner call returned into the outer one"
    outer = invocation(ledger.get_frame()._make_ctx())
    assert (outer.venue.label, outer.owner.label) == ("hearth", "aria")
