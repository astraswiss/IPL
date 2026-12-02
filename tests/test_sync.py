"""Layout sync: rebuild, then add a room to the layout and sync without deleting anything."""
import asyncio, os, sys, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/test_sync.db")
if os.path.exists("/tmp/test_sync.db"): os.remove("/tmp/test_sync.db")
import bot, discord, server_layout
ids = itertools.count(1000); CH = {}
MSGS = {}
class Author: id = 1
class Msg:
    def __init__(s, content=""):
        s.id = next(ids); s.content = content; s.author = Author(); MSGS[s.id] = s
    async def edit(s, content=None, **k):
        if content is not None: s.content = content
class Colour:
    def __init__(s, v): s.value = v
class Role:
    def __init__(s, name, g, perms=None, hoist=False, colour=0):
        s.name=name; s.position=1; s.g=g; s.id=next(ids); s.permissions=perms or discord.Permissions(); s.hoist=hoist; s.colour=Colour(colour)
    def __hash__(s): return s.id
    async def delete(s, reason=None): s.g.roles.remove(s)
    async def edit(s, permissions=None, hoist=None, colour=None, reason=None):
        s.permissions=permissions; s.hoist=hoist; s.colour=Colour(colour.value)
class Chan:
    def __init__(s, name, g, kind, cat=None, ow=None, topic=None):
        s.name=name; s.id=next(ids); s.g=g; s.kind=kind; s.category_id=cat.id if cat else None
        s.overwrites=ow or {}; s.topic=topic; s.sent=[]; s.edits=0; CH[s.id]=s
    async def send(s, content=None, view=None, **k):
        m = Msg(content or ""); s.sent.append(m); return m
    async def fetch_message(s, mid):
        if mid in MSGS: return MSGS[mid]
        raise discord.NotFound(type("R", (), {"status": 404, "reason": "x"})(), "gone")
    async def delete(s, reason=None): s.g.channels.remove(s); CH.pop(s.id, None)
    async def edit(s, category=None, overwrites=None, topic=None, reason=None):
        s.edits += 1
        if category: s.category_id = category.id
        if overwrites is not None: s.overwrites = overwrites
        if topic: s.topic = topic
class Perms: administrator=True
class Me:
    guild_permissions=Perms(); top_role=None; id=1
    def __hash__(s): return 1
class User:
    id=5
    def __init__(s): s.roles=[]
    async def add_roles(s,*r,reason=None): s.roles += list(r)
class Guild:
    id=1; name="IPL"
    def __init__(s):
        s.me=Me(); s.me.top_role=Role("bot", s); s.roles=[Role("@everyone", s)]; s.default_role=s.roles[0]
        s.channels=[Chan("general", s, "text")]
    categories = property(lambda s: [c for c in s.channels if c.kind == "cat"])
    text_channels = property(lambda s: [c for c in s.channels if c.kind == "text"])
    voice_channels = property(lambda s: [c for c in s.channels if c.kind == "voice"])
    async def create_category(s, name, position=None, reason=None): c=Chan(name, s, "cat"); s.channels.append(c); return c
    async def create_text_channel(s, name, category, topic=None, overwrites=None, reason=None):
        c=Chan(name, s, "text", category, overwrites, topic); s.channels.append(c); return c
    async def create_voice_channel(s, name, category, overwrites=None, user_limit=0, reason=None):
        c=Chan(name, s, "voice", category, overwrites); s.channels.append(c); return c
    async def create_role(s, name, colour=None, hoist=False, permissions=None, mentionable=False, reason=None):
        r=Role(name, s, permissions, hoist, colour.value if colour else 0); s.roles.append(r); return r
    async def edit_role_positions(s, positions, reason=None): pass
    def get_member(s, u): return None
g = Guild(); u = User()
bot.client.get_channel = lambda i: CH.get(i)
bot.client.get_guild = lambda i: g
bot.client._connection.user = type("U", (), {"id": 1})()
async def main():
    await bot.rebuild_server(g, u, "IPL")
    n0 = len(g.channels); print("after rebuild:", n0, "channels, general gone:", all(c.name != "general" for c in g.channels))
    r = await bot.sync_server(g); print("resync:", bot._report_text(r))
    # add an event room + a voice room to the layout and an unknown channel to the server
    server_layout.LAYOUT[1][1].append(("eventi", "members_ro", "Tornei e serate"))
    server_layout.LAYOUT.append(("🔊 VOCALI", [("Lobby", "members", None, "voice")]))
    g.channels.append(Chan("random-stuff", g, "text"))
    r = await bot.sync_server(g); print("after adding:", bot._report_text(r))
    assert any(c.name == "eventi" for c in g.text_channels) and any(c.name == "Lobby" for c in g.voice_channels)
    assert any(c.name == "random-stuff" for c in g.channels), "sync must never delete"
    r = await bot.sync_server(g); print("third sync:", bot._report_text(r))
    # change the welcome text in the layout: the existing message must be edited, not duplicated
    server_layout.CONTENT["benvenuto"] = "# Nuovo benvenuto in {name}!"
    r = await bot.sync_server(g); print("after text change:", bot._report_text(r))
    welcome = next(c for c in g.text_channels if c.name == "benvenuto")
    assert len(welcome.sent) == 1 and welcome.sent[0].content == "# Nuovo benvenuto in IPL!", welcome.sent
asyncio.run(main())
