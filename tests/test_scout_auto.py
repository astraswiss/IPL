"""/scout without a link: finds the caller's ongoing match, or answers that there is none."""
import asyncio, os, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t_scout_auto.db")
if os.path.exists("/tmp/t_scout_auto.db"): os.remove("/tmp/t_scout_auto.db")
import bot
import faceit as faceit_mod

MID = "1-e3733c6c-82a4-425c-808f-23cd1b1aa352"
state = {"ongoing": MID, "status": "VOTING"}
details = {"teams": {"faction1": {"roster": [{"player_id": "p1", "nickname": "Fatbardh"}]},
                     "faction2": {"roster": [{"player_id": f"o{i}", "nickname": f"enemy{i}"} for i in range(5)]}}}
async def ongoing(pid): return state["ongoing"]
async def md(m): return dict(details, status=state["status"])
async def pbi(pid): return {"nickname": pid, "games": {"cs2": {"skill_level": 6, "faceit_elo": 1200}}}
async def ps(pid):
    return {"lifetime": {"Matches": "300", "Win Rate %": "50", "Average K/D Ratio": "1.0", "Recent Results": ["1", "0"]},
            "segments": [{"type": "Map", "mode": "5v5", "label": "de_mirage", "stats": {"Matches": "40", "Win Rate %": "60"}}]}
bot.faceit.ongoing_match = ongoing; bot.faceit.match_details = md
bot.faceit.player_by_id = pbi; bot.faceit.player_stats = ps
bot.db.link(1, 111, "p1", "Fatbardh")

out = []
class Resp:
    async def defer(self, **k): out.append(("defer", k))
    async def send_message(self, t, **k): out.append((t, k))
class FU:
    async def send(self, t=None, embed=None, **k): out.append((t, embed))
def inter(uid):
    class I: guild_id = 1; response = Resp(); followup = FU()
    I.user = type("U", (), {"id": uid})()
    return I()

async def main():
    await bot.scout_cmd.callback(inter(111), None)
    t, e = out[-1]
    assert e is not None and "avversari" in e.title and "enemy0" in e.description, out[-1]
    assert "Fatbardh" not in e.description  # own team is not scouted
    print("ongoing ->", e.title)
    state["ongoing"] = None
    await bot.scout_cmd.callback(inter(111), None)
    assert "Non sei in nessuna partita in corso" in out[-1][0]; print(out[-1][0])
    state["ongoing"], state["status"] = MID, "FINISHED"
    await bot.scout_cmd.callback(inter(111), None)
    assert "Non sei in nessuna partita in corso" in out[-1][0]
    await bot.scout_cmd.callback(inter(222), None)
    assert "verificati" in out[-1][0] and out[-1][1].get("ephemeral")
    # with a link it still works on finished matches
    await bot.scout_cmd.callback(inter(222), f"https://www.faceit.com/it/cs2/room/{MID}")
    assert out[-1][1] is not None

    # Faceit.ongoing_match parsing (history first, then the website endpoint)
    f = faceit_mod.Faceit("k")
    async def hist(pid, limit=5): return [{"match_id": "old", "status": "FINISHED"}]
    f.recent_matches = hist
    class R:
        status = 200
        async def json(self, content_type=None): return {"payload": {"ONGOING": [{"id": MID}]}}
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
    class S:
        def __init__(self, **k): pass
        def get(self, url, params=None): assert params == {"userId": "p1"}; return R()
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
    faceit_mod.aiohttp.ClientSession = S
    assert await f.ongoing_match("p1") == MID
    R.json = lambda self, content_type=None: asyncio.sleep(0, {"payload": {}})
    assert await f.ongoing_match("p1") is None
    async def hist2(pid, limit=5): return [{"match_id": "live1", "status": "ONGOING"}]
    f.recent_matches = hist2
    assert await f.ongoing_match("p1") == "live1"
    print("ongoing_match parsing ok")

asyncio.run(main())
