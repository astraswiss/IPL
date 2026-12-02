"""FACEIT match reports for Discord servers.

Commands:
  /link nickname   collega il tuo account FACEIT
  /unlink          scollega
  /canale          (admin) imposta il canale dove arrivano i referti
  /ultima          mostra subito il referto della tua ultima partita
"""
import asyncio
import logging
import os

import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

from db import DB
from faceit import Faceit, FaceitError, parse_stats
from roast import make_roast, pick_mvp_and_worst

load_dotenv()
DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]
FACEIT_API_KEY = os.environ["FACEIT_API_KEY"]
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY") or None
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "180"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")

db = DB(os.environ.get("DB_PATH", "bot.db"))
faceit = Faceit(FACEIT_API_KEY)

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)


async def build_report(guild_id: int, match_id: str) -> discord.Embed | None:
    raw = await faceit.match_stats(match_id)
    m = parse_stats(raw)
    if not m:
        return None
    linked = {pid: uid for uid, pid, _ in db.guild_links(guild_id)}
    ours = [dict(p, user_id=linked[pid]) for pid, p in m["players"].items() if pid in linked]
    if not ours:
        return None

    won = ours[0]["won"]
    # If linked players are on both teams, report from the first one's perspective.
    color = discord.Color.green() if won else discord.Color.red()
    title = f"{'✅ Vittoria' if won else '❌ Sconfitta'} su {m['map']} · {m['score']}"
    e = discord.Embed(
        title=title, color=color, url=f"https://www.faceit.com/it/cs2/room/{match_id}"
    )
    for p in sorted(ours, key=lambda x: x["kills"], reverse=True):
        e.add_field(
            name=p["nickname"],
            value=(
                f"<@{p['user_id']}>\n"
                f"**{p['kills']}/{p['deaths']}/{p['assists']}** · K/D {p['kd']:.2f}\n"
                f"ADR {p['adr']:.0f} · HS {p['hs']}%"
            ),
            inline=True,
        )
    mvp, worst = pick_mvp_and_worst(ours)
    e.add_field(name="🏆 MVP", value=mvp["nickname"], inline=False)
    target = worst or mvp
    roast = await make_roast(target, m["rounds"], target["won"], m["map"], ANTHROPIC_API_KEY)
    e.add_field(name="🔥 Il commento", value=roast, inline=False)
    e.set_footer(text="FACEIT · CS2")
    return e


async def post_report(guild_id: int, match_id: str):
    channel_id = db.channel(guild_id)
    if not channel_id:
        return
    channel = client.get_channel(channel_id)
    if channel is None:
        return
    if not db.mark_posted(guild_id, match_id):
        return  # already posted (e.g. several members in the same match)
    embed = await build_report(guild_id, match_id)
    if embed:
        await channel.send(embed=embed)


@tasks.loop(seconds=POLL_SECONDS)
async def poll():
    for player_id in db.all_player_ids():
        try:
            matches = await faceit.recent_matches(player_id, limit=5)
        except FaceitError as ex:
            log.warning("history failed for %s: %s", player_id, ex)
            continue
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
                try:
                    await post_report(guild_id, match_id)
                except Exception:
                    log.exception("report failed %s %s", guild_id, match_id)
        await asyncio.sleep(0.3)  # gentle on rate limits


@poll.before_loop
async def before_poll():
    await client.wait_until_ready()


@tree.command(name="link", description="Collega il tuo account FACEIT")
@app_commands.describe(nickname="Il tuo nickname FACEIT")
async def link(inter: discord.Interaction, nickname: str):
    await inter.response.defer(ephemeral=True)
    try:
        player = await faceit.player_by_nickname(nickname)
    except FaceitError:
        await inter.followup.send("FACEIT non risponde, riprova tra poco.", ephemeral=True)
        return
    if not player or "cs2" not in (player.get("games") or {}):
        await inter.followup.send(f"Non trovo **{nickname}** su FACEIT CS2.", ephemeral=True)
        return
    pid = player["player_id"]
    db.link(inter.guild_id, inter.user.id, pid, player["nickname"])
    if db.last_seen(pid) is None:
        recent = await faceit.recent_matches(pid, limit=1)
        if recent:
            db.set_last_seen(pid, recent[0]["match_id"])
    cs2 = player["games"]["cs2"]
    msg = f"Collegato a **{player['nickname']}** (livello {cs2.get('skill_level')}, {cs2.get('faceit_elo')} elo)."
    if not db.channel(inter.guild_id):
        msg += "\nUn admin deve ancora scegliere il canale con `/canale`."
    await inter.followup.send(msg, ephemeral=True)


@tree.command(name="unlink", description="Scollega il tuo account FACEIT")
async def unlink(inter: discord.Interaction):
    ok = db.unlink(inter.guild_id, inter.user.id)
    await inter.response.send_message("Scollegato." if ok else "Non eri collegato.", ephemeral=True)


@tree.command(name="canale", description="Imposta questo canale per i referti delle partite")
@app_commands.default_permissions(manage_guild=True)
async def canale(inter: discord.Interaction):
    db.set_channel(inter.guild_id, inter.channel_id)
    await inter.response.send_message("I referti arriveranno in questo canale. 👍")


@tree.command(name="ultima", description="Referto della tua ultima partita FACEIT")
async def ultima(inter: discord.Interaction):
    await inter.response.defer()
    links = {uid: pid for uid, pid, _ in db.guild_links(inter.guild_id)}
    pid = links.get(inter.user.id)
    if not pid:
        await inter.followup.send("Prima collegati con `/link`.")
        return
    recent = await faceit.recent_matches(pid, limit=1)
    if not recent:
        await inter.followup.send("Nessuna partita trovata.")
        return
    embed = await build_report(inter.guild_id, recent[0]["match_id"])
    if embed:
        await inter.followup.send(embed=embed)
    else:
        await inter.followup.send("Stats non ancora disponibili.")


@client.event
async def on_ready():
    await tree.sync()
    if not poll.is_running():
        poll.start()
    log.info("Online come %s in %d server", client.user, len(client.guilds))


if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
