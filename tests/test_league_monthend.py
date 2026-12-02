import asyncio, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t9.db")
if os.path.exists("/tmp/t9.db"): os.remove("/tmp/t9.db")
import bot
def pl(pid,nick,k,d,res):
    return {"player_id":pid,"nickname":nick,"player_stats":{"Kills":str(k),"Deaths":str(d),"Assists":"2","K/D Ratio":f"{k/d:.2f}","ADR":"80","Headshots %":"40","MVPs":"1","Result":res}}
def raw(res_a):
    rb = "0" if res_a=="1" else "1"
    return {"rounds":[{"round_stats":{"Map":"de_mirage","Rounds":"22"},"teams":[
 {"team_id":"A","team_stats":{"Final Score":"13" if res_a=="1" else "9"},"players":[pl(f"p{i}",f"Mate{i}",15+i,14,res_a) for i in range(5)]},
 {"team_id":"B","team_stats":{"Final Score":"9" if res_a=="1" else "13"},"players":[pl(f"o{i}",f"Opp{i}",12,15,rb) for i in range(5)]}]}]}
state={"r":"1"}
async def ms(mid): return raw(state["r"])
async def pbi(pid): return {"games":{"cs2":{"skill_level":5}}}
async def life(pid): return {"Matches":"900","Win Rate %":"50","Average K/D Ratio":"1.0"}
async def fb(pid): return []
bot.faceit.match_stats=ms; bot.faceit.player_by_id=pbi; bot.faceit.lifetime_stats=life; bot.faceit.bans=fb
for i in range(5): bot.db.link(1,100+i,f"p{i}",f"Mate{i}")
bot.db.link(1,999,"x","Solo")
bot.db.set_min_stack(1,5)
bot.db.set_channel(1,99)
sent=[]
class Ch:
    async def send(self, content=None, file=None, **kw):
        sent.append(content)
        if file: open("/tmp/league_final.png","wb").write(file.fp.read())
bot.client.get_channel=lambda c: Ch()
class G:
    id=1; name="CS Italia"; text_channels=[]
    def get_member(self, uid): return None
bot.client.get_guild=lambda g: G()
async def main():
    bot.pending[(1,"m1")]=time.time(); await bot.process_pending()
    state["r"]="0"; bot.pending[(1,"m2")]=time.time(); await bot.process_pending()
    bot.pending[(1,"m2")]=time.time(); await bot.process_pending()  # duplicate
    print(sent[0].splitlines()[-1]); print(sent[1].splitlines()[-1])
    month=time.strftime("%Y-%m")
    print(bot.db.league_table(1, month))
    # fake previous month data, then month-end announcement
    bot.db.league_award(1,"old:A","2026-11",[100,101],True,15)
    bot.db.league_award(1,"old2:A","2026-11",[101],True,15)
    await bot.league_month_end.coro(); print(sent[-1])
    await bot.league_month_end.coro(); print("announced once:", sum(1 for s in sent if s and "is over" in s))
    open("/tmp/league.png","wb").write(bot.render_league("CS Italia", bot.month_label(month), bot.league_rows(G(), month)).read())
asyncio.run(main())
