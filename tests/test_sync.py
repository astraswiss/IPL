"""Layout sync: rebuild, then add a room to the layout and sync without deleting anything."""
import asyncio, os, sys, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/test_sync.db")
if os.path.exists("/tmp/test_sync.db"): os.remove("/tmp/test_sync.db")
import bot, discord, server_layout
CHN = server_layout.CH
ids = itertools.count(1000); CH = {}
MSGS = {}
class Author: id = 1
class Msg:
    def __init__(s, content="", interaction=None, chan=None, file=None):
        s.id = next(ids); s.content = content; s.author = Author(); MSGS[s.id] = s
        s.pinned = False; s.interaction_metadata = interaction; s.chan = chan; s.file = file; s.view = None
    async def edit(s, content=None, attachments=None, view=None, **k):
        if content is not None: s.content = content
        if view is not None: s.view = view
        if attachments: s.file = attachments[0].filename
    async def pin(s, reason=None): s.pinned = True
    async def delete(s):
        s.chan.sent.remove(s); MSGS.pop(s.id, None)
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
    async def send(s, content=None, view=None, file=None, **k):
        m = Msg(content or "", chan=s, file=file.filename if file else None); m.view = view; s.sent.append(m); return m
    async def fetch_message(s, mid):
        if mid in MSGS: return MSGS[mid]
        raise discord.NotFound(type("R", (), {"status": 404, "reason": "x"})(), "gone")
    async def history(s, limit=20, oldest_first=True):
        for m in s.sent[:limit]: yield m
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
        s.channels=[Chan("general", s, "text")]; s.emojis=[]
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
    async def create_custom_emoji(s, name, image, reason=None):
        assert image[:4] == b"\x89PNG"
        e = discord.PartialEmoji(name=name, id=900 + len(s.emojis)); s.emojis.append(e); return e
    def get_member(s, u): return None
g = Guild(); u = User()
bot.client.get_channel = lambda i: CH.get(i)
bot.client.get_guild = lambda i: g
bot.client._connection.user = type("U", (), {"id": 1})()
async def main():
    await bot.rebuild_server(g, u, "IPL")
    n0 = len(g.channels); print("after rebuild:", n0, "channels, general gone:", all(c.name != "general" for c in g.channels))
    r = await bot.sync_server(g); print("resync:", bot._report_text(r))
    assert [e.name for e in g.emojis] == ["faceit"], g.emojis   # uploaded once, not twice
    ver = next(c for c in g.text_channels if c.name == CHN["verifica"])
    vmsg = [m for m in ver.sent if m.content][-1]
    assert vmsg.view and str(vmsg.view.verify.emoji).startswith("<:faceit:"), vmsg.view
    # add an event room + a voice room to the layout and an unknown channel to the server
    server_layout.LAYOUT[1][1].append(("eventi", "members_ro", "Tornei e serate"))
    server_layout.LAYOUT.append(("🔊 VOCALI", [("Lobby", "members", None, "voice")]))
    g.channels.append(Chan("random-stuff", g, "text"))
    r = await bot.sync_server(g); print("after adding:", bot._report_text(r))
    assert any(c.name == "eventi" for c in g.text_channels) and any(c.name == "Lobby" for c in g.voice_channels)
    assert any(c.name == "random-stuff" for c in g.channels), "sync must never delete"
    r = await bot.sync_server(g); print("third sync:", bot._report_text(r))
    # change the welcome text in the layout: the existing message must be edited, not duplicated
    server_layout.CONTENT[CHN["benvenuto"]] = "# Nuovo benvenuto in {name}!"
    r = await bot.sync_server(g); print("after text change:", bot._report_text(r))
    welcome = next(c for c in g.text_channels if c.name == CHN["benvenuto"])
    texts = [m for m in welcome.sent if m.content]
    assert len(texts) == 1 and texts[0].content == "# Nuovo benvenuto in IPL!", [m.content for m in welcome.sent]
    # guides in rooms where members write are pinned; read-only rooms are not
    by = {c.name: c for c in g.text_channels}
    assert by["scout"].sent[0].pinned and by[CHN["comandi"]].sent[0].pinned and by[CHN["cerco-compagni"]].sent[0].pinned
    assert not any(m.pinned for m in by[CHN["regole"]].sent)
    assert f"<#{by['scout'].id}>" in by[CHN["comandi"]].sent[0].content
    assert all(any(c.name == v for c in g.voice_channels) for v in ("Lobby", "Ndeshja 1", "Ndeshja 2", "Ndeshja 3"))
    # older server: #scout already holds a bot reply to /scout -> keep it, post and pin a new guide
    class Guild2(Guild): id = 2
    g2 = Guild2(); bot.client.get_guild = lambda i: g2
    server_layout.CONTENT[CHN["benvenuto"]] = server_layout.WELCOME   # the real welcome links #cerco-compagni
    await bot.sync_server(g2)
    by2 = {c.name: c for c in g2.text_channels}
    assert f"<#{by2[CHN['cerco-compagni']].id}>" in [m for m in by2[CHN["benvenuto"]].sent if m.content][0].content
    sc = next(c for c in g2.text_channels if c.name == "scout")
    MSGS.pop(sc.sent[0].id); sc.sent.clear()          # forget the guide: as if the server predates it
    bot.db.c.execute("DELETE FROM content_msgs WHERE channel_id=?", (sc.id,)); bot.db.c.commit()
    old = Msg("Non trovo questa partita su FACEIT.", interaction=object(), chan=sc); sc.sent.append(old)
    await bot.sync_server(g2)
    assert old.content == "Non trovo questa partita su FACEIT.", "a /scout answer must never be overwritten"
    assert len(sc.sent) == 2 and sc.sent[1].pinned and "Si ta përdorësh scout-in" in sc.sent[1].content
    print("pinned guides and /scout replies: OK")
asyncio.run(main())

async def banners():
    w = next(c for c in g.text_channels if c.name == CHN["benvenuto"])
    print("benvenuto order:", [m.file or m.content[:20] for m in w.sent])
    assert w.sent[0].file == "benvenuto.gif" and w.sent[1].content, "banner must be on top"
    lg = next(c for c in g.text_channels if c.name == CHN["league"])
    print("league order:", [m.file or m.content[:25] for m in lg.sent])
    assert not [m for m in lg.sent if m.file == "league.png" and not m.content], "no banner in #league"
    r = await bot.sync_server(g); print("banner resync:", bot._report_text(r))
asyncio.run(banners())

async def banner_added_later():
    # existing server without banners: forget them, remove the images, sync again
    bot.db.c.execute("DELETE FROM banner_msgs"); bot.db.c.commit()
    for c in g.text_channels:
        for m in [m for m in c.sent if m.file and not m.content and c.name != CHN["league"]]:
            await m.delete()
    r = await bot.sync_server(g); print("added later:", bot._report_text(r).splitlines()[0][:90])
    w = next(c for c in g.text_channels if c.name == CHN["benvenuto"])
    assert w.sent[0].file == "benvenuto.gif" and w.sent[-1].content, [m.file or m.content[:10] for m in w.sent]
    # a banner that leaves the layout is deleted from its channel
    server_layout.BANNERS[CHN["regole"]], saved = None, server_layout.BANNERS[CHN["regole"]]
    del server_layout.BANNERS[CHN["regole"]]
    r = await bot.sync_server(g); print("removed:", [x for x in r["fixed"] if "banner" in x])
    rg = next(c for c in g.text_channels if c.name == CHN["regole"])
    assert not [m for m in rg.sent if m.file], "banner must be gone"
    server_layout.BANNERS[CHN["regole"]] = saved
    print("order ok after adding banners later")
asyncio.run(banner_added_later())
