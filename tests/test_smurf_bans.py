import asyncio, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t6.db")
if os.path.exists("/tmp/t6.db"): os.remove("/tmp/t6.db")
import bot
def pl(pid,nick,k,d,res):
    return {"player_id":pid,"nickname":nick,"player_stats":{"Kills":str(k),"Deaths":str(d),"Assists":"2","K/D Ratio":f"{k/d:.2f}","ADR":"80","Headshots %":"40","MVPs":"1","Result":res}}
raw={"rounds":[{"round_stats":{"Map":"de_inferno","Score":"9 / 13","Rounds":"22"},"teams":[
 {"team_id":"A","team_stats":{"Team":"team_F","Final Score":"9"},"players":[pl("p1","Fatbardh",18,17,"0"),pl("a2","mate",10,18,"0")]},
 {"team_id":"B","team_stats":{"Team":"team_X","Final Score":"13"},"players":[pl("s1","SmurfBoy",32,10,"1"),pl("b2","normal",15,14,"1"),pl("b3","lucky",20,12,"1")]}]}]}
bans={"s1":[],"b2":[],"b3":[],"a2":[]}
async def ms(mid): return raw
async def pbi(pid): return {"games":{"cs2":{"skill_level":9 if pid=="s1" else 7}}}
async def life(pid): return {"Matches":"54" if pid=="s1" else "800","Win Rate %":"71","Average K/D Ratio":"1.62" if pid=="s1" else "1.4"}
async def fb(pid): return list(bans.get(pid,[]))
bot.faceit.match_stats=ms; bot.faceit.player_by_id=pbi; bot.faceit.lifetime_stats=life; bot.faceit.bans=fb
bot.db.link(1,111,"p1","Fatbardh"); bot.db.set_channel(1,99)
sent=[]
class Ch:
    async def send(self, content=None, **kw): sent.append(content)
bot.client.get_channel=lambda c: Ch()
async def main():
    bot.pending[(1,"m1")]=time.time()
    await bot.process_pending(); await asyncio.sleep(1.5)
    print(sent[0])
    print("watched:", [r[3] for r in bot.db.watched(0)])
    bans["s1"]=[{"reason":"cheating","type":"permanent"}]
    await bot.ban_check.coro()
    print(sent[-1])
    await bot.ban_check.coro(); print("announced once:", len(sent))
asyncio.run(main())
