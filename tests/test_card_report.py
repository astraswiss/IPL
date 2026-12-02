import asyncio, os, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t3.db")
if os.path.exists("/tmp/t3.db"): os.remove("/tmp/t3.db")
import bot
raw = {"rounds":[{"round_stats":{"Map":"de_mirage","Score":"13 / 9","Rounds":"22"},
 "teams":[{"team_id":"A","players":[
   {"player_id":"p1","nickname":"Fatbardh","player_stats":{"Kills":"24","Deaths":"14","Assists":"5","K/D Ratio":"1.71","ADR":"98.2","Headshots %":"52","MVPs":"5","Result":"1"}},
   {"player_id":"p2","nickname":"Marco","player_stats":{"Kills":"4","Deaths":"18","Assists":"2","K/D Ratio":"0.22","ADR":"31.4","Headshots %":"25","MVPs":"0","Result":"1"}}]}]}]}
async def fake_stats(mid): return raw
bot.faceit.match_stats=fake_stats
bot.db.link(1,111,"p1","Fatbardh"); bot.db.link(1,222,"p2","Marco")
async def main():
    r = await bot.build_report(1,"1-abc")
    print(r["content"], r["file"].filename, [i.url for i in r["view"].children])
    open("/tmp/card_bot.png","wb").write(r["file"].fp.read())
asyncio.run(main())
