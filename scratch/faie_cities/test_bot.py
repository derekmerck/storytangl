"""Bot parity: a reader and a bot reach the same assignment through the same Service."""
from itertools import permutations
from pathlib import Path
from uuid import UUID
import pytest
from tangl.core import Selector
from tangl.journal.fragments import ChoiceFragment, ContentFragment
from tangl.persistence import PersistenceManagerFactory
from tangl.service import ServiceManager, world_registry
from tangl.service.response import DirectEdgeRequest
from tangl.story import World
W = Path(__file__).parent / "worlds"

class Client:
    """Everything here is client-side: choice text, prose, and info tables. No graph."""
    def __init__(s, tmp, mp):
        mp.syspath_prepend(str(W / "faie_spike")); mp.setattr(world_registry, "get_world_dirs", lambda: [W])
        world_registry.clear_discovered_world_registries(); World.clear_instances()
        s.svc = ServiceManager(PersistenceManagerFactory.json_file(base_path=tmp))
        s.user = UUID(s.svc.create_user(secret="x").details["user_id"])
        s.env = s.svc.create_story(user_id=s.user, world_id="faie_spike"); s.clicks = s.asks = 0
        for t in ["Count them"] + ["Take one out"] * 3: s.click(t)
        s.clicks = 0
    def click(s, text, payload=None):
        c = next(f for f in s.env.fragments if isinstance(f, ChoiceFragment) and f.text == text)
        s.env = s.svc.resolve_choice(user_id=s.user, request=DirectEdgeRequest(edge_id=c.edge_id, payload=payload)); s.clicks += 1
    def ask(s, channel):
        s.asks += 1
        v = s.svc.get_story_info(user_id=s.user, channels=[channel]).sections[0].value
        return [dict(zip(v.columns, r)) for r in v.rows]
    def prose(s): return " ".join(str(f.content) for f in s.env.fragments if isinstance(f, ContentFragment))
    def posts(s): return {r["key"]: r["post"] for r in s.ask("mews-roster")}

BEST = {"faie_0": "corsairs", "faie_1": "workshop", "faie_2": "idle"}

def reader(c):
    c.click("Attend faie_0"); c.click("To the corsairs"); c.click("Attend faie_1"); c.click("To the workshop")

def bot(c):
    crew, jobs = c.ask("mews-roster"), c.ask("mews-facilities")
    best = max(permutations(crew, len(jobs)), key=lambda team: sum(f[j["uses"]] for f, j in zip(team, jobs)))
    c.click("Post the week's orders", {"orders": {f["key"]: j["facility"] for f, j in zip(best, jobs)}})

def test_reader_and_bot_reach_the_same_assignment(tmp_path, monkeypatch):
    cost = {}
    for play in (reader, bot):
        c = Client(tmp_path / play.__name__, monkeypatch); play(c); cost[play.__name__] = (c.clicks, c.asks)
        rows = c.ask("mews-roster"); assert {r["key"]: r["post"] for r in rows} == BEST
        cost[play.__name__] += ([r["name"] for r in rows],)
    print("clicks, asks, names:", cost)
    assert cost["bot"][2] == ["unnamed"] * 3 and cost["reader"][2][0] != "unnamed"

def test_prose_and_channel_agree(tmp_path, monkeypatch):
    c = Client(tmp_path, monkeypatch); bot(c)
    for r in c.ask("mews-roster"):
        assert f"{r['key']} ({r['name']}): craft {r['craft']}, wings {r['wings']}, {r['post']}." in c.prose()

def test_a_bad_bundle_changes_nothing(tmp_path, monkeypatch):
    c = Client(tmp_path, monkeypatch); before = c.posts()
    for orders in ({"faie_0": "workshop", "faie_1": "workshop"}, {"faie_0": "workshop", "faie_9": "corsairs"}):
        with pytest.raises(Exception): c.click("Post the week's orders", {"orders": orders})
        assert c.posts() == before
