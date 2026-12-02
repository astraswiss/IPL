import asyncio, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t12.db")
if os.path.exists("/tmp/t12.db"): os.remove("/tmp/t12.db")
import bot
def pl(pid,res): return {"player_id":pid,"nickname":pid,"player_stats":{"Kills":"10","Deaths":"10","K/D Ratio":"1","Result":res}}
async def ms(m): return {"rounds":[{"round_stats":{"Map":"de_mirage"},"teams":[{"team_id":"A","team_stats":{"Final Score":"13"},"players":[pl("solo","1")]},{"team_id":"B","team_stats":{"Final Score":"5"},"players":[pl("o1","0")]}]}]}
async def lt(p): return {}
async def pb(p): return {}
async def fb(p): return []
bot.faceit.match_stats=ms; bot.faceit.lifetime_stats=lt; bot.faceit.player_by_id=pb; bot.faceit.bans=fb
bot.db.link(1,7,"solo","Fatbardh"); bot.db.set_channel(1,9); bot.db.set_league_board(1,9,55)
edits=[]
class Msg:
    async def edit(self, content=None, attachments=None): edits.append(1); open("/tmp/lboard.png","wb").write(attachments[0].fp.read())
class Ch:
    async def send(self, content=None, **k): pass
    async def fetch_message(self, mid): return Msg()
class G:
    id=1; name="CS Italia"
    def get_member(self, u): return None
bot.client.get_channel=lambda c: Ch(); bot.client.get_guild=lambda g: G()
async def main():
    bot.pending[(1,"m1")]=time.time(); await bot.process_pending()
    print("board edits after match:", len(edits))
asyncio.run(main())
