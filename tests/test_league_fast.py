"""League points come straight from the match history (before the report), in the month the
match finished, never twice; month end posts to #storico-league and DMs the founder."""
import asyncio, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t_fast.db")
if os.path.exists("/tmp/t_fast.db"): os.remove("/tmp/t_fast.db")
import bot
from server_layout import CH
G = 1
bot.db.link(G, 100, "p1", "Anna"); bot.db.link(G, 200, "p2", "Beppe"); bot.db.link(G, 300, "p3", "Carlo")
def item(mid, winner, finished_at, f1=("p1", "p2"), f2=("x1", "p3")):
    return {"match_id": mid, "status": "FINISHED", "finished_at": finished_at,
            "results": {"winner": winner},
            "teams": {"faction1": {"players": [{"player_id": p} for p in f1]},
                      "faction2": {"players": [{"player_id": p} for p in f2]}}}
def pts(month): return {u: (p, w, l) for u, p, w, l in bot.db.league_table(G, month)}
now = int(time.time()); month = time.strftime("%Y-%m")
# win for faction1 (Anna + Beppe), loss for Carlo on the other side
assert bot.award_from_history(G, item("m1", "faction1", now))
assert pts(month) == {100: (15, 1, 0), 200: (15, 1, 0), 300: (0, 0, 1)}, pts(month)
# same match again (another member's history, or the report later): nothing changes
assert not bot.award_from_history(G, item("m1", "faction1", now))
key = bot.stack_key("m1", [200, 100])
assert not bot.db.league_award(G, key, month, [100, 200], True, 15)
assert pts(month)[100] == (15, 1, 0)
# no winner yet (cancelled / not ready): nothing
assert not bot.award_from_history(G, item("m2", "", now))
# match that finished at 23:55 on the last day of last month, noticed after midnight
t = time.mktime(time.strptime(time.strftime("%Y-%m-01"), "%Y-%m-%d")) - 300
prev = time.strftime("%Y-%m", time.localtime(t))
assert bot.award_from_history(G, item("m3", "faction2", t))
assert pts(prev)[300] == (15, 1, 0) and pts(month)[300] == (0, 0, 1), (pts(prev), pts(month))
# month end: #premi, #storico-league and a DM to the founder
sent = {}
class Ch:
    def __init__(s, n): s.name = n
    async def send(s, content=None, file=None, **k):
        sent.setdefault(s.name, []).append((content, file.filename if file else None, file.fp.read()[:4] if file else None))
class Owner:
    async def send(s, content=None, file=None, **k):
        sent.setdefault("dm", []).append((content, file.filename, file.fp.read()[:4]))
class Guild:
    id = G; name = "IPL"; chunked = False; owner = Owner(); owner_id = 1
    text_channels = [Ch(CH["premi"]), Ch(CH["storico-league"])]
    def get_member(s, u): return None
bot.db.set_channel(G, 99)
bot.client.get_channel = lambda c: Ch(CH["partite"])
bot.client.get_guild = lambda g: Guild()
asyncio.run(bot.league_month_end.coro())
assert sent[CH["premi"]][0][2] == b"\x89PNG" and "mbaroi" in sent[CH["premi"]][0][0]
assert sent[CH["storico-league"]][0][1] == f"league-{prev}.png" and sent[CH["storico-league"]][0][2] == b"\x89PNG"
assert sent["dm"][0][2] == b"\x89PNG" and "Carlo · 15 pikë" in sent["dm"][0][0], sent["dm"]
print("fast league + archive ok")
