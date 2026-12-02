import asyncio, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t4.db")
if os.path.exists("/tmp/t4.db"): os.remove("/tmp/t4.db")
import bot
state = {"rating": None}
def raw():
    st = {"Kills":"24","Deaths":"14","Assists":"5","K/D Ratio":"1.71","ADR":"98.2","Headshots %":"52","MVPs":"5","Result":"1"}
    if state["rating"]: st["FACEIT Rating"] = state["rating"]
    return {"rounds":[{"round_stats":{"Map":"de_mirage","Score":"13 / 9","Rounds":"22"},"teams":[{"team_id":"A","players":[{"player_id":"p1","nickname":"F","player_stats":st}]}]}]}
async def fs(mid): return raw()
async def fa(pid): return None
bot.faceit.match_stats=fs
bot.db.link(1,111,"p1","F"); bot.db.set_channel(1,99)
sent=[]
class Ch:
    async def send(self, **kw): sent.append(kw)
bot.client.get_channel = lambda cid: Ch()
async def main():
    bot.pending[(1,"m1")] = time.time()
    await bot.process_pending(); print("no rating yet -> sent:", len(sent), "pending:", len(bot.pending))
    state["rating"]="1.38"
    await bot.process_pending(); print("rating arrived -> sent:", len(sent), "pending:", len(bot.pending))
    bot.pending[(1,"m1")] = time.time()
    await bot.process_pending(); print("duplicate -> sent:", len(sent))
    state["rating"]=None
    bot.pending[(1,"m2")] = time.time() - 21*60
    await bot.process_pending(); print("timeout without rating -> sent:", len(sent))
asyncio.run(main())
