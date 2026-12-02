"""A report waiting for FACEIT stats survives a bot restart (automatic updates restart the bot)."""
import os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ.update(DISCORD_TOKEN="x", FACEIT_API_KEY="y", DB_PATH="/tmp/t_restart.db")
if os.path.exists("/tmp/t_restart.db"): os.remove("/tmp/t_restart.db")
import bot
t = time.time() - 60
bot.pending.setdefault((1, "m1"), t)
bot.pending.setdefault((1, "m1"), time.time())          # seen again: keeps the first time
bot.pending[(1, "m2")] = t
bot.pending.pop((1, "m2"), None)
# "restart": a fresh dict loaded from the database
again = bot.PendingReports(bot.db.pending_all())
assert again == {(1, "m1"): t}, again
again.pop((1, "m1"), None)
assert bot.db.pending_all() == {}
print("pending survives restart")
