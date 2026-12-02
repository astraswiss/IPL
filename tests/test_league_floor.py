"""League points never go below 0: losses, /punti corrections and old negative rows."""
import os, sqlite3, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from db import DB
P = "/tmp/t_floor.db"
if os.path.exists(P): os.remove(P)
d = DB(P); G, M = 1, "2026-12"
def pts(uid): return {u: p for u, p, _, _ in d.league_table(G, M)}.get(uid)
d.league_award(G, "m1", M, [1], False, -9)
assert pts(1) == 0, pts(1)                       # first match lost: stays at 0
d.league_award(G, "m2", M, [1], True, 15)
d.league_award(G, "m3", M, [1], False, -9)
assert pts(1) == 6
d.league_award(G, "m4", M, [1], False, -9)
assert pts(1) == 0                               # 6 - 9 -> 0, not -3
assert [r[2:] for r in d.league_table(G, M)] == [(1, 3)]  # wins/losses still counted
d.league_bonus(G, M, 1, -50); assert pts(1) == 0
d.league_bonus(G, M, 1, 20); assert pts(1) == 20
# rows saved before the rule are fixed on startup
c = sqlite3.connect(P); c.execute("INSERT INTO league VALUES (1, '2026-12', 2, -27, 0, 3)"); c.commit(); c.close()
d = DB(P); assert pts(2) == 0 and pts(1) == 20
print("floor ok")
