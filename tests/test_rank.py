"""/rank: private answer with league position, points, gap to the next player and elo position."""
import asyncio, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/test_rank.db")
if os.path.exists("/tmp/test_rank.db"): os.remove("/tmp/test_rank.db")
import bot
G = 1
for uid, pid, nick in [(1, "a", "Anna"), (2, "b", "Beppe"), (3, "c", "Carlo")]:
    bot.db.link(G, uid, pid, nick)
month = time.strftime("%Y-%m")
bot.db.league_award(G, "m1:A", month, [1, 2], True, 15)
bot.db.league_award(G, "m2:A", month, [1], True, 15)
bot.elo_ranking[G] = [(2, 2100), (1, 1900), (3, 1500)]
class Guild:
    id = G; name = "IPL"; chunked = False
    def get_member(self, u): return None
out = []
class Resp:
    async def defer(self, **k): out.append(("defer", k))
class FU:
    async def send(self, t, **k): out.append((t, k))
class Member:
    def __init__(self, uid, name): self.id = uid; self.display_name = name
def inter(uid):
    class I: guild_id = G; guild = Guild(); response = Resp(); followup = FU()
    I.user = type("U", (), {"id": uid})()
    return I()
async def main():
    for uid in (1, 2, 3, 99):
        await bot.rank.callback(inter(uid))
        text, kw = out[-1]
        assert kw.get("ephemeral"), "must be private"
        print(f"--- user {uid}\n{text}")
    assert "1° su 2" in out[1][0] and "30 punti" in out[1][0]
    assert "Ti mancano **16 punti**" in out[3][0]
    assert "nessuna partita" in out[5][0] and "3° su 3" in out[5][0]
    assert "verificati" in out[7][0]
    # /rank utente: someone else's position
    await bot.rank.callback(inter(3), Member(2, "BeppeDiscord"))
    text, kw = out[-1]; print(f"--- user 3 looks at 2\n{text}")
    assert kw.get("ephemeral") and "Le classifiche di Beppe" in text and "Gli mancano **16 punti**" in text
    await bot.rank.callback(inter(1), Member(99, "Zio"))
    assert "Zio non ha ancora collegato FACEIT" in out[-1][0]
    await bot.rank.callback(inter(1), Member(1, "Anna"))
    assert "Le tue classifiche" in out[-1][0]
asyncio.run(main())
