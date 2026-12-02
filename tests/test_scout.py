import asyncio, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t7.db")
if os.path.exists("/tmp/t7.db"): os.remove("/tmp/t7.db")
import bot, scout
mid="1-e3733c6c-82a4-425c-808f-23cd1b1aa352"
print(scout.match_id_from(f"https://www.faceit.com/it/cs2/room/{mid}/scoreboard"))
details={"teams":{"faction1":{"roster":[{"player_id":"p1","nickname":"Fatbardh"}]},
 "faction2":{"roster":[{"player_id":f"o{i}","nickname":f"enemy{i}"} for i in range(5)]}}}
async def md(m): return details
async def pbi(pid): return {"nickname":pid,"games":{"cs2":{"skill_level":9 if pid=="o0" else 6,"faceit_elo":2100 if pid=="o0" else 1200}}}
async def ps(pid):
    segs=[{"type":"Map","mode":"5v5","label":"de_mirage","stats":{"Matches":"40","Win Rate %":"65","Average K/D Ratio":"1.2"}},
          {"type":"Map","mode":"5v5","label":"de_nuke","stats":{"Matches":"12","Win Rate %":"33","Average K/D Ratio":"0.9"}},
          {"type":"Map","mode":"5v5","label":"de_inferno","stats":{"Matches":"25","Win Rate %":"52","Average K/D Ratio":"1.0"}}]
    life={"Matches":"60" if pid=="o0" else "500","Win Rate %":"72" if pid=="o0" else "50","Average K/D Ratio":"1.7" if pid=="o0" else "1.0","Recent Results":["1","1","0","1","1"]}
    return {"lifetime":life,"segments":segs}
async def life(pid): return (await ps(pid))["lifetime"]
bot.faceit.match_details=md; bot.faceit.player_by_id=pbi; bot.faceit.player_stats=ps; bot.faceit.lifetime_stats=life
bot.db.link(1,111,"p1","Fatbardh")
class Resp:
    async def defer(self, **k): pass
    async def send_message(self, *a, **k): print("SEND", a, k)
class FU:
    async def send(self, *a, embed=None, **k):
        if embed:
            print(embed.title); print(embed.description); [print("-",f.name,":",f.value) for f in embed.fields]; print(embed.footer.text)
        else: print(a)
class I: guild_id=1; response=Resp(); followup=FU()
asyncio.run(bot.scout_cmd.callback(I(), f"https://www.faceit.com/en/cs2/room/{mid}"))
