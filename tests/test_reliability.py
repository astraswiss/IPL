import asyncio, os, sys, time, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t18.db", BACKUP_DIR="/tmp/t18bk")
for p in ["/tmp/t18.db"]: 
    if os.path.exists(p): os.remove(p)
shutil.rmtree("/tmp/t18bk", ignore_errors=True)
import bot, faceit as fm
# backup
bot.db.link(1,5,"p","n"); asyncio.run(bot.daily_backup.coro()); print("backup:", os.listdir("/tmp/t18bk"))
# leaver filter
class G:
    id=1; name="g"; chunked=True
    def get_member(s,u): return None
print("still_member when left:", bot.still_member(G(),5))
G.chunked=False; print("unknown list -> keep:", bot.still_member(G(),5))
# retry on 429
calls={"n":0}
class R:
    def __init__(s,st): s.status=st; s.headers={"Retry-After":"0"}
    async def __aenter__(s): return s
    async def __aexit__(s,*a): pass
    async def json(s): return {"ok":1}
    async def text(s): return ""
class S:
    closed=False
    def get(s,url,params=None):
        calls["n"]+=1; return R(429 if calls["n"]<3 else 200)
f=fm.Faceit("k"); f._session=S()
orig=asyncio.sleep
async def fast(t): await orig(0)
fm.asyncio.sleep=fast
print("after 429s:", asyncio.run(f._get("/x")), "calls:", calls["n"])
