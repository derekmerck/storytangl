from collections import Counter
from pathlib import Path
import pytest
from tangl.core import Selector
from tangl.persistence.serializers import JsonSerializationHandler as Json
from tangl.service.world_registry import WorldRegistry
from tangl.story import Action, InitMode, World
from tangl.vm import Ledger

@pytest.fixture(params=[InitMode.EAGER, InitMode.LAZY], ids=["eager","lazy"])
def ledger(request, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent/"worlds"/"faie_spike"))
    World.clear_instances()
    w = WorldRegistry([Path(__file__).parent/"worlds"]).get_world("faie_spike")
    g = w.create_story("s", init_mode=request.param).graph
    return Ledger.from_graph(g, entry_id=g.initial_cursor_id)

def go(l, *texts):
    for t in texts:
        l.resolve_choice(next(e for e in l.cursor.edges_out(Selector(has_kind=Action)) if e.text == t).uid)
def texts(l):
    ctx = l.get_frame()._make_ctx()
    return [e.text for e in l.cursor.edges_out(Selector(has_kind=Action)) if e.available(ctx=ctx)]
def rt(l): return Ledger.structure(Json.deserialize(Json.serialize(l.unstructure())))
nm=lambda f: f.personal_name and f.personal_name.forms()['full']
def P(l):
    from faie_spike.domain import catcher; return catcher(l.graph)
def total(l): return P(l).pool + len(P(l).kept())

def test_promote_two_name_mark_and_restore(ledger):
    l = ledger; go(l, "Count them", "Take one out", "Take one out")
    assert (P(l).pool, len(P(l).kept())) == (38, 2)
    assert {"Attend faie_0", "Attend faie_1"} <= set(texts(l))
    go(l, "Attend faie_0", "Hobble her", "Put her back")
    assert l.cursor.label == "mews"
    l = rt(l); go(l, "Attend faie_1")
    a, b = sorted(P(l).kept(), key=lambda f: f.label)
    print(nm(a), "|", nm(b)); assert a.hobbled and not b.hobbled and total(l) == 40

def test_demotion_conserves_count_and_hides_mark_from_the_census(ledger):
    l = ledger; go(l, "Count them", "Take one out", "Attend faie_0", "Hobble her")
    census = lambda: Counter("hobbled" if f.hobbled else "whole" for f in P(l).kept())
    assert census() == {"hobbled": 1}; her = P(l).kept()[0].uid
    go(l, "You are done with this one")
    assert (P(l).pool, census()) == (40, Counter()) and "Attend faie_0" not in texts(l)
    l = rt(l); assert l.graph.get(her).hobbled, "the graph still knows; no holder does"

def test_replay_mints_the_same_individual(ledger):
    l = ledger; go(l, "Count them"); step = l.step
    go(l, "Take one out", "Attend faie_0"); f = P(l).kept()[0]; before = (f.uid, nm(f))
    l.rollback_to_step(step, reason="replay")
    assert P(l).pool == 40 and not P(l).kept()
    go(l, "Take one out", "Attend faie_0"); f = P(l).kept()[0]
    print(before, nm(f)); assert f.uid == before[0]; assert nm(f) == before[1]

def test_a_failed_second_leg_restores_the_count(ledger):
    l = ledger; go(l, "Count them"); m = l.cursor
    with pytest.raises(RuntimeError): P(l).promote(m, fail=True)
    assert P(l).pool == 40 and not P(l).kept()

def test_scale(ledger):
    import time
    l = ledger; go(l, "Count them"); ts=[]
    for _ in range(30):
        t=time.perf_counter(); go(l, "Take one out"); ts.append(time.perf_counter()-t)
    print("per-promotion s first/last", round(ts[0],3), round(ts[-1],3)); assert total(l)==40

def test_two_walks_agree_for_the_ledger_and_the_herald_but_not_for_the_graph(ledger):
    """Observation classes over walks: untouched / hobbled and kept / hobbled and folded back."""
    from faie_spike.domain import Faie
    l = ledger; go(l, "Count them"); step = l.step
    def look():
        kept = P(l).kept()
        return {"economy": total(l), "herald": (len(kept), sum(f.hobbled for f in kept)),
                "graph": sum(f.hobbled for f in l.graph.find_all(Selector(has_kind=Faie)))}
    untouched = look()
    go(l, "Take one out", "Attend faie_0", "Hobble her", "Put her back"); kept = look()
    l.rollback_to_step(step, reason="replay")
    go(l, "Take one out", "Attend faie_0", "Hobble her", "You are done with this one"); folded = look()
    assert untouched["economy"] == kept["economy"] == folded["economy"]
    assert untouched["herald"] == folded["herald"] != kept["herald"]
    assert untouched["graph"] == 0 and kept["graph"] == folded["graph"] == 1

def test_the_folded_can_be_drawn_again(ledger):
    """Forty creatures are forty identities, and folding her back is itself on her record."""
    l = ledger; go(l, "Count them", "Take one out", "Attend faie_0", "Hobble her", "You are done with this one")
    her = l.graph.find_one(Selector(label="faie_0")); uid, name = her.uid, nm(her)
    assert (her.pooled, her.folded, her.hobbled) == (True, 1, True)
    l = rt(l); draws = 0
    while uid not in {f.uid for f in P(l).kept()}:
        go(l, "Take one out"); draws += 1
        assert draws <= 40, "she is one of the forty"
    print("drawn again after", draws); assert "Attend faie_0" in texts(l)
    go(l, "Attend faie_0"); her = l.graph.get(uid)
    assert (nm(her), her.hobbled, her.pooled, her.folded) == (name, True, False, 1) and "Hobble her" not in texts(l)
    go(l, "Put her back")
    while P(l).pool: go(l, "Take one out")
    assert (P(l).minted, len(P(l).kept()), total(l)) == (40, 40, 40) and "Take one out" not in texts(l)
