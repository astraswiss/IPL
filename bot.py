"""APL bot: FACEIT CS2 community bot (all user-facing text in Albanian).

Commands:
  /lidh                 login link to verify with FACEIT (the only way to link an account)
  /shkeput [anetari]    unlink (the founder can unlink others)
  /fundit               report of your latest match
  /scout [linku]        scout the opponents of a match room
  /liga                 this month's league table
  /rindertoserverin     (admin) wipe and rebuild the whole server
"""
import asyncio
import hashlib
import io
import logging
import os
import time

import discord
from PIL import Image
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

from badges import badges_for
from card import render_card, render_leaderboard, render_league, render_prizes, render_scout
from db import DB
import oauth
import scout
import server_layout
from server_layout import CH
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
# Turn on only after enabling "Server Members Intent" in the Developer Portal, else the bot can't log in
intents.members = os.environ.get("MEMBERS_INTENT", "0") == "1"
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
    # Stacks: server members playing together in the same team earn league points
    stacks = []
    need = db.min_stack(guild_id)
    league_text = ""
    our_points = None
    for tid in m["teams"]:
        members = [p for p in everyone if p["team_id"] == tid and p["linked"]]
        if members and len(members) >= need:
            won_t = members[0]["won"]
            uids = sorted(linked[p["player_id"]] for p in members)
            stacks.append({"key": stack_key(match_id, uids), "won": won_t, "user_ids": uids})
            pts = LEAGUE_WIN if won_t else LEAGUE_LOSS
            if tid == our_team:
                our_points = pts          # shown on the image
            else:                         # members on the other team too: say it in text
                who = ", ".join(p["nickname"] for p in members)
                league_text += f"\n🏅 Liga: **{pts:+d}** pikë për {who}"
    png = render_card({"map": m["map"], "score": score, "won": won, "league": our_points}, teams, mvp)

    view = discord.ui.View()
    view.add_item(discord.ui.Button(
        label="Hap ndeshjen", style=discord.ButtonStyle.link,
        url=f"https://www.faceit.com/en/cs2/room/{match_id}",
    ))
    content = " ".join(f"<@{p['user_id']}>" for p in ours)
    for p, ev in smurfs:
        content += (
            f"\n🕵️ **Smurf i mundshëm: {p['nickname']}** · {ev['matches']} ndeshje në FACEIT, "
            f"niveli {ev['level']}, {ev['winrate']:.0f}% fitore, K/D mesatar {ev['avg_kd']:.2f} "
            f"(në këtë ndeshje {ev['match_kd']:.2f}) · <https://www.faceit.com/en/players/{p['nickname']}>"
        )
    content += league_text
    opponents = [p for p in everyone if p["team_id"] != our_team]
    return {
        "meta": {"map": m["map"], "opponents": [(p["player_id"], p["nickname"]) for p in opponents],
                 "stacks": stacks},
        "content": content,
        "file": discord.File(png, filename=f"match-{match_id}.png"),
        "view": view,
    }


class PendingReports(dict):
    """(guild_id, match_id) -> time first seen. Matches waiting for stats before posting.
    Mirrored in the database so a restart (e.g. an automatic update) never loses a report."""
    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        db.pending_add(key[0], key[1], value)

    def setdefault(self, key, value=None):
        if key not in self:
            self[key] = value
        return self[key]

    def pop(self, key, *default):
        db.pending_drop(key[0], key[1])
        return super().pop(key, *default)


pending = PendingReports(db.pending_all())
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
            month = time.strftime("%Y-%m", time.localtime(first_seen))  # usually already counted from history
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


def stack_key(match_id: str, user_ids: list[int]) -> str:
    """One league entry per match and side: the side is identified by its lowest member id,
    so the history path and the report path give the same key and never count twice."""
    return f"{match_id}:{min(user_ids)}"


def match_month(finished_at) -> str:
    """League month of a match = the month it finished in (local time), not when we noticed it."""
    try:
        if finished_at:
            return time.strftime("%Y-%m", time.localtime(int(finished_at)))
    except (TypeError, ValueError, OverflowError):
        pass
    return time.strftime("%Y-%m")


def award_from_history(guild_id: int, item: dict) -> bool:
    """Give league points for a finished match using the history entry. True if anything changed."""
    winner = ((item.get("results") or {}).get("winner") or "")
    if not winner:
        return False  # no result (cancelled or not ready): the report path will retry with the stats
    linked = {pid: uid for uid, pid, _ in db.guild_links(guild_id)}
    need = db.min_stack(guild_id)
    month = match_month(item.get("finished_at"))
    changed = False
    for faction, team in (item.get("teams") or {}).items():
        players = team.get("players") or team.get("roster") or []
        uids = sorted({linked[p.get("player_id")] for p in players if p.get("player_id") in linked})
        if uids and len(uids) >= need:
            won = faction == winner
            if db.league_award(guild_id, stack_key(item["match_id"], uids), month, uids, won,
                               LEAGUE_WIN if won else LEAGUE_LOSS):
                log.info("league %s: %s %+d for %d member(s)", month, item["match_id"],
                         LEAGUE_WIN if won else LEAGUE_LOSS, len(uids))
                changed = True
    return changed


@tasks.loop(seconds=POLL_SECONDS)
async def poll():
    boards_to_refresh: set[int] = set()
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
            new.append(x)
        db.set_last_seen(player_id, finished[0]["match_id"])
        if last is None:
            continue  # first run for this player: don't spam old matches
        for item in reversed(new):
            for guild_id in db.guilds_for_player(player_id):
                pending.setdefault((guild_id, item["match_id"]), time.time())
                # League points right away from the match history (winner is known at once),
                # without waiting for the detailed stats needed by the report image.
                if award_from_history(guild_id, item):
                    boards_to_refresh.add(guild_id)
        await asyncio.sleep(0.3)  # gentle on rate limits
    for guild_id in boards_to_refresh:
        guild = client.get_guild(guild_id)
        if guild:
            try:
                await update_league_board(guild)
            except Exception:
                log.exception("league board refresh failed in %s", guild_id)
    try:
        await process_pending()
    except Exception:
        log.exception("processing pending reports failed")


@poll.before_loop
async def before_poll():
    await client.wait_until_ready()


FACEIT_EMOJI = "faceit"
FACEIT_ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "faceit_icon.png")


def faceit_emoji(guild: discord.Guild | None, fallback: str):
    """The server's :faceit: emoji (uploaded by the layout sync), or a plain emoji."""
    e = discord.utils.get(guild.emojis, name=FACEIT_EMOJI) if guild else None
    return e or fallback


async def send_login_link(inter: discord.Interaction):
    """Ephemeral message with the personal 'Login with FACEIT' button (the only way to link)."""
    if not oauth.enabled():
        await inter.response.send_message(
            "Verifikimi me FACEIT nuk është ende aktiv. Provo më vonë ose njofto stafin.", ephemeral=True)
        return
    try:
        url = await oauth.login_url(inter.guild_id, inter.user.id)
    except Exception:
        log.exception("could not build FACEIT login url")
        await inter.response.send_message("Hyrja në FACEIT nuk është e disponueshme tani, provo përsëri pas pak.", ephemeral=True)
        return
    view = discord.ui.View()
    view.add_item(discord.ui.Button(label="Hyr me FACEIT", emoji=faceit_emoji(inter.guild, "🔐"),
                                    style=discord.ButtonStyle.link, url=url))
    await inter.response.send_message(
        "## 👇 Hapi i fundit: shtyp **Hyr me FACEIT**\n"
        "Hapet faqja e FACEIT: hyr në llogari, shtyp **Continue** dhe kthehu këtu. Je brenda automatikisht.\n"
        "-# Butoni është vetëm për ty dhe vlen 15 minuta.",
        view=view, ephemeral=True)


async def on_faceit_verified(guild_id: int, user_id: int, player_id: str, nickname: str | None):
    """Called by the web server after a successful FACEIT login."""
    guild = client.get_guild(guild_id)
    if guild is None:
        return False, "Serveri nuk u gjet."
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
        return False, "Nuk je më në serverin e Discord."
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
    asyncio.create_task(_refresh_boards_soon(guild_id))
    if not cs2:
        return True, f"Përshëndetje {nickname}! U verifikove, por llogaria jote nuk ka ende ndeshje CS2 në FACEIT."
    return True, f"Përshëndetje {nickname}! U verifikove. Kthehu në Discord: serveri është i gjithi yti. 🎯"


class LinkView(discord.ui.View):
    """Persistent 'Collega FACEIT' button (official FACEIT login only)."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Lidh FACEIT", style=discord.ButtonStyle.primary,
                       emoji="🔗", custom_id="faceitbot:link")
    async def link_button(self, inter: discord.Interaction, _button: discord.ui.Button):
        await send_login_link(inter)


@tree.command(name="lidh", description="Lidh llogarinë tënde FACEIT me hyrjen zyrtare")
async def collega(inter: discord.Interaction):
    await send_login_link(inter)


@tree.command(name="shkeput", description="Shkëput llogarinë tënde FACEIT (themeluesi mund të shkëpusë të tjerët)")
@app_commands.rename(utente="anetari")
@app_commands.describe(utente="Vetëm themeluesi: anëtari që do shkëputet")
async def scollega(inter: discord.Interaction, utente: discord.Member | None = None):
    target = utente or inter.user
    if target.id != inter.user.id and not inter.user.guild_permissions.manage_guild:
        await inter.response.send_message("Vetëm themeluesi mund të shkëpusë anëtarë të tjerë.", ephemeral=True)
        return
    await inter.response.defer(ephemeral=True)
    ok = db.unlink(inter.guild_id, target.id)
    if ok:
        await refresh_member_level(inter.guild_id, target.id, None)
    await inter.followup.send(
        f"{target.mention} u shkëput." if ok else f"{target.mention} nuk ishte i lidhur.", ephemeral=True
    )


@tree.command(name="fundit", description="Raporti i ndeshjes tënde të fundit në FACEIT")
async def ultima(inter: discord.Interaction):
    await inter.response.defer()
    links = {uid: pid for uid, pid, _ in db.guild_links(inter.guild_id)}
    pid = links.get(inter.user.id)
    if not pid:
        await inter.followup.send("Fillimisht lidh llogarinë tënde me `/lidh`.")
        return
    recent = await faceit.recent_matches(pid, limit=1)
    if not recent:
        await inter.followup.send("Nuk gjeta asnjë ndeshje.")
        return
    report = await build_report(inter.guild_id, recent[0]["match_id"])
    if report and report != WAIT:
        report.pop("meta", None)
        await inter.followup.send(**report)
    else:
        await inter.followup.send("Statistikat nuk janë ende gati, provo përsëri pas disa minutash.")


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


def still_member(guild: discord.Guild, user_id: int) -> bool:
    """False only when we know for sure the user left (member list loaded)."""
    if not getattr(guild, "chunked", False):
        return True
    return guild.get_member(user_id) is not None


# guild_id -> [(user_id, elo)] sorted, from the last elo board refresh (used by /rank)
elo_ranking: dict[int, list[tuple[int, int]]] = {}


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
    for uid, player_id, nick in db.guild_links(guild.id):
        if not still_member(guild, uid):
            continue
        info = await player_info(player_id, cache)
        if info:
            rows.append({"nickname": info["nickname"] or nick, "level": info["level"], "elo": info["elo"] or 0,
                         "user_id": uid})
    rows.sort(key=lambda r: r["elo"], reverse=True)
    elo_ranking[guild.id] = [(r["user_id"], r["elo"]) for r in rows]
    png = render_leaderboard(guild.name, rows, it_date(time.time(), with_time=True))
    try:
        msg = await channel.fetch_message(message_id)
        await msg.edit(content=None, attachments=[discord.File(png, filename="leaderboard.png")])
    except discord.NotFound:
        log.info("leaderboard message gone in %s, disabling", guild.id)
        db.drop_leaderboard(guild.id)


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


async def _refresh_boards_soon(guild_id: int):
    """Show a newly verified member on the elo board right away."""
    await asyncio.sleep(3)
    guild = client.get_guild(guild_id)
    if guild:
        try:
            await update_leaderboard(guild)
        except Exception:
            log.exception("leaderboard refresh after verify failed in %s", guild_id)


async def _safe_leaderboard(guild_id: int):
    await asyncio.sleep(60)  # give FACEIT a minute to update the elo
    guild = client.get_guild(guild_id)
    if guild:
        try:
            await update_leaderboard(guild)
        except Exception:
            log.exception("leaderboard refresh failed in %s", guild_id)


@tree.command(name="scout", description="Analizon kundërshtarët e një ndeshjeje FACEIT para veto-s")
@app_commands.rename(stanza="linku")
@app_commands.describe(stanza="Linku i match room-it në FACEIT. Nëse e lë bosh, gjej ndeshjen tënde që po luhet")
async def scout_cmd(inter: discord.Interaction, stanza: str | None = None):
    if stanza:
        match_id = scout.match_id_from(stanza)
        if not match_id:
            await inter.response.send_message("Ky nuk duket si link i një match room-i në FACEIT.", ephemeral=True)
            return
    else:
        player_id = db.player_of(inter.guild_id, inter.user.id)
        if not player_id:
            await inter.response.send_message(
                "Fillimisht verifikohu me FACEIT me `/lidh`, ose ngjit linkun e match room-it.",
                ephemeral=True)
            return
        match_id = None
    await inter.response.defer()
    details = None
    if match_id is None:
        match_id = await faceit.ongoing_match(player_id)
    if match_id:
        try:
            details = await faceit.match_details(match_id)
        except FaceitError:
            details = None
    if not stanza and (not details or (details.get("status") or "").upper() in ("FINISHED", "CANCELLED", "ABORTED")):
        await inter.followup.send(
            "Nuk je në asnjë ndeshje që po luhet në FACEIT. Hyr në match room dhe provo përsëri, "
            "ose shkruaj `/scout` me linkun e match room-it.")
        return
    if not details:
        await inter.followup.send("Nuk e gjej këtë ndeshje në FACEIT.")
        return
    factions = details.get("teams") or {}
    linked = {pid for _, pid, _ in db.guild_links(inter.guild_id)}
    mine = next((f for f, t in factions.items()
                 if any(p.get("player_id") in linked for p in t.get("roster", []))), None)
    targets = [f for f in factions if f != mine] if mine else list(factions)
    files = []
    for n, f in enumerate(targets, start=1):
        roster = [(p["player_id"], p.get("nickname", "?")) for p in factions[f].get("roster", [])]
        players = await asyncio.gather(*(scout.scout_player(faceit, pid, nick) for pid, nick in roster),
                                       return_exceptions=True)
        players = [p for p in players if isinstance(p, dict)]
        if not players:
            continue
        players.sort(key=lambda p: p["elo"] or 0, reverse=True)
        for p in players:
            p["_best"], p["_worst"] = scout.best_worst(p)
        tm = scout.team_maps(players)
        ban, pick = scout.ban_pick(tm)
        groups = scout.parties(players)
        party_of = {nick: "ABC"[i] for i, (members, _) in enumerate(groups[:3]) for nick in members}
        avg_elo = sum(p["elo"] or 0 for p in players) / len(players)
        team_name = factions[f].get("name") or f"Skuadra {n}"
        if mine:
            title, sub = "SCOUT", f"Kundërshtarët · {team_name} · elo mesatar {avg_elo:.0f}"
        else:
            title, sub = f"SCOUT · SKUADRA {n}", f"{team_name} · elo mesatar {avg_elo:.0f}"
        png = await asyncio.to_thread(render_scout, title, sub, players, tm, ban, pick,
                                      scout.notes(players, groups), party_of)
        files.append(discord.File(png, filename=f"scout-{n}.png"))
    if not files:
        await inter.followup.send("Nuk arrij të ngarkoj statistikat e kundërshtarëve, provo përsëri pas pak.")
        return
    view = discord.ui.View()
    view.add_item(discord.ui.Button(label="Hap match room-in", emoji=faceit_emoji(inter.guild, "🎮"),
                                    style=discord.ButtonStyle.link,
                                    url=f"https://www.faceit.com/en/cs2/room/{match_id}"))
    await inter.followup.send(files=files, view=view)


def league_rows(guild: discord.Guild, month: str) -> list[dict]:
    names = {uid: nick for uid, _, nick in db.guild_links(guild.id)}
    rows = []
    for uid, pts, w, l in db.league_table(guild.id, month):
        if not still_member(guild, uid):
            continue
        member = guild.get_member(uid)
        rows.append({"nickname": names.get(uid) or (member.display_name if member else "i panjohur"),
                     "points": pts, "wins": w, "losses": l, "user_id": uid})
    return rows


MESI = ["janar", "shkurt", "mars", "prill", "maj", "qershor", "korrik", "gusht",
        "shtator", "tetor", "nëntor", "dhjetor"]


def month_label(month: str) -> str:
    y, m = month.split("-")
    return f"{MESI[int(m) - 1]} {y}"


def it_date(ts: float, with_time: bool = False) -> str:
    t = time.localtime(ts)
    s = f"{t.tm_mday} {MESI[t.tm_mon - 1][:3]}"
    return s + (f" {t.tm_hour:02d}:{t.tm_min:02d}" if with_time else "")


PRIZE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prizes")
prize_sig: dict[int, tuple] = {}   # guild_id -> what the #premi image shows now (skip identical re-uploads)


def days_left_in_month(now: float | None = None) -> int:
    """Whole days after today until the month ends (0 on the last day)."""
    import calendar
    t = time.localtime(now if now is not None else time.time())
    return calendar.monthrange(t.tm_year, t.tm_mon)[1] - t.tm_mday


async def update_prize_board(guild: discord.Guild):
    """Attach the podium image (prizes + who is on the podium now) to the bot's #premi message."""
    if not server_layout.PRIZE_LIST:
        return
    chan = discord.utils.get(guild.text_channels, name=CH["premi"])
    if chan is None:
        return
    rec = db.content_msg(guild.id, chan.id)
    month = time.strftime("%Y-%m")
    rows = league_rows(guild, month)
    days = days_left_in_month()
    sig = (month, days, tuple((r["nickname"], r["points"]) for r in rows[:3]),
           tuple(tuple(sorted(p.items())) for p in server_layout.PRIZE_LIST))
    if prize_sig.get(guild.id) == sig:
        return
    pictures = {}
    for p in server_layout.PRIZE_LIST:
        path = os.path.join(PRIZE_DIR, f"{p['place']}.png")
        if os.path.exists(path):
            pictures[p["place"]] = Image.open(path).convert("RGBA")
    png = await asyncio.to_thread(render_prizes, month_label(month), days, server_layout.PRIZE_LIST, rows,
                                  pictures, server_layout.PRIZE_RULES)
    try:
        msg = None
        if rec:
            try:
                msg = await chan.fetch_message(rec[0])
            except discord.NotFound:
                msg = None
        file = discord.File(png, filename="premi.png")
        if msg is not None:
            # image only: the old text (if any) goes away, everything is in the picture
            await msg.edit(content=None, attachments=[file])
        else:
            msg = await chan.send(file=file)
            db.set_content_msg(guild.id, chan.id, msg.id, "prize-board")
        prize_sig[guild.id] = sig
    except discord.HTTPException as ex:
        log.warning("could not update the #premi image: %s", ex)


async def update_league_board(guild: discord.Guild):
    """Re-render the self-updating league message (always the current month)."""
    try:
        await update_prize_board(guild)
    except Exception:
        log.exception("prize board refresh failed")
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


@tree.command(name="pike", description="Vetëm themeluesi: shto ose hiq pikë lige një anëtari")
@app_commands.rename(utente="anetari", punti="pike", motivo="arsyeja")
@app_commands.describe(utente="Anëtari", punti="Pikët që shtohen (me minus për t'i hequr)", motivo="Pse")
@app_commands.default_permissions(manage_guild=True)
async def punti(inter: discord.Interaction, utente: discord.Member, punti: int, motivo: str):
    month = time.strftime("%Y-%m")
    db.league_bonus(inter.guild_id, month, utente.id, punti)
    await inter.response.send_message(
        f"{punti:+d} pikë për {utente.mention} në ligën e {month_label(month)}. Arsyeja: {motivo}", ephemeral=True)
    staff = discord.utils.get(inter.guild.text_channels, name=CH["staff-chat"])
    if staff:
        await staff.send(f"📝 {inter.user.mention} i dha **{punti:+d} pikë** {utente.mention}. Arsyeja: {motivo}")
    try:
        await update_league_board(inter.guild)
    except Exception:
        log.exception("league board refresh after /punti failed")


BACKUP_DIR = os.environ.get("BACKUP_DIR", "backups")
BACKUP_KEEP = 14


@tasks.loop(hours=6)
async def daily_backup():
    """One copy of the database per day, last 14 days kept."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    path = os.path.join(BACKUP_DIR, f"bot-{time.strftime('%Y-%m-%d')}.db")
    if not os.path.exists(path):
        db.backup(path)
        log.info("backup written: %s", path)
    files = sorted(f for f in os.listdir(BACKUP_DIR) if f.startswith("bot-") and f.endswith(".db"))
    for old in files[:-BACKUP_KEEP]:
        os.remove(os.path.join(BACKUP_DIR, old))


@tree.command(name="rank", description="Pozicioni në ligë dhe në elo, yti ose i një anëtari tjetër (e sheh vetëm ti)")
@app_commands.rename(utente="anetari")
@app_commands.describe(utente="Anëtari që do të shohësh (lëre bosh për veten)")
async def rank(inter: discord.Interaction, utente: discord.Member | None = None):
    await inter.response.defer(ephemeral=True)
    gid = inter.guild_id
    self_check = utente is None or utente.id == inter.user.id
    uid = inter.user.id if self_check else utente.id
    player_id = db.player_of(gid, uid)
    if not player_id:
        msg = ("Fillimisht verifikohu me FACEIT me `/lidh`." if self_check
               else f"{utente.display_name} nuk e ka lidhur ende FACEIT.")
        await inter.followup.send(msg, ephemeral=True)
        return
    month = time.strftime("%Y-%m")
    rows = league_rows(inter.guild, month)
    nick = next((n for u, _, n in db.guild_links(gid) if u == uid), None) or (utente.display_name if utente else "")
    title = "Renditjet e tua" if self_check else f"Renditjet e {nick}"
    lines = [f"## {title} · {month_label(month)}"]
    pos = next((i for i, r in enumerate(rows, start=1) if r["user_id"] == uid), None)
    if pos:
        r = rows[pos - 1]
        lines.append(f"**Liga:** vendi {pos} nga {len(rows)} · **{r['points']} pikë** · {r['wins']} F – {r['losses']} H")
        if pos > 1:
            gap = rows[pos - 2]["points"] - r["points"]
            verb = "Të duhen edhe" if self_check else "I duhen edhe"
            lines.append(f"{verb} **{gap + 1} pikë** për të kaluar {rows[pos - 2]['nickname']}.")
    else:
        lines.append("**Liga:** asnjë ndeshje këtë muaj." +
                     (" Luaj në FACEIT dhe pikët vijnë vetë." if self_check else ""))
    ranking = elo_ranking.get(gid)
    if ranking is None:
        try:
            await update_leaderboard(inter.guild)
        except Exception:
            log.exception("elo refresh for /rank failed")
        ranking = elo_ranking.get(gid, [])
    epos = next((i for i, (u, _) in enumerate(ranking, start=1) if u == uid), None)
    if epos:
        lines.append(f"**Elo:** vendi {epos} nga {len(ranking)} · **{ranking[epos - 1][1]} elo**")
    await inter.followup.send("\n".join(lines), ephemeral=True)


@tree.command(name="liga", description="Renditja e ligës së muajit: +15 për fitore, -9 për humbje")
async def league(inter: discord.Interaction):
    await inter.response.defer()
    month = time.strftime("%Y-%m")
    png = render_league(inter.guild.name, month_label(month), league_rows(inter.guild, month),
                        db.min_stack(inter.guild_id))
    await inter.followup.send(file=discord.File(png, filename="league.png"))


def _copy(buf) -> io.BytesIO:
    """A fresh readable copy of a PNG buffer (discord.File consumes the stream)."""
    buf.seek(0)
    return io.BytesIO(buf.read())


@tasks.loop(hours=1)
async def league_month_end():
    """On the first hours of a new month, announce last month's winner once per server."""
    now = time.localtime()
    if now.tm_mday == 1 and now.tm_hour < 1:
        return  # give the last matches of the month an hour to be counted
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
        text = f"🏆 **Liga e {month_label(prev)} mbaroi!**"
        if rows:
            text += f"\n🥇 <@{rows[0]['user_id']}> me **{rows[0]['points']} pikë**"
            if len(rows) > 1:
                text += f"\n🥈 <@{rows[1]['user_id']}> me {rows[1]['points']} pikë"
            if len(rows) > 2:
                text += f"\n🥉 <@{rows[2]['user_id']}> me {rows[2]['points']} pikë"
            text += "\nUrime! Stafi do t'ju kontaktojë për çmimet. Liga e re ka filluar tashmë. 🎯"
        prizes = discord.utils.get(guild.text_channels, name=CH["premi"])
        await (prizes or channel).send(text, file=discord.File(_copy(png), filename="league-finale.png"))
        # Archive: the final standings of every month in #storico-league, and a copy to the founder
        archive = discord.utils.get(guild.text_channels, name=CH["storico-league"])
        if archive:
            try:
                await archive.send(f"## 📁 Liga e {month_label(prev)}",
                                   file=discord.File(_copy(png), filename=f"league-{prev}.png"))
            except discord.HTTPException as ex:
                log.warning("could not post to #storico-league: %s", ex)
        try:
            owner = guild.owner or await guild.fetch_member(guild.owner_id)
            lines = [f"📁 Renditja përfundimtare e ligës së **{month_label(prev)}** në **{guild.name}**."]
            for i, r in enumerate(rows[:3], start=1):
                lines.append(f"{i}. {r['nickname']} · {r['points']} pikë ({r['wins']} F – {r['losses']} H)")
            await owner.send("\n".join(lines), file=discord.File(_copy(png), filename=f"league-{prev}.png"))
        except (discord.HTTPException, AttributeError) as ex:
            log.warning("could not DM the final standings to the founder: %s", ex)


@league_month_end.before_loop
async def before_league_month_end():
    await client.wait_until_ready()


def _role(guild: discord.Guild, key: str) -> discord.Role | None:
    spec = next(r for r in server_layout.ROLES if r["key"] == key)
    return discord.utils.get(guild.roles, name=spec["name"])


class VerifyView(discord.ui.View):
    def __init__(self, emoji=None):
        super().__init__(timeout=None)
        if emoji is not None:
            self.verify.emoji = emoji

    @discord.ui.button(label="Verifikohu me FACEIT", emoji="✅", style=discord.ButtonStyle.success,
                       custom_id="setup:verify")
    async def verify(self, inter: discord.Interaction, _b: discord.ui.Button):
        role = _role(inter.guild, "member")
        if role is None:
            await inter.response.send_message("Roli Anëtar nuk ekziston: njofto stafin.", ephemeral=True)
            return
        if role in inter.user.roles and db.player_of(inter.guild_id, inter.user.id):
            await inter.response.send_message("Je verifikuar tashmë! 👍", ephemeral=True)
            return
        await send_login_link(inter)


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


class ConfirmRebuild(discord.ui.View):
    """Asks the admin to confirm before wiping the server."""
    def __init__(self, author_id: int, name: str):
        super().__init__(timeout=120)
        self.author_id, self.name = author_id, name

    async def interaction_check(self, inter: discord.Interaction) -> bool:
        return inter.user.id == self.author_id

    @discord.ui.button(label="Po, fshi dhe rikrijo gjithçka", style=discord.ButtonStyle.danger, emoji="⚠️")
    async def confirm(self, inter: discord.Interaction, _b: discord.ui.Button):
        self.stop()
        await inter.response.edit_message(content="⏳ Po e rindërtoj serverin, duhet rreth një minutë…", view=None)
        try:
            summary = await rebuild_server(inter.guild, inter.user, self.name)
        except discord.HTTPException as ex:
            log.exception("rebuild failed")
            summary = f"❌ Diçka shkoi keq: {ex}. Kontrollo që roli im të jetë në krye dhe të ketë Administrator."
        try:
            await inter.user.send(summary)
        except discord.HTTPException:
            pass

    @discord.ui.button(label="Anulo", style=discord.ButtonStyle.secondary)
    async def cancel(self, inter: discord.Interaction, _b: discord.ui.Button):
        self.stop()
        await inter.response.edit_message(content="U anulua, nuk preka asgjë.", view=None)


@tree.command(name="rindertoserverin", description="Fshin gjithçka dhe rikrijon serverin e komunitetit nga e para")
@app_commands.rename(nome="emri")
@app_commands.describe(nome="Emri i komunitetit në tekstet e mirëseardhjes dhe rregullave (si parazgjedhje emri i serverit)")
@app_commands.default_permissions(administrator=True)
async def setupserver(inter: discord.Interaction, nome: str | None = None):
    if not inter.guild.me.guild_permissions.administrator:
        await inter.response.send_message(
            "Më duhet leja **Administrator** dhe roli im duhet të jetë **në krye** të listës së roleve.",
            ephemeral=True)
        return
    await inter.response.send_message(
        "⚠️ **Kujdes:** fshij **të gjitha kanalet dhe kategoritë** e serverit, me mesazhet e tyre, "
        "dhe rikrijoj gjithçka nga e para: rolet, lejet, verifikimin FACEIT, ligën dhe renditjet.\n"
        "Lojtarët e lidhur dhe pikët e ligës mbeten të ruajtura. Të vazhdoj?",
        view=ConfirmRebuild(inter.user.id, nome or inter.guild.name), ephemeral=True)


def _layout_channels():
    """[(category, name, profile, topic, kind)] from server_layout.LAYOUT."""
    out = []
    for cat_name, channels in server_layout.LAYOUT:
        for entry in channels:
            name, profile, topic = entry[0], entry[1], entry[2]
            kind = entry[3] if len(entry) > 3 else "text"
            out.append((cat_name, name, profile, topic, kind))
    return out


def _slug(name: str, kind: str) -> str:
    return name.lower().replace(" ", "-") if kind == "text" else name


def _same_overwrites(chan, wanted: dict) -> bool:
    have = {k.id: v.pair() for k, v in chan.overwrites.items()}
    want = {k.id: v.pair() for k, v in wanted.items()}
    return have == want


async def sync_server(guild: discord.Guild, founder: discord.Member | None = None,
                      name: str | None = None) -> dict:
    """Make the server match server_layout: create what's missing, fix what differs, delete nothing."""
    name = name or db.managed_name(guild.id) or guild.name
    db.set_managed(guild.id, name)
    report = {"created": [], "fixed": [], "extra": []}

    # Roles
    roles = {}
    for spec in server_layout.ROLES:
        perms = discord.Permissions(**{p: True for p in spec["perms"]})
        role = discord.utils.get(guild.roles, name=spec["name"])
        if role is None:
            role = await guild.create_role(
                name=spec["name"], colour=discord.Colour(spec["color"]), hoist=spec["hoist"],
                permissions=perms, mentionable=spec.get("mentionable", False), reason="sync layout")
            report["created"].append(f"@{spec['name']}")
        elif role.permissions != perms or role.hoist != spec["hoist"] or role.colour.value != spec["color"]:
            await role.edit(permissions=perms, hoist=spec["hoist"], colour=discord.Colour(spec["color"]),
                            reason="sync layout")
            report["fixed"].append(f"@{spec['name']}")
        roles[spec["key"]] = role
    # FACEIT logo as a server emoji, used on the login and match room buttons
    if discord.utils.get(guild.emojis, name=FACEIT_EMOJI) is None and os.path.exists(FACEIT_ICON):
        try:
            with open(FACEIT_ICON, "rb") as fh:
                await guild.create_custom_emoji(name=FACEIT_EMOJI, image=fh.read(), reason="sync layout")
            report["created"].append(f":{FACEIT_EMOJI}:")
        except discord.HTTPException as ex:
            log.warning("could not upload the FACEIT emoji: %s", ex)
    if any(r.startswith("@") for r in report["created"]):
        try:
            top = guild.me.top_role.position
            order = {roles[s["key"]]: max(top - 1 - i, 1) for i, s in enumerate(server_layout.ROLES)}
            await guild.edit_role_positions(positions=order, reason="sync layout")
        except discord.HTTPException as ex:
            log.warning("role reorder failed: %s", ex)
    if founder is not None:
        try:
            await founder.add_roles(roles["founder"], roles["member"], reason="setup")
        except discord.HTTPException:
            pass

    # Categories and channels
    ch, fresh = {}, set()
    for cat_index, (cat_name, _) in enumerate(server_layout.LAYOUT):
        category = discord.utils.get(guild.categories, name=cat_name)
        if category is None:
            category = await guild.create_category(cat_name, position=cat_index, reason="sync layout")
            report["created"].append(cat_name)
        ch[("cat", cat_name)] = category
    for pos, (cat_name, cname, profile, topic, kind) in enumerate(_layout_channels()):
        category = ch[("cat", cat_name)]
        wanted = _overwrites(guild, profile, roles)
        pool = guild.voice_channels if kind == "voice" else guild.text_channels
        chan = discord.utils.get(pool, name=_slug(cname, kind))
        if chan is None:
            if kind == "voice":
                chan = await guild.create_voice_channel(cname, category=category, overwrites=wanted,
                                                        user_limit=0, reason="sync layout")
            else:
                chan = await guild.create_text_channel(cname, category=category, topic=topic,
                                                       overwrites=wanted, reason="sync layout")
            report["created"].append(("#" if kind == "text" else "🔊 ") + cname)
            fresh.add(cname)
        else:
            changes = {}
            if chan.category_id != category.id:
                changes["category"] = category
            if not _same_overwrites(chan, wanted):
                changes["overwrites"] = wanted
            if kind == "text" and topic and chan.topic != topic:
                changes["topic"] = topic
            if changes:
                await chan.edit(**changes, reason="sync layout")
                report["fixed"].append(("#" if kind == "text" else "🔊 ") + cname)
        ch[cname] = chan

    known = {_slug(c[1], c[4]) for c in _layout_channels()} | {c[0] for c in server_layout.LAYOUT}
    report["extra"] = [c.name for c in guild.channels if c.name not in known]

    # Banners: the first message of a channel. Added later to an existing channel, the bot's own
    # text/board below it are re-posted so the banner stays on top.
    here = os.path.dirname(os.path.abspath(__file__))
    for cname, rel in getattr(server_layout, "BANNERS", {}).items():
        path = os.path.join(here, rel)
        if cname not in ch or not os.path.exists(path):
            continue
        chan = ch[cname]
        data = open(path, "rb").read()
        h = hashlib.sha1(data).hexdigest()
        rec = db.banner_msg(guild.id, chan.id)
        fname = os.path.basename(path)
        if rec and rec[1] == h:
            continue
        if rec:
            try:
                msg = await chan.fetch_message(rec[0])
                await msg.edit(attachments=[discord.File(path, filename=fname)])
                db.set_banner_msg(guild.id, chan.id, msg.id, h)
                report["fixed"].append(f"banner #{cname}")
                continue
            except discord.NotFound:
                pass
        # New banner: clear the bot's messages below it so they come back after the image
        if cname not in fresh:
            old = db.content_msg(guild.id, chan.id)
            if old:
                try:
                    await (await chan.fetch_message(old[0])).delete()
                except discord.HTTPException:
                    pass
                db.drop_content_msg(guild.id, chan.id)
            elif cname in server_layout.CONTENT:
                # untracked text from an older setup: remove it, the content step re-posts it below
                try:
                    async for m in chan.history(limit=20, oldest_first=True):
                        if m.author.id == client.user.id and m.content:
                            await m.delete()
                except (discord.HTTPException, AttributeError):
                    pass
            for board, drop in ((CH["league"], db.drop_league_board), (CH["classifica-elo"], db.drop_leaderboard)):
                if cname == board:
                    rec_b = db.league_board(guild.id) if board == CH["league"] else db.leaderboard(guild.id)
                    if rec_b:
                        try:
                            await (await chan.fetch_message(rec_b[1])).delete()
                        except discord.HTTPException:
                            pass
                    drop(guild.id)
        msg = await chan.send(file=discord.File(path, filename=fname))
        db.set_banner_msg(guild.id, chan.id, msg.id, h)
        if cname not in fresh:
            report["created"].append(f"banner #{cname}")

    # Banners removed from the layout: delete the bot's banner message there
    wanted_banners = set(getattr(server_layout, "BANNERS", {}))
    for cname, chan in [(k, v) for k, v in ch.items() if isinstance(k, str)]:
        if cname in wanted_banners:
            continue
        rec = db.banner_msg(guild.id, chan.id)
        if not rec:
            continue
        try:
            await (await chan.fetch_message(rec[0])).delete()
        except discord.HTTPException:
            pass
        db.drop_banner_msg(guild.id, chan.id)
        report["fixed"].append(f"u hoq banneri #{cname}")

    # Bot-written content (welcome, rules, ...): posted once, then edited whenever the text changes
    def cid(n):
        return ch[n].id if n in ch else 0
    fmt = dict(name=name, rules=cid(CH["regole"]), verify=cid(CH["verifica"]), league=cid(CH["league"]),
               prizes=cid(CH["premi"]), scout=cid(CH["scout"]), comandi=cid(CH["comandi"]),
               compagni=cid(CH["cerco-compagni"]))
    profiles = {c[1]: c[2] for c in _layout_channels()}
    for cname, text in server_layout.CONTENT.items():
        if cname not in ch:
            continue
        chan = ch[cname]
        body = text.format(**fmt)
        view = VerifyView(faceit_emoji(guild, "✅")) if cname == CH["verifica"] else None
        # the verify button's emoji is part of the message too
        h = hashlib.sha1((body + (str(view.verify.emoji) if view else "")).encode()).hexdigest()
        rec = db.content_msg(guild.id, chan.id)
        msg = None
        if rec:
            if rec[1] == h:
                continue
            try:
                msg = await chan.fetch_message(rec[0])
            except discord.NotFound:
                msg = None
        elif cname not in fresh:
            # Server made before content tracking: adopt the bot's own first message in the channel
            # (never a reply to a slash command, e.g. an old /scout answer)
            try:
                async for m in chan.history(limit=20, oldest_first=True):
                    if (m.author.id == client.user.id and m.content
                            and getattr(m, "interaction_metadata", None) is None):
                        msg = m
                        break
            except (discord.HTTPException, AttributeError):
                msg = None
        if msg is not None:
            if msg.content != body or view:
                await msg.edit(content=body, **({"view": view} if view else {}))
                report["fixed"].append(f"teksti #{cname}")
        else:
            msg = await chan.send(body, **({"view": view} if view else {}))
            if cname not in fresh:
                report["created"].append(f"teksti #{cname}")
            if profiles.get(cname) == "members":
                # Members chat here: pin the guide so it stays reachable
                try:
                    await msg.pin(reason="sync layout")
                except discord.HTTPException as ex:
                    log.warning("pin failed in #%s: %s", cname, ex)
        db.set_content_msg(guild.id, chan.id, msg.id, h)

    # Features wired to the layout channels
    if CH["partite"] in ch:
        db.set_channel(guild.id, ch[CH["partite"]].id)
    lb = db.league_board(guild.id)
    if CH["league"] in ch and (not lb or client.get_channel(lb[0]) is None or CH["league"] in fresh):
        msg = await ch[CH["league"]].send("Po përgatis renditjen e ligës…")
        db.set_league_board(guild.id, ch[CH["league"]].id, msg.id)
        await update_league_board(guild)
    eb = db.leaderboard(guild.id)
    if CH["classifica-elo"] in ch and (not eb or client.get_channel(eb[0]) is None or CH["classifica-elo"] in fresh):
        msg = await ch[CH["classifica-elo"]].send("Po përgatis renditjen elo…")
        db.set_leaderboard(guild.id, ch[CH["classifica-elo"]].id, msg.id)
        await update_leaderboard(guild)
    db.set_level_roles(guild.id, True)
    report["channels"] = ch
    try:
        await update_prize_board(guild)
    except Exception:
        log.exception("prize board refresh failed")
    return report


def _report_text(report: dict) -> str:
    lines = []
    if report["created"]:
        lines.append("🆕 **U krijuan:** " + ", ".join(report["created"]))
    if report["fixed"]:
        lines.append("🔧 **U rregulluan:** " + ", ".join(report["fixed"]))
    if report["extra"]:
        lines.append("ℹ️ **Në server, por jo në layout** (nuk i prek): " + ", ".join(report["extra"]))
    return "\n".join(lines) or "Gjithçka në rregull, asnjë ndryshim."


@tree.command(name="sinkronizo", description="Krijon kanalet dhe rolet që mungojnë nga layout-i, pa fshirë asgjë")
@app_commands.default_permissions(administrator=True)
async def sincronizza(inter: discord.Interaction):
    await inter.response.defer(ephemeral=True)
    try:
        report = await sync_server(inter.guild)
    except discord.Forbidden:
        await inter.followup.send("Më duhet **Administrator** dhe roli im **në krye** të listës.", ephemeral=True)
        return
    await inter.followup.send(_report_text(report)[:1900], ephemeral=True)


async def sync_all_managed():
    """At startup: bring every managed server in line with the layout; tell the staff what changed."""
    for guild_id, _ in db.managed():
        guild = client.get_guild(guild_id)
        if guild is None:
            continue
        try:
            report = await sync_server(guild)
        except Exception:
            log.exception("layout sync failed in %s", guild_id)
            continue
        if report["created"] or report["fixed"]:
            staff = report["channels"].get(CH["staff-chat"])
            if staff:
                await staff.send("🔄 **Layout-i u përditësua pas rinisjes**\n" + _report_text(report)[:1800])


async def rebuild_server(guild: discord.Guild, founder: discord.Member, name: str) -> str:
    """Wipe channels and our roles, then build everything again from the layout."""
    for chan in list(guild.channels):
        try:
            await chan.delete(reason="setupserver: rebuild")
        except discord.HTTPException as ex:
            log.warning("could not delete %s: %s", chan, ex)
    spec_names = {s["name"] for s in server_layout.ROLES} | set(server_layout.OLD_ROLES)
    for role in list(guild.roles):
        if role.name in spec_names:
            try:
                await role.delete(reason="setupserver: rebuild")
            except discord.HTTPException as ex:
                log.warning("could not delete role %s: %s", role, ex)
    db.drop_leaderboard(guild.id)
    db.drop_league_board(guild.id)
    report = await sync_server(guild, founder, name)
    member_role = _role(guild, "member")
    for user_id, _, _ in db.guild_links(guild.id):
        member = guild.get_member(user_id)
        if member and member_role and member_role not in member.roles:
            try:
                await member.add_roles(member_role, reason="setupserver: already verified")
            except discord.HTTPException:
                pass
    try:
        await sync_guild_levels(guild)
        roles_note = "🎨 Rolet e niveleve FACEIT janë aktive."
    except discord.Forbidden:
        roles_note = "⚠️ Vendos rolin tim **në krye** të listës së roleve, pastaj nise përsëri /rindertoserverin."
    login_note = ("🔐 Verifikimi me FACEIT është aktiv." if oauth.enabled() else
                  "⚠️ Verifikimi me FACEIT **nuk është konfiguruar ende**: deri atëherë askush nuk mund të hyjë.")
    names = [c[1] for c in _layout_channels()]
    summary = (f"✅ **{guild.name} është gati!**\n"
               f"Kanalet: {', '.join('#' + c for c in names)}\n{roles_note}\n{login_note}\n"
               f"Kush hyn sheh vetëm mirëseardhjen, rregullat dhe verifikimin derisa të verifikohet me FACEIT.")
    staff = report["channels"].get(CH["staff-chat"])
    if staff:
        await staff.send(summary)
    return summary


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
        reason = newest.get("reason") or newest.get("type") or "arsyeja nuk tregohet"
        channel_id = db.channel(guild_id)
        channel = client.get_channel(channel_id) if channel_id else None
        db.mark_announced(guild_id, match_id, pid)
        if channel is None:
            continue
        day = it_date(played_at)
        await channel.send(
            f"⚠️ **{nick}**, me të cilin keni luajtur në **{map_name}** më {day}, "
            f"**u ndalua nga FACEIT**. Arsyeja: *{reason}*.\n"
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
    if not daily_backup.is_running():
        daily_backup.start()
    log.info("Online as %s in %d servers", client.user, len(client.guilds))
    await sync_all_managed()


if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
