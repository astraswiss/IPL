import asyncio, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t11.db")
if os.path.exists("/tmp/t11.db"): os.remove("/tmp/t11.db")
import bot
def pl(pid,res): return {"player_id":pid,"nickname":pid,"player_stats":{"Kills":"10","Deaths":"10","K/D Ratio":"1","Result":res}}
st={"r":"0"}
async def ms(m): return {"rounds":[{"round_stats":{"Map":"de_mirage"},"teams":[{"team_id":"A","team_stats":{"Final Score":"5"},"players":[pl("solo",st["r"]),pl("r1",st["r"])]},{"team_id":"B","team_stats":{"Final Score":"13"},"players":[pl("o1","1")]}]}]}
async def lt(p): return {}
async def pb(p): return {}
async def fb(p): return []
bot.faceit.match_stats=ms; bot.faceit.lifetime_stats=lt; bot.faceit.player_by_id=pb; bot.faceit.bans=fb
bot.db.link(1,7,"solo","Fatbardh"); bot.db.set_channel(1,9)
sent=[]
class Ch:
    async def send(self, content=None, **k): sent.append(content)
bot.client.get_channel=lambda c: Ch()
async def main():
    bot.pending[(1,"m1")]=time.time(); await bot.process_pending()
    st["r"]="1"; bot.pending[(1,"m2")]=time.time(); await bot.process_pending()
    print(sent[0].splitlines()[-1]); print(sent[1].splitlines()[-1])
    print(bot.db.league_table(1, time.strftime("%Y-%m")))
asyncio.run(main())
