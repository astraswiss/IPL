"""/scout with a link: image with opponents, recent form, maps (ban/pick), parties and tips."""
import asyncio, os, sys, random
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t7.db")
if os.path.exists("/tmp/t7.db"): os.remove("/tmp/t7.db")
import bot, scout
mid = "1-e3733c6c-82a4-425c-808f-23cd1b1aa352"
assert scout.match_id_from(f"https://www.faceit.com/it/cs2/room/{mid}/scoreboard") == mid
names = ["RoccoAWP", "zKappa", "Ciccio1v5", "Tony_Flick_ConUnNomeLunghissimo", "ZioNico"]
details = {"status": "ONGOING", "teams": {
    "faction1": {"name": "team_Fatbardh", "roster": [{"player_id": "p1", "nickname": "Fatbardh"}]},
    "faction2": {"name": "team_RoccoAWP", "roster": [{"player_id": f"o{i}", "nickname": names[i]} for i in range(5)]}}}
async def md(m): return details
async def pbi(pid): return {"nickname": pid, "games": {"cs2": {"skill_level": 10 if pid == "o0" else 7, "faceit_elo": 2400 if pid == "o0" else 1500 + int(pid[-1]) * 40}}}
MAPS = [("de_mirage", 40, 65), ("de_nuke", 30, 38), ("de_inferno", 25, 52), ("de_ancient", 22, 47),
        ("de_dust2", 18, 58), ("de_anubis", 15, 44), ("de_train", 12, 50), ("de_vertigo", 30, 55)]
async def ps(pid):
    segs = [{"type": "Map", "mode": "5v5", "label": l, "stats": {"Matches": str(n), "Win Rate %": str(w), "Average K/D Ratio": "1.1"}} for l, n, w in MAPS]
    life = {"Matches": "60" if pid == "o0" else "800", "Win Rate %": "72" if pid == "o0" else "51",
            "Average K/D Ratio": "1.7" if pid == "o0" else "1.05", "Recent Results": ["1", "0", "1", "1", "1"]}
    return {"lifetime": life, "segments": segs}
async def life(pid): return (await ps(pid))["lifetime"]
async def rms(pid, limit=20):
    rnd = random.Random(pid)
    out = []
    for i in range(limit):
        shared = pid in ("o1", "o2", "o3") and i < 6          # o1-o3 queue together
        k, dth = rnd.randint(8, 30), rnd.randint(10, 22)
        out.append({"Match Id": f"shared{i}" if shared else f"{pid}-{i}", "Result": "1" if rnd.random() < .55 else "0",
                    "Kills": str(k), "Deaths": str(dth), "K/D Ratio": f"{k/dth:.2f}", "ADR": f"{rnd.uniform(55, 110):.1f}",
                    "Headshots %": str(rnd.randint(30, 65)), "Map": rnd.choice(["de_mirage", "de_nuke", "de_inferno", "de_ancient", "de_dust2", "de_anubis", "de_train"])})
    if pid == "o4":
        for x in out[:5]: x["Result"] = "0"
    return out
bot.faceit.match_details = md; bot.faceit.player_by_id = pbi; bot.faceit.player_stats = ps
bot.faceit.lifetime_stats = life; bot.faceit.recent_match_stats = rms
bot.db.link(1, 111, "p1", "Fatbardh")
sent = []
class Resp:
    async def defer(self, **k): pass
    async def send_message(self, *a, **k): sent.append((a, k))
class FU:
    async def send(self, *a, **k): sent.append((a, k))
class I: guild_id = 1; guild = None; response = Resp(); followup = FU(); user = type("U", (), {"id": 111})()
asyncio.run(bot.scout_cmd.callback(I(), f"https://www.faceit.com/en/cs2/room/{mid}"))
a, k = sent[-1]
files = k.get("files")
assert files and len(files) == 1, sent[-1]
open("/tmp/scout.png", "wb").write(files[0].fp.read())
# pure helpers
ps_ = [{"nickname": n, "recent": {"match_ids": ids}, "maps": {}} for n, ids in
       [("a", {1, 2, 3, 4}), ("b", {1, 2, 3}), ("c", {9}), ("d", {7, 8, 9, 10}), ("e", {7, 8, 10})]]
g = scout.parties(ps_)
assert sorted(sorted(m) for m, _ in g) == [["a", "b"], ["d", "e"]], g
s = scout.recent_summary([{"Result": "1", "Kills": "20", "Deaths": "10", "ADR": "90", "Map": "de_nuke", "Match Id": "x"},
                          {"Result": "0", "Kills": "10", "Deaths": "20", "ADR": "70", "Map": "de_nuke", "Match Id": "y"}])
assert s["n"] == 2 and s["winrate"] == 50 and s["kd"] == 1.0 and s["adr"] == 80 and s["form"] == [True, False]
assert scout.recent_summary([]) is None
print("scout image ok -> /tmp/scout.png")
