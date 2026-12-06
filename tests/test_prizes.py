"""#premi: podium image attached to the bot's text, refreshed only when something changes."""
import asyncio, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t_prizes.db")
if os.path.exists("/tmp/t_prizes.db"): os.remove("/tmp/t_prizes.db")
import bot
from server_layout import CH
G = 1
edits = []
class Msg:
    id = 77
    async def edit(self, content="keep", attachments=None, **k):
        assert content is None, "the #premi message is image only"
        f = attachments[0]; data = f.fp.read(); edits.append((f.filename, data))
sent = []
class Chan:
    id = 55; name = CH["premi"]
    async def fetch_message(self, mid):
        if mid != 77: raise bot.discord.NotFound(type("R", (), {"status": 404, "reason": "x"})(), "gone")
        return Msg()
    async def send(self, file=None, **k):
        sent.append(file.filename); return Msg()
class Guild:
    id = G; name = "IPL"; chunked = False; text_channels = [Chan()]
    def get_member(self, u): return None
g = Guild()
bot.db.set_content_msg(G, 55, 77, "h")
for uid, pid, nick in [(1, "a", "Anna"), (2, "b", "Beppe")]:
    bot.db.link(G, uid, pid, nick)
month = time.strftime("%Y-%m")
async def main():
    await bot.update_prize_board(g)
    assert len(edits) == 1 and edits[0][0] == "premi.png" and edits[0][1][:4] == b"\x89PNG"
    open("/tmp/premi.png", "wb").write(edits[0][1])
    await bot.update_prize_board(g)
    assert len(edits) == 1, "unchanged: no re-upload"
    bot.db.league_award(G, "m1:1", month, [1], True, 15)
    await bot.update_prize_board(g)
    assert len(edits) == 2, "podium changed: new image"
    # message deleted by hand: a new one is posted and remembered
    bot.db.set_content_msg(G, 55, 999, "h"); bot.prize_sig.clear()
    await bot.update_prize_board(g)
    assert sent == ["premi.png"] and bot.db.content_msg(G, 55)[0] == 77
asyncio.run(main())
assert all(os.path.exists(os.path.join(bot.PRIZE_DIR, f"{p['place']}.png")) for p in bot.server_layout.PRIZE_LIST)
# 2 Dec -> 29 days left, last day -> 0
assert bot.days_left_in_month(time.mktime((2026, 12, 2, 12, 0, 0, 0, 0, -1))) == 29
assert bot.days_left_in_month(time.mktime((2026, 12, 31, 23, 0, 0, 0, 0, -1))) == 0
assert bot.days_left_in_month(time.mktime((2027, 2, 27, 9, 0, 0, 0, 0, -1))) == 1
print("prizes ok")
