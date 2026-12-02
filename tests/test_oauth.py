import asyncio, os, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t15.db",
                  FACEIT_CLIENT_ID="cid", PUBLIC_URL="https://pi.example.ts.net")
if os.path.exists("/tmp/t15.db"): os.remove("/tmp/t15.db")
import bot, oauth
from aiohttp.test_utils import TestClient, TestServer
from urllib.parse import urlparse, parse_qs
async def disc(): return {"authorization_endpoint":"https://accounts.faceit.com/auth","token_endpoint":"x","userinfo_endpoint":"y","scopes_supported":["openid","profile","email"]}
oauth._discovery = disc
async def exch(code, ver): return {"player_id":"pid-real-donk","nickname":"donk666"}
oauth._exchange = exch
class Role:
    def __init__(s,n): s.name=n; s.position=1
member_role = Role("✅ Membro")
class Member:
    id=42; nick=None
    def __init__(s): s.roles=[]
    async def add_roles(s,*r,reason=None): s.roles+=list(r)
    async def edit(s, nick=None, reason=None): s.nick=nick
m = Member()
class G:
    id=1; owner_id=7; roles=[member_role]
    def get_member(s,u): return m
bot.client.get_guild = lambda g: G()
async def pbi(pid): return {"nickname":"donk666","games":{"cs2":{"skill_level":10}}}
async def rm(pid, limit=5): return [{"match_id":"m0"}]
bot.faceit.player_by_id=pbi; bot.faceit.recent_matches=rm
bot.db.link(1, 99, "pid-real-donk", "donk666")   # an impostor linked donk earlier
async def main():
    print("enabled:", oauth.enabled(), oauth.redirect_uri())
    url = await oauth.login_url(1, 42)
    q = parse_qs(urlparse(url).query); print("auth url params:", sorted(q), q["scope"], q["redirect_uri"])
    app = oauth.make_app(bot.on_faceit_verified)
    async with TestClient(TestServer(app)) as c:
        r = await c.get(f"/faceit/callback?code=abc&state={q['state'][0]}"); t = await r.text()
        print("page:", "Verificato" in t, "| member role:", [x.name for x in m.roles], "| nick:", m.nick)
        print("owner now:", bot.db.owner_of(1, "pid-real-donk"))
        r = await c.get(f"/faceit/callback?code=abc&state={q['state'][0]}"); print("reuse state:", "scaduto" in await r.text())
asyncio.run(main())
