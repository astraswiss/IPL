"""FACEIT match reports for Discord servers.

Commands:
  /setup           (admin) post the "Link FACEIT" button message
  /link nickname [user]  link your FACEIT account (admins can link others)
  /unlink [user]   unlink (admins can unlink others)
  /channel         (admin) set the channel for match reports
  /last            show the report of your latest match now
"""
import asyncio
import logging
import os
import time

import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

from badges import badges_for
from card import render_card, render_leaderboard, render_league
from db import DB
import oauth
import scout
import server_layout
import smurf
from roles import apply_level, ensure_roles, role_name
from faceit import Faceit, FaceitError, parse_stats
load_dotenv()
DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]
FACEIT_API_KEY = os.environ["FACEIT_API_KEY"]
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "120"))
# How long to keep retrying a match whose stats FACEIT hasn't published yet.
STATS_RETRY_SECONDS = 20 * 60

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")

db = DB(os.environ.get("DB_PATH", "bot.db"))
faceit = Faceit(FACEIT_API_KEY)

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)


WAIT = "wait"  # stats not ready yet
LEAGUE_WIN, LEAGUE_LOSS = 15, -9


async def build_report(guild_id: int, match_id: str):
    """Returns kwargs for channel.send() (mentions, PNG card, link button),
    WAIT if the data isn't ready yet, or None if there is nothing to post."""
    raw = await faceit.match_stats(match_id)
    m = parse_stats(raw)
    if not m:
        return WAIT
    linked = {pid: uid for uid, pid, _ in db.guild_links(guild_id)}
    ours = [dict(p, user_id=linked[pid], player_id=pid) for pid, p in m["players"].items() if pid in linked]
    if not ours:
        return None

    everyone = list(m["players"].values())
    for pid, p in m["players"].items():
        p["badges"] = badges_for(p, everyone)
        p["linked"] = pid in linked
        p["player_id"] = pid
    # Strict smurf check on everyone who isn't a server member
    others = [p for p in everyone if not p["linked"]]
    results = await asyncio.gather(*(smurf.check(faceit, p["player_id"], p["kd"]) for p in others))
    smurfs = []
    for p, ev in zip(others, results):
        if ev:
            p["badges"] = [("SMURF?", (255, 64, 129))] + p["badges"]
            smurfs.append((p, ev))
    # Our team first. If linked players are on both teams, use the first one's side.
    our_team = ours[0]["team_id"]
    team_ids = [our_team] + [t for t in m["teams"] if t != our_team]
    teams = []
    for tid in team_ids:
        members = sorted((p for p in everyone if p["team_id"] == tid), key=lambda x: x["kills"], reverse=True)
        teams.append({"score": m["teams"].get(tid, {}).get("score", 0), "players": members})
    won = ours[0]["won"]
    mvp = max(everyone, key=lambda p: p["adr"] + p["kd"] * 30 + p["mvps"] * 3)["nickname"]
    score = " / ".join(str(t["score"]) for t in teams)
    png = render_card({"map": m["map"], "score": score, "won": won}, teams, mvp)

    view = discord.ui.View()
    view.add_item(discord.ui.Button(
        label="Match room", style=discord.ButtonStyle.link,
        url=f"https://www.faceit.com/en/cs2/room/{match_id}",
    ))
    content = " ".join(f"<@{p['user_id']}>" for p in ours)
    for p, ev in smurfs:
        content += (
            f"\n🕵️ **Probable smurf: {p['nickname']}** — {ev['matches']} FACEIT matches, "
            f"level {ev['level']}, {ev['winrate']:.0f}% wins, avg K/D {ev['avg_kd']:.2f} "
            f"(this match {ev['match_kd']:.2f}) · <https://www.faceit.com/en/players/{p['nickname']}>"
        )
    # Stacks: server members playing together in the same team earn league points
    stacks = []
    need = db.min_stack(guild_id)
    for tid in m["teams"]:
        members = [p for p in everyone if p["team_id"] == tid and p["linked"]]
        if members and len(members) >= need:
            won_t = members[0]["won"]
            stacks.append({"key": f"{match_id}:{tid}", "won": won_t,
                           "user_ids": [linked[p["player_id"]] for p in members]})
            pts = LEAGUE_WIN if won_t else LEAGUE_LOSS
            who = ", ".join(p["nickname"] for p in members)
            content += f"\n🏅 League: **{pts:+d}** for {who}"
    opponents = [p for p in everyone if p["team_id"] != our_team]
    return {
        "meta": {"map": m["map"], "opponents": [(p["player_id"], p["nickname"]) for p in opponents],
                 "stacks": stacks},
        "content": content,
        "file": discord.File(png, filename=f"match-{match_id}.png"),
        "view": view,
    }


# (guild_id, match_id) -> time first seen. Matches waiting for stats before posting.
pending: dict[tuple[int, str], float] = {}
live_test_seen: dict[str, tuple] = {}


async def process_pending():
    now = time.time()
    for key, first_seen in list(pending.items()):
        guild_id, match_id = key
        waited = now - first_seen
        channel_id = db.channel(guild_id)
        channel = client.get_channel(channel_id) if channel_id else None
        if channel is None or db.is_posted(guild_id, match_id):
            pending.pop(key, None)
            continue
        try:
            report = await build_report(guild_id, match_id)
        except FaceitError as ex:
            log.warning("stats failed %s: %s", match_id, ex)
            continue
        if report == WAIT:
            if waited > STATS_RETRY_SECONDS:
                log.warning("giving up on %s: stats never arrived", match_id)
                pending.pop(key, None)
            continue
        pending.pop(key, None)
        if report and db.mark_posted(guild_id, match_id):
            meta = report.pop("meta", {})
            month = time.strftime("%Y-%m")
            for st in meta.get("stacks", []):
                db.league_award(guild_id, st["key"], month, st["user_ids"], st["won"],
                                LEAGUE_WIN if st["won"] else LEAGUE_LOSS)
            await channel.send(**report)
            asyncio.create_task(watch_opponents(guild_id, match_id, meta))
            asyncio.create_task(_safe_leaderboard(guild_id))
            guild_obj = client.get_guild(guild_id)
            if guild_obj and meta.get("stacks"):
                try:
                    await update_league_board(guild_obj)
                except Exception:
                    log.exception("league board refresh failed in %s", guild_id)


@tasks.loop(seconds=POLL_SECONDS)
async def poll():
    for player_id in db.all_player_ids():
        try:
            matches = await faceit.recent_matches(player_id, limit=5)
        except FaceitError as ex:
            log.warning("history failed for %s: %s", player_id, ex)
            continue
        # LIVE TEST: log what FACEIT returns for the newest match whenever it changes,
        # to find out if ongoing matches show up in the history.
        if matches:
            top = matches[0]
            sig = (top.get("match_id"), top.get("status"))
            if live_test_seen.get(player_id) != sig:
                live_test_seen[player_id] = sig
                log.info(
                    "LIVE-TEST %s: newest match %s status=%s started_at=%s finished_at=%s",
                    player_id[:8], top.get("match_id"), top.get("status"),
                    top.get("started_at"), top.get("finished_at"),
                )
        finished = [x for x in matches if x.get("status", "").upper() == "FINISHED"]
        if not finished:
            continue
        last = db.last_seen(player_id)
        new = []
        for x in finished:  # newest first
            if x["match_id"] == last:
                break
            new.append(x["match_id"])
        db.set_last_seen(player_id, finished[0]["match_id"])
        if last is None:
            continue  # first run for this player: don't spam old matches
        for match_id in reversed(new):
            for guild_id in db.guilds_for_player(player_id):
                pending.setdefault((guild_id, match_id), time.time())
        await asyncio.sleep(0.3)  # gentle on rate limits
    try:
        await process_pending()
    except Exception:
        log.exception("processing pending reports failed")


@poll.before_loop
async def before_poll():
    await client.wait_until_ready()


async def do_link(guild_id: int, user_id: int, nickname: str) -> str:
    """Link a Discord user to a FACEIT account. Returns the message to show."""
    try:
        player = await faceit.player_by_nickname(nickname.strip())
    except FaceitError:
        return "FACEIT is not responding, try again in a moment."
    if not player or "cs2" not in (player.get("games") or {}):
        return f"Can't find **{nickname}** on FACEIT CS2."
    pid = player["player_id"]
    owner = db.owner_of(guild_id, pid)
    if owner and owner != user_id:
        return f"**{player['nickname']}** is already linked to <@{owner}> in this server."
    db.link(guild_id, user_id, pid, player["nickname"])
    if db.last_seen(pid) is None:
        recent = await faceit.recent_matches(pid, limit=1)
        if recent:
            db.set_last_seen(pid, recent[0]["match_id"])
    cs2 = player["games"]["cs2"]
    await refresh_member_level(guild_id, user_id, cs2.get("skill_level"))
    msg = f"Linked to **{player['nickname']}** (level {cs2.get('skill_level')}, {cs2.get('faceit_elo')} elo)."
    if not db.channel(guild_id):
        msg += "\nAn admin still needs to pick the report channel with `/channel`."
    return msg


async def send_login_link(inter: discord.Interaction):
    """Ephemeral message with the personal 'Login with FACEIT' button."""
    try:
        url = await oauth.login_url(inter.guild_id, inter.user.id)
    except Exception:
        log.exception("could not build FACEIT login url")
        await inter.response.send_message("FACEIT login is not reachable right now, try again later.", ephemeral=True)
        return
    view = discord.ui.View()
    view.add_item(discord.ui.Button(label="Accedi con FACEIT", emoji="🔐", style=discord.ButtonStyle.link, url=url))
    await inter.response.send_message(
        "Accedi con il tuo account FACEIT per verificarti. Il link è personale e vale 15 minuti.",
        view=view, ephemeral=True)


async def on_faceit_verified(guild_id: int, user_id: int, player_id: str, nickname: str | None):
    """Called by the web server after a successful FACEIT login."""
    guild = client.get_guild(guild_id)
    if guild is None:
        return False, "Server non trovato."
    try:
        player = await faceit.player_by_id(player_id) or {}
    except FaceitError:
        player = {}
    nickname = player.get("nickname") or nickname or "?"
    cs2 = (player.get("games") or {}).get("cs2")
    # The verified owner wins: if someone else had linked this FACEIT account, unlink them
    owner = db.owner_of(guild_id, player_id)
    if owner and owner != user_id:
        db.unlink(guild_id, owner)
        await refresh_member_level(guild_id, owner, None)
    db.link(guild_id, user_id, player_id, nickname)
    if db.last_seen(player_id) is None:
        try:
            recent = await faceit.recent_matches(player_id, limit=1)
            if recent:
                db.set_last_seen(player_id, recent[0]["match_id"])
        except FaceitError:
            pass
    try:
        member = guild.get_member(user_id) or await guild.fetch_member(user_id)
    except discord.NotFound:
        return False, "Non sei più nel server Discord."
    member_role = _role(guild, "member") if any(r["key"] == "member" for r in server_layout.ROLES) else None
    try:
        if member_role and member_role not in member.roles:
            await member.add_roles(member_role, reason="Verified with FACEIT")
    except discord.HTTPException as ex:
        log.warning("could not give member role: %s", ex)
    try:
        if member.nick != nickname and member.id != guild.owner_id:
            await member.edit(nick=nickname[:32], reason="FACEIT nickname")
    except discord.HTTPException as ex:
        log.warning("could not set nickname for %s: %s", user_id, ex)
    await refresh_member_level(guild_id, user_id, (cs2 or {}).get("skill_level"))
    if not cs2:
        return True, f"Ciao {nickname}! Verificato, ma il tuo account non ha ancora partite CS2 su FACEIT."
    return True, f"Ciao {nickname}! Sei verificato. Torna su Discord: il server è tutto tuo. 🎯"


class LinkModal(discord.ui.Modal, title="Link FACEIT"):
    nickname = discord.ui.TextInput(label="Your FACEIT nickname", max_length=40)

    async def on_submit(self, inter: discord.Interaction):
        await inter.response.defer(ephemeral=True)
        msg = await do_link(inter.guild_id, inter.user.id, self.nickname.value)
        await inter.followup.send(msg, ephemeral=True)


class LinkView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)  # persistent: works after restarts

    @discord.ui.button(label="Link FACEIT", style=discord.ButtonStyle.primary,
                       emoji="🔗", custom_id="faceitbot:link")
    async def link_button(self, inter: discord.Interaction, _button: discord.ui.Button):
        if oauth.enabled():
            await send_login_link(inter)
        else:
            await inter.response.send_modal(LinkModal())


@tree.command(name="link", description="Link your FACEIT account")
@app_commands.describe(nickname="Your FACEIT nickname", user="Admins only: link this member instead of yourself")
async def link(inter: discord.Interaction, nickname: str, user: discord.Member | None = None):
    target = user or inter.user
    if target.id != inter.user.id and not inter.user.guild_permissions.manage_guild:
        await inter.response.send_message("Only admins can link other users.", ephemeral=True)
        return
    if oauth.enabled() and target.id == inter.user.id and not inter.user.guild_permissions.manage_guild:
        await send_login_link(inter)
        return
    await inter.response.defer(ephemeral=True)
    msg = await do_link(inter.guild_id, target.id, nickname)
    if target.id != inter.user.id:
        msg = f"{target.mention}: {msg}"
    await inter.followup.send(msg, ephemeral=True)


@tree.command(name="unlink", description="Unlink your FACEIT account (admins can unlink others)")
@app_commands.describe(user="Admins only: the user to unlink")
async def unlink(inter: discord.Interaction, user: discord.Member | None = None):
    target = user or inter.user
    if target.id != inter.user.id and not inter.user.guild_permissions.manage_guild:
        await inter.response.send_message("Only admins can unlink other users.", ephemeral=True)
        return
    await inter.response.defer(ephemeral=True)
    ok = db.unlink(inter.guild_id, target.id)
    if ok:
        await refresh_member_level(inter.guild_id, target.id, None)
    await inter.followup.send(
        f"{target.mention} unlinked." if ok else f"{target.mention} was not linked.", ephemeral=True
    )


@tree.command(name="setup", description="Post the message with the Link FACEIT button in this channel")
@app_commands.default_permissions(manage_guild=True)
async def setup(inter: discord.Interaction):
    e = discord.Embed(
        title="🎮 FACEIT Match Reports",
        description=(
            "Link your FACEIT account: after every match the bot posts "
            "the result and stats here in the server.\n\nClick the button and enter your nickname."
        ),
        color=discord.Color.orange(),
    )
    await inter.channel.send(embed=e, view=LinkView())
    await inter.response.send_message("Done. You can pin the message in this channel.", ephemeral=True)


@tree.command(name="channel", description="Set this channel for match reports")
@app_commands.default_permissions(manage_guild=True)
async def channel(inter: discord.Interaction):
    db.set_channel(inter.guild_id, inter.channel_id)
    await inter.response.send_message("Match reports will be posted in this channel. 👍")


@tree.command(name="last", description="Report of your latest FACEIT match")
async def last(inter: discord.Interaction):
    await inter.response.defer()
    links = {uid: pid for uid, pid, _ in db.guild_links(inter.guild_id)}
    pid = links.get(inter.user.id)
    if not pid:
        await inter.followup.send("Link your account first with `/link`.")
        return
    recent = await faceit.recent_matches(pid, limit=1)
    if not recent:
        await inter.followup.send("No matches found.")
        return
    report = await build_report(inter.guild_id, recent[0]["match_id"])
    if report and report != WAIT:
        report.pop("meta", None)
        await inter.followup.send(**report)
    else:
        await inter.followup.send("Stats not available yet.")


async def refresh_member_level(guild_id: int, user_id: int, level: int | None):
    """Update one member's level role right away (after /link or /unlink)."""
    if not db.level_roles_enabled(guild_id):
        return
    guild = client.get_guild(guild_id)
    if guild is None:
        return
    try:
        member = guild.get_member(user_id) or await guild.fetch_member(user_id)
        await apply_level(guild, member, level, await ensure_roles(guild))
    except (discord.HTTPException, discord.NotFound) as ex:
        log.warning("level role update failed for %s in %s: %s", user_id, guild_id, ex)


async def player_info(player_id: str, cache: dict) -> dict | None:
    """{'level', 'elo', 'nickname'} for a player, cached for one sync round."""
    if player_id not in cache:
        try:
            player = await faceit.player_by_id(player_id) or {}
        except FaceitError as ex:
            log.warning("player lookup failed %s: %s", player_id, ex)
            return None
        cs2 = (player.get("games") or {}).get("cs2") or {}
        cache[player_id] = {"level": cs2.get("skill_level"), "elo": cs2.get("faceit_elo"),
                            "nickname": player.get("nickname")}
    return cache[player_id]


async def sync_guild_levels(guild: discord.Guild, cache: dict | None = None):
    """Make every linked member's level role match their current FACEIT level."""
    if cache is None:
        cache = {}
    roles = await ensure_roles(guild)
    for user_id, player_id, _ in db.guild_links(guild.id):
        info = await player_info(player_id, cache)
        if info is None:
            continue
        try:
            member = guild.get_member(user_id) or await guild.fetch_member(user_id)
        except discord.NotFound:
            continue
        await apply_level(guild, member, info["level"], roles)


async def update_leaderboard(guild: discord.Guild, cache: dict | None = None):
    """Re-render the pinned leaderboard image and edit the message in place."""
    entry = db.leaderboard(guild.id)
    if not entry:
        return
    if cache is None:
        cache = {}
    channel_id, message_id = entry
    channel = client.get_channel(channel_id)
    if channel is None:
        return
    rows = []
    for _, player_id, nick in db.guild_links(guild.id):
        info = await player_info(player_id, cache)
        if info:
            rows.append({"nickname": info["nickname"] or nick, "level": info["level"], "elo": info["elo"] or 0})
    rows.sort(key=lambda r: r["elo"], reverse=True)
    png = render_leaderboard(guild.name, rows, time.strftime("%d %b %H:%M"))
    try:
        msg = await channel.fetch_message(message_id)
        await msg.edit(content=None, attachments=[discord.File(png, filename="leaderboard.png")])
    except discord.NotFound:
        log.info("leaderboard message gone in %s, disabling", guild.id)
        db.c.execute("DELETE FROM leaderboards WHERE guild_id=?", (guild.id,))
        db.c.commit()


@tasks.loop(minutes=10)
async def level_sync():
    cache: dict = {}
    for guild_id, _, _ in db.leaderboards():
        guild = client.get_guild(guild_id)
        if guild:
            try:
                await update_leaderboard(guild, cache)
            except Exception:
                log.exception("leaderboard update failed in %s", guild_id)
    for guild_id, _, _ in db.league_boards():
        guild = client.get_guild(guild_id)
        if guild:
            try:
                await update_league_board(guild)
            except Exception:
                log.exception("league board update failed in %s", guild_id)
    for guild_id in db.level_roles_guilds():
        guild = client.get_guild(guild_id)
        if guild is None:
            continue
        try:
            await sync_guild_levels(guild, cache)
        except discord.Forbidden:
            log.warning("missing permissions for level roles in %s", guild_id)
        except Exception:
            log.exception("level sync failed in %s", guild_id)


@level_sync.before_loop
async def before_level_sync():
    await client.wait_until_ready()


@tree.command(name="levelroles", description="Turn automatic FACEIT level roles on or off")
@app_commands.describe(enabled="On: members get a 'FACEIT Level X' role that updates automatically")
@app_commands.default_permissions(manage_guild=True)
async def levelroles(inter: discord.Interaction, enabled: bool):
    await inter.response.defer(ephemeral=True)
    guild = inter.guild
    if not enabled:
        db.set_level_roles(guild.id, False)
        removed = 0
        for level in range(1, 11):
            role = discord.utils.get(guild.roles, name=role_name(level))
            if role:
                try:
                    await role.delete(reason="FACEIT level roles turned off")
                    removed += 1
                except discord.HTTPException:
                    pass
        await inter.followup.send(f"Level roles turned off ({removed} roles removed).", ephemeral=True)
        return
    if not guild.me.guild_permissions.manage_roles:
        await inter.followup.send(
            "I need the **Manage Roles** permission. Give it to my role in Server Settings → Roles, then try again.",
            ephemeral=True,
        )
        return
    db.set_level_roles(guild.id, True)
    try:
        await sync_guild_levels(guild)
    except discord.Forbidden:
        await inter.followup.send(
            "I can't assign the roles: move my role **above** the 'FACEIT Level' roles "
            "in Server Settings → Roles, then run this again.", ephemeral=True,
        )
        return
    await inter.followup.send(
        "Level roles on. 🎨 Every linked member now has a **FACEIT Level X** role, updated every 10 minutes.",
        ephemeral=True,
    )


async def _safe_leaderboard(guild_id: int):
    await asyncio.sleep(60)  # give FACEIT a minute to update the elo
    guild = client.get_guild(guild_id)
    if guild:
        try:
            await update_leaderboard(guild)
        except Exception:
            log.exception("leaderboard refresh failed in %s", guild_id)


@tree.command(name="leaderboard", description="Post a leaderboard here that updates itself")
@app_commands.default_permissions(manage_guild=True)
async def leaderboard(inter: discord.Interaction):
    await inter.response.defer(ephemeral=True)
    msg = await inter.channel.send("Building the leaderboard…")
    db.set_leaderboard(inter.guild_id, inter.channel_id, msg.id)
    await update_leaderboard(inter.guild)
    await inter.followup.send(
        "Leaderboard posted. It updates every 10 minutes and after every match. You can pin it.",
        ephemeral=True,
    )


@tree.command(name="scout", description="Scout the opponents of a FACEIT match room before the veto")
@app_commands.describe(room="Link of the FACEIT match room (or the match ID)")
async def scout_cmd(inter: discord.Interaction, room: str):
    match_id = scout.match_id_from(room)
    if not match_id:
        await inter.response.send_message("That doesn't look like a FACEIT match room link.", ephemeral=True)
        return
    await inter.response.defer()
    try:
        details = await faceit.match_details(match_id)
    except FaceitError:
        details = None
    if not details:
        await inter.followup.send("Can't find that match on FACEIT.")
        return
    factions = details.get("teams") or {}
    linked = {pid for _, pid, _ in db.guild_links(inter.guild_id)}
    mine = next((f for f, t in factions.items()
                 if any(p.get("player_id") in linked for p in t.get("roster", []))), None)
    targets = [f for f in factions if f != mine] if mine else list(factions)
    roster = [(p["player_id"], p.get("nickname", "?")) for f in targets for p in factions[f].get("roster", [])]
    players = await asyncio.gather(*(scout.scout_player(faceit, pid, nick) for pid, nick in roster),
                                   return_exceptions=True)
    players = [p for p in players if isinstance(p, dict)]
    if not players:
        await inter.followup.send("Couldn't load the opponents' stats, try again in a moment.")
        return
    e = discord.Embed(
        title="🔎 Scouting the opponents" if mine else "🔎 Scouting both teams",
        url=f"https://www.faceit.com/en/cs2/room/{match_id}",
        color=discord.Color.orange(),
    )
    players.sort(key=lambda p: p["elo"] or 0, reverse=True)
    e.description = "\n\n".join(scout.player_line(p) for p in players)[:4000]
    tm = scout.team_maps(players)
    if tm:
        by_wr = sorted(tm, key=lambda x: x[2], reverse=True)
        k = min(2, len(by_wr) // 2)
        if k:
            ban = ", ".join(f"**{n}** {w:.0f}%" for n, _, w in by_wr[:k])
            pick = ", ".join(f"**{n}** {w:.0f}%" for n, _, w in by_wr[-k:][::-1])
            e.add_field(name="🚫 Ban (their best)", value=ban, inline=True)
            e.add_field(name="✅ Pick (their worst)", value=pick, inline=True)
        e.add_field(name="Most played", value=", ".join(f"{n} ({c})" for n, c, _ in tm[:3]), inline=False)
    avg_elo = sum(p["elo"] or 0 for p in players) / len(players)
    e.set_footer(text=f"Avg elo {avg_elo:.0f} · map win rates from career stats")
    await inter.followup.send(embed=e)


def league_rows(guild: discord.Guild, month: str) -> list[dict]:
    names = {uid: nick for uid, _, nick in db.guild_links(guild.id)}
    rows = []
    for uid, pts, w, l in db.league_table(guild.id, month):
        member = guild.get_member(uid)
        rows.append({"nickname": names.get(uid) or (member.display_name if member else "unknown"),
                     "points": pts, "wins": w, "losses": l, "user_id": uid})
    return rows


def month_label(month: str) -> str:
    return time.strftime("%B %Y", time.strptime(month, "%Y-%m"))


@tree.command(name="leaguestack", description="How many server members must play together to earn league points")
@app_commands.describe(players="1 = every match counts, even solo (default) · 5 = full stack only")
@app_commands.default_permissions(manage_guild=True)
async def leaguestack(inter: discord.Interaction, players: app_commands.Range[int, 1, 5]):
    db.set_min_stack(inter.guild_id, players)
    who = "every match counts, even solo" if players == 1 else (
        "full stack only" if players == 5 else f"at least {players} server members in the same team")
    await inter.response.send_message(f"Stack League: {who}. 👍", ephemeral=True)


async def update_league_board(guild: discord.Guild):
    """Re-render the self-updating league message (always the current month)."""
    entry = db.league_board(guild.id)
    if not entry:
        return
    channel = client.get_channel(entry[0])
    if channel is None:
        return
    month = time.strftime("%Y-%m")
    png = render_league(guild.name, month_label(month), league_rows(guild, month), db.min_stack(guild.id))
    try:
        msg = await channel.fetch_message(entry[1])
        await msg.edit(content=None, attachments=[discord.File(png, filename="league.png")])
    except discord.NotFound:
        db.drop_league_board(guild.id)


@tree.command(name="leagueboard", description="Post the monthly league table here; it updates itself")
@app_commands.default_permissions(manage_guild=True)
async def leagueboard(inter: discord.Interaction):
    await inter.response.defer(ephemeral=True)
    msg = await inter.channel.send("Building the league table…")
    db.set_league_board(inter.guild_id, inter.channel_id, msg.id)
    await update_league_board(inter.guild)
    await inter.followup.send(
        "League table posted. It updates after every match and every 10 minutes, "
        "and starts a new month by itself. You can pin it.", ephemeral=True,
    )


@tree.command(name="league", description="Monthly league: +15 per win, -9 per loss")
async def league(inter: discord.Interaction):
    await inter.response.defer()
    month = time.strftime("%Y-%m")
    png = render_league(inter.guild.name, month_label(month), league_rows(inter.guild, month),
                        db.min_stack(inter.guild_id))
    await inter.followup.send(file=discord.File(png, filename="league.png"))


@tasks.loop(hours=1)
async def league_month_end():
    """On the first hours of a new month, announce last month's winner once per server."""
    first_of_month = time.strftime("%Y-%m-01")
    prev = time.strftime("%Y-%m", time.localtime(time.mktime(time.strptime(first_of_month, "%Y-%m-%d")) - 86400))
    for guild_id in db.league_guilds(prev):
        guild = client.get_guild(guild_id)
        channel_id = db.channel(guild_id)
        channel = client.get_channel(channel_id) if channel_id else None
        if guild is None or channel is None or not db.league_mark_announced(guild_id, prev):
            continue
        rows = league_rows(guild, prev)
        png = render_league(guild.name, month_label(prev), rows, db.min_stack(guild_id))
        text = f"🏆 **League — {month_label(prev)} is over!**"
        if rows:
            text += f"\nWinner: <@{rows[0]['user_id']}> with **{rows[0]['points']} points**"
            if len(rows) > 1:
                text += f" · 2nd <@{rows[1]['user_id']}> ({rows[1]['points']})"
            if len(rows) > 2:
                text += f" · 3rd <@{rows[2]['user_id']}> ({rows[2]['points']})"
        await channel.send(text, file=discord.File(png, filename="league-final.png"))


@league_month_end.before_loop
async def before_league_month_end():
    await client.wait_until_ready()


def _role(guild: discord.Guild, key: str) -> discord.Role | None:
    spec = next(r for r in server_layout.ROLES if r["key"] == key)
    return discord.utils.get(guild.roles, name=spec["name"])


class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Entra nella community", emoji="✅", style=discord.ButtonStyle.success,
                       custom_id="setup:verify")
    async def verify(self, inter: discord.Interaction, _b: discord.ui.Button):
        role = _role(inter.guild, "member")
        if role is None:
            await inter.response.send_message("Member role missing: ask an admin to run /setupserver.", ephemeral=True)
            return
        if role in inter.user.roles:
            await inter.response.send_message("Sei già dentro! 👍", ephemeral=True)
            return
        if oauth.enabled():
            await send_login_link(inter)
            return
        await inter.user.add_roles(role, reason="Accepted the rules")
        link = discord.utils.get(inter.guild.text_channels, name="collega-faceit")
        hint = f" Ora collega il tuo FACEIT in {link.mention}." if link else ""
        await inter.response.send_message(f"Benvenuto! 🎉{hint}", ephemeral=True)


class PingRolesView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _toggle(self, inter: discord.Interaction, key: str):
        role = _role(inter.guild, key)
        if role is None:
            await inter.response.send_message("Role missing: ask an admin to run /setupserver.", ephemeral=True)
            return
        if role in inter.user.roles:
            await inter.user.remove_roles(role, reason="Notification role off")
            await inter.response.send_message(f"Notifiche {role.name} disattivate.", ephemeral=True)
        else:
            await inter.user.add_roles(role, reason="Notification role on")
            await inter.response.send_message(f"Notifiche {role.name} attivate. ✅", ephemeral=True)

    @discord.ui.button(label="Eventi", emoji="🔔", style=discord.ButtonStyle.secondary, custom_id="setup:ping_events")
    async def events(self, inter: discord.Interaction, _b: discord.ui.Button):
        await self._toggle(inter, "ping_events")

    @discord.ui.button(label="10man", emoji="🔔", style=discord.ButtonStyle.secondary, custom_id="setup:ping_10man")
    async def tenman(self, inter: discord.Interaction, _b: discord.ui.Button):
        await self._toggle(inter, "ping_10man")

    @discord.ui.button(label="Cerco team", emoji="🔔", style=discord.ButtonStyle.secondary, custom_id="setup:ping_lfg")
    async def lfg(self, inter: discord.Interaction, _b: discord.ui.Button):
        await self._toggle(inter, "ping_lfg")


def _overwrites(guild: discord.Guild, profile: str, roles: dict) -> dict:
    """Channel permission overwrites for each access profile."""
    everyone, me = guild.default_role, guild.me
    member, staff, founder = roles["member"], roles["staff"], roles["founder"]
    O = discord.PermissionOverwrite
    write = O(view_channel=True, send_messages=True, attach_files=True, embed_links=True, connect=True, speak=True)
    bot = O(view_channel=True, send_messages=True, attach_files=True, embed_links=True, manage_messages=True)
    if profile == "public_ro":
        return {everyone: O(view_channel=True, send_messages=False, add_reactions=False),
                staff: write, founder: write, me: bot}
    if profile == "verify":
        return {everyone: O(view_channel=True, send_messages=False, add_reactions=False),
                member: O(view_channel=False), me: bot}
    if profile == "members_ro":
        return {everyone: O(view_channel=False), member: O(view_channel=True, send_messages=False),
                staff: write, founder: write, me: bot}
    if profile == "bot_ro":
        return {everyone: O(view_channel=False), member: O(view_channel=True, send_messages=False),
                staff: O(view_channel=True, send_messages=False), me: bot}
    if profile == "members":
        return {everyone: O(view_channel=False), member: write, staff: write, me: bot}
    if profile == "staff":
        return {everyone: O(view_channel=False), staff: write, founder: write, me: bot}
    raise ValueError(profile)


@tree.command(name="setupserver", description="Build the full community server: roles, permissions, onboarding, features")
@app_commands.describe(name="Community name used in the welcome and rules (you can change it later)")
@app_commands.default_permissions(administrator=True)
async def setupserver(inter: discord.Interaction, name: str = "la community"):
    guild = inter.guild
    if not guild.me.guild_permissions.administrator:
        await inter.response.send_message(
            "Give me the **Administrator** permission for the setup (you can remove it afterwards, "
            "but then I still need Manage Roles and Manage Channels).", ephemeral=True)
        return
    await inter.response.defer(ephemeral=True)
    created = []

    # 1. Roles (top to bottom, just below the bot's own role)
    roles = {}
    for spec in server_layout.ROLES:
        role = discord.utils.get(guild.roles, name=spec["name"])
        perms = discord.Permissions(**{p: True for p in spec["perms"]})
        if role is None:
            role = await guild.create_role(
                name=spec["name"], colour=discord.Colour(spec["color"]), hoist=spec["hoist"],
                permissions=perms, mentionable=spec.get("mentionable", False), reason="setupserver")
            created.append(f"@{spec['name']}")
        roles[spec["key"]] = role
    try:
        top = guild.me.top_role.position
        order = {roles[s["key"]]: max(top - 1 - i, 1) for i, s in enumerate(server_layout.ROLES)}
        await guild.edit_role_positions(positions=order, reason="setupserver")
    except discord.HTTPException as ex:
        log.warning("role reorder failed: %s", ex)
    # The person running the setup becomes Founder (and Member)
    try:
        await inter.user.add_roles(roles["founder"], roles["member"], reason="setupserver")
    except discord.HTTPException:
        pass

    # 2. Categories and channels with permissions (existing ones get their permissions fixed)
    ch, new_channels = {}, set()
    for cat_name, channels in server_layout.LAYOUT:
        category = discord.utils.get(guild.categories, name=cat_name)
        if category is None:
            category = await guild.create_category(cat_name, reason="setupserver")
            created.append(cat_name)
        for cname, kind, profile, extra in channels:
            ow = _overwrites(guild, profile, roles)
            lookup = cname.lower().replace(" ", "-") if kind == "text" else cname
            chan = discord.utils.get(category.channels, name=lookup)
            if chan is None:
                if kind == "voice":
                    chan = await guild.create_voice_channel(cname, category=category, user_limit=extra or 0,
                                                            overwrites=ow, reason="setupserver")
                else:
                    chan = await guild.create_text_channel(cname, category=category, topic=extra,
                                                           overwrites=ow, reason="setupserver")
                created.append(f"#{cname}" if kind == "text" else f"🔊 {cname}")
                new_channels.add(cname)
            else:
                await chan.edit(overwrites=ow, reason="setupserver: fix permissions")
            ch[cname] = chan

    def fresh(cname):
        return cname in new_channels

    # 3. Content and buttons in the new channels
    fmt = dict(name=name, rules=ch["regole"].id, verify=ch["verifica"].id, matches=ch["partite"].id)
    if fresh("benvenuto"):
        await ch["benvenuto"].send(server_layout.WELCOME.format(**fmt))
    if fresh("regole"):
        await ch["regole"].send(server_layout.RULES.format(**fmt))
    if fresh("verifica"):
        await ch["verifica"].send(server_layout.VERIFY.format(**fmt), view=VerifyView())
    if fresh("ruoli"):
        await ch["ruoli"].send(server_layout.ROLES_TEXT, view=PingRolesView())
    if fresh("collega-faceit"):
        await ch["collega-faceit"].send(server_layout.LINK_TEXT.format(**fmt), view=LinkView())

    # 4. Features
    db.set_channel(guild.id, ch["partite"].id)
    if not db.leaderboard(guild.id):
        msg = await ch["classifiche"].send("Building the leaderboard…")
        db.set_leaderboard(guild.id, ch["classifiche"].id, msg.id)
        await update_leaderboard(guild)
    if not db.league_board(guild.id):
        msg = await ch["classifiche"].send("Building the league table…")
        db.set_league_board(guild.id, ch["classifiche"].id, msg.id)
        await update_league_board(guild)
    db.set_level_roles(guild.id, True)
    try:
        await sync_guild_levels(guild)
        roles_note = "FACEIT level roles on."
    except discord.Forbidden:
        roles_note = "⚠️ Move my role to the **top** of the role list so I can manage every role."

    summary = ", ".join(created) if created else "nothing new: permissions re-applied"
    await inter.followup.send(
        f"✅ **Server ready!**\n**Created:** {summary[:1500]}\n{roles_note}\n"
        f"New people only see the welcome, rules and verify channels until they click the button.",
        ephemeral=True,
    )


async def watch_opponents(guild_id: int, match_id: str, meta: dict):
    """Remember this match's opponents (and how many bans they have now) to spot later bans."""
    now = time.time()
    for pid, nick in meta.get("opponents", []):
        try:
            bans_now = len(await faceit.bans(pid))
        except FaceitError as ex:
            log.warning("bans lookup failed %s: %s", pid, ex)
            continue
        db.watch_opponent(guild_id, match_id, pid, nick, meta.get("map", "?"), now, bans_now)
        await asyncio.sleep(0.3)


BAN_WATCH_DAYS = 14
_ban_keys_logged = False


@tasks.loop(hours=6)
async def ban_check():
    global _ban_keys_logged
    since = time.time() - BAN_WATCH_DAYS * 86400
    for guild_id, match_id, pid, nick, map_name, played_at, bans_then in db.watched(since):
        try:
            bans = await faceit.bans(pid)
        except FaceitError as ex:
            log.warning("ban check failed %s: %s", pid, ex)
            continue
        await asyncio.sleep(0.3)
        if len(bans) <= bans_then:
            continue
        newest = bans[0]
        if not _ban_keys_logged:
            log.info("BAN-CHECK ban fields: %s", sorted(newest.keys()))
            _ban_keys_logged = True
        reason = newest.get("reason") or newest.get("type") or "unknown reason"
        channel_id = db.channel(guild_id)
        channel = client.get_channel(channel_id) if channel_id else None
        db.mark_announced(guild_id, match_id, pid)
        if channel is None:
            continue
        day = time.strftime("%d %b", time.localtime(played_at))
        await channel.send(
            f"⚠️ **{nick}**, who you played against on **{map_name}** ({day}), "
            f"has been **banned on FACEIT** — reason: *{reason}*.\n"
            f"<https://www.faceit.com/en/cs2/room/{match_id}>"
        )


@ban_check.before_loop
async def before_ban_check():
    await client.wait_until_ready()


async def setup_hook():
    if oauth.enabled():
        await oauth.start(on_faceit_verified)
    client.add_view(LinkView())
    client.add_view(VerifyView())
    client.add_view(PingRolesView())


client.setup_hook = setup_hook


@client.event
async def on_ready():
    await tree.sync()
    if not poll.is_running():
        poll.start()
    if not level_sync.is_running():
        level_sync.start()
    if not ban_check.is_running():
        ban_check.start()
    if not league_month_end.is_running():
        league_month_end.start()
    log.info("Online as %s in %d servers", client.user, len(client.guilds))


if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
