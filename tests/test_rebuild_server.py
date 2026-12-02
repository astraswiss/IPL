import asyncio, os, sys, itertools
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t16.db")
if os.path.exists("/tmp/t16.db"): os.remove("/tmp/t16.db")
import bot, discord
ids = itertools.count(1000); CH = {}
class Msg:
    def __init__(s): s.id = next(ids)
    async def edit(s, **k): pass
class Role:
    def __init__(s, name, g=None): s.name=name; s.position=1; s.g=g
    def __hash__(s): return id(s)
    async def delete(s, reason=None): s.g.roles.remove(s)
class Chan:
    def __init__(s, name, g, ow=None): s.name=name; s.id=next(ids); s.g=g; s.ow=ow; s.sent=[]; CH[s.id]=s
    async def send(s, content=None, view=None, **k): s.sent.append((content or "")[:45]); return Msg()
    async def fetch_message(s, mid): return Msg()
    async def delete(s, reason=None): s.g.channels.remove(s); CH.pop(s.id, None)
class Perms: administrator=True
class Me:
    guild_permissions=Perms(); top_role=Role("bot")
    def __hash__(s): return 1
class User:
    id=5
    def __init__(s): s.roles=[]
    async def add_roles(s,*r,reason=None): s.roles += list(r)
    async def send(s, t): print("DM:", t.splitlines()[0])
class Guild:
    id=1; name="IPL - Italian Pro League"
    def __init__(s):
        s.roles=[Role("@everyone", s), Role("🔔 10man", s), Role("FACEIT Level 7", s)]; s.default_role=s.roles[0]; s.me=Me()
        s.channels=[Chan("general", s), Chan("old-stuff", s)]
    @property
    def categories(s): return []
    @property
    def text_channels(s): return [c for c in s.channels]
    async def create_category(s, name, reason=None): c=Chan(name, s); s.channels.append(c); return c
    async def create_text_channel(s, name, category, topic=None, overwrites=None, reason=None):
        c=Chan(name, s, overwrites); s.channels.append(c); return c
    async def create_role(s, name, colour=None, hoist=False, permissions=None, mentionable=False, reason=None):
        r=Role(name, s); s.roles.append(r); return r
    async def edit_role_positions(s, positions, reason=None): pass
    def get_member(s, u): return None
g = Guild(); u = User()
bot.client.get_channel = lambda i: CH.get(i)
bot.discord.utils.get = lambda it, **kw: next((x for x in it if all(getattr(x,k)==v for k,v in kw.items())), None)
async def main():
    s = await bot.rebuild_server(g, u, "IPL")
    print(s.splitlines()[0]); print(s.splitlines()[1])
    print("old channels gone:", not any(c.name in ("general","old-stuff") for c in g.channels))
    print("roles:", [r.name for r in g.roles])
    print("founder roles:", [r.name for r in u.roles])
    for n in ["benvenuto","verifica","premi","league","classifica-elo","staff-chat"]:
        c = next(c for c in g.channels if c.name==n); print(f"{n:15}", c.sent)
    print("report channel = partite:", bot.db.channel(1) == next(c.id for c in g.channels if c.name=="partite"))
    s = await bot.rebuild_server(g, u, "IPL")
    print("rerun channels:", len(g.channels), "roles:", len(g.roles))
asyncio.run(main())
