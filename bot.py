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
from card import render_card
from db import DB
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
    for p in ours:
        p["badges"] = badges_for(p, everyone)
    # If linked players are on both teams, report from the first one's perspective.
    won = ours[0]["won"]
    ours.sort(key=lambda x: x["kills"], reverse=True)
    mvp = None
    if len(ours) > 1:
        mvp = max(ours, key=lambda p: p["adr"] + p["kd"] * 30 + p["mvps"] * 3)["nickname"]
    png = render_card({"map": m["map"], "score": m["score"], "won": won}, ours, mvp)

    view = discord.ui.View()
    view.add_item(discord.ui.Button(
        label="Match room", style=discord.ButtonStyle.link,
        url=f"https://www.faceit.com/en/cs2/room/{match_id}",
    ))
    return {
        "content": " ".join(f"<@{p['user_id']}>" for p in ours),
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
            await channel.send(**report)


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
    msg = f"Linked to **{player['nickname']}** (level {cs2.get('skill_level')}, {cs2.get('faceit_elo')} elo)."
    if not db.channel(guild_id):
        msg += "\nAn admin still needs to pick the report channel with `/channel`."
    return msg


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
        await inter.response.send_modal(LinkModal())


@tree.command(name="link", description="Link your FACEIT account")
@app_commands.describe(nickname="Your FACEIT nickname", user="Admins only: link this member instead of yourself")
async def link(inter: discord.Interaction, nickname: str, user: discord.Member | None = None):
    target = user or inter.user
    if target.id != inter.user.id and not inter.user.guild_permissions.manage_guild:
        await inter.response.send_message("Only admins can link other users.", ephemeral=True)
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
    ok = db.unlink(inter.guild_id, target.id)
    await inter.response.send_message(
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
        await inter.followup.send(**report)
    else:
        await inter.followup.send("Stats not available yet.")


async def setup_hook():
    client.add_view(LinkView())


client.setup_hook = setup_hook


@client.event
async def on_ready():
    await tree.sync()
    if not poll.is_running():
        poll.start()
    log.info("Online as %s in %d servers", client.user, len(client.guilds))


if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
