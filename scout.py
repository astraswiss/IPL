"""/scout: analyse the opponents of a FACEIT match room before the veto."""
import asyncio
import re

import smurf

MATCH_ID_RE = re.compile(r"(1-[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")
MIN_MAP_MATCHES = 5  # ignore maps a player has barely played


def match_id_from(text: str) -> str | None:
    m = MATCH_ID_RE.search(text or "")
    return m.group(1) if m else None


def _f(v, default=0.0):
    try:
        return float(str(v).replace("%", ""))
    except (TypeError, ValueError):
        return default


def _map_name(label: str) -> str:
    return (label or "?").replace("de_", "").capitalize()


RECENT = 20  # matches used for the "current form" columns
PARTY_MIN_SHARED = 3  # recent matches together to call two players a party


def _pick(d: dict, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, "", "-"):
            return v
    return None


def recent_summary(items: list[dict]) -> dict | None:
    """Aggregate the per-match stats of the last matches (newest first)."""
    rows = []
    for s in items:
        res = _pick(s, "Result")
        kills, deaths = _f(_pick(s, "Kills"), None), _f(_pick(s, "Deaths"), None)
        if res is None or kills is None:
            continue
        rows.append({
            "won": str(res).strip() == "1",
            "kills": kills, "deaths": deaths or 0,
            "kd": _f(_pick(s, "K/D Ratio", "K/D"), None),
            "adr": _f(_pick(s, "ADR", "Average Damage per Round"), None),
            "hs": _f(_pick(s, "Headshots %", "Headshots%"), None),
            "map": _map_name(_pick(s, "Map") or ""),
            "match_id": _pick(s, "Match Id", "match_id"),
        })
    if not rows:
        return None
    def avg(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return sum(vals) / len(vals) if vals else None
    deaths = sum(r["deaths"] for r in rows)
    maps = {}
    for r in rows:
        m = maps.setdefault(r["map"], [0, 0])
        m[0] += 1
        m[1] += int(r["won"])
    return {
        "n": len(rows),
        "winrate": 100 * sum(r["won"] for r in rows) / len(rows),
        "kd": sum(r["kills"] for r in rows) / deaths if deaths else avg("kd"),
        "adr": avg("adr"),
        "hs": avg("hs"),
        "kills": avg("kills"),
        "form": [r["won"] for r in rows[:5]],      # newest first
        "maps": {k: {"matches": n, "wins": w} for k, (n, w) in maps.items()},
        "match_ids": {r["match_id"] for r in rows if r["match_id"]},
    }


async def scout_player(faceit, pid: str, nickname: str) -> dict:
    async def safe(coro, default):
        try:
            return await coro
        except Exception:
            return default
    player, stats, items = await asyncio.gather(
        safe(faceit.player_by_id(pid), {}), safe(faceit.player_stats(pid), {}),
        safe(faceit.recent_match_stats(pid, RECENT), []))
    player, stats = player or {}, stats or {}
    cs2 = (player.get("games") or {}).get("cs2") or {}
    life = stats.get("lifetime") or {}
    maps = {}
    for seg in stats.get("segments") or []:
        if seg.get("type") != "Map" or seg.get("mode", "5v5") != "5v5":
            continue
        s = seg.get("stats") or {}
        n = int(_f(s.get("Matches")))
        if n:
            maps[_map_name(seg.get("label"))] = {"matches": n, "winrate": _f(s.get("Win Rate %")),
                                                 "kd": _f(s.get("Average K/D Ratio"))}
    recent = recent_summary(items or [])
    life_form = [str(r) == "1" for r in (life.get("Recent Results") or [])[-5:]][::-1]
    evidence = await smurf.check(faceit, pid, 99.0)  # strict career-based check
    return {
        "player_id": pid,
        "nickname": nickname,
        "level": cs2.get("skill_level"),
        "elo": cs2.get("faceit_elo"),
        "matches": int(_f(life.get("Matches"))),
        "winrate": _f(life.get("Win Rate %")),
        "kd": _f(life.get("Average K/D Ratio")),
        "hs": _f(life.get("Average Headshots %"), None),
        "recent": recent,
        "form": recent["form"] if recent else life_form,
        "maps": maps,
        "smurf": evidence,
    }


def best_worst(p: dict):
    good = [(n, m) for n, m in p["maps"].items() if m["matches"] >= MIN_MAP_MATCHES]
    best = max(good, key=lambda x: x[1]["winrate"], default=None)
    worst = min(good, key=lambda x: x[1]["winrate"], default=None)
    if best and worst and best[0] == worst[0]:
        worst = None
    return best, worst


def team_maps(players: list[dict]) -> list[tuple[str, int, float, int]]:
    """(map, career matches, weighted win rate, matches in the last 20) for the team.
    Maps nobody played recently are left out when we have recent data (old map pool)."""
    agg = {}
    for p in players:
        for name, m in p["maps"].items():
            a = agg.setdefault(name, [0, 0.0, 0])
            a[0] += m["matches"]
            a[1] += m["matches"] * m["winrate"]
    have_recent = any(p.get("recent") for p in players)
    for p in players:
        for name, m in ((p.get("recent") or {}).get("maps") or {}).items():
            if name in agg:
                agg[name][2] += m["matches"]
    out = [(name, n, w / n, r) for name, (n, w, r) in agg.items()
           if n >= MIN_MAP_MATCHES * 2 and (r > 0 or not have_recent)]
    return sorted(out, key=lambda x: (x[3], x[1]), reverse=True)


def ban_pick(tm: list[tuple]) -> tuple[list[str], list[str]]:
    by_wr = sorted(tm, key=lambda x: x[2], reverse=True)
    k = min(2, len(by_wr) // 2)
    return [x[0] for x in by_wr[:k]], [x[0] for x in by_wr[-k:][::-1]] if k else []


def parties(players: list[dict]) -> list[tuple[list[str], int]]:
    """Groups of players who often play together lately: ([nicknames], shared matches)."""
    ids = [(p["nickname"], (p.get("recent") or {}).get("match_ids") or set()) for p in players]
    parent = {n: n for n, _ in ids}
    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x
    shared = {}
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            c = len(ids[i][1] & ids[j][1])
            if c >= PARTY_MIN_SHARED:
                a, b = find(ids[i][0]), find(ids[j][0])
                parent[a] = b
                shared[(ids[i][0], ids[j][0])] = c
    groups = {}
    for n, _ in ids:
        groups.setdefault(find(n), []).append(n)
    out = []
    for members in groups.values():
        if len(members) >= 2:
            c = max((v for (a, b), v in shared.items() if a in members and b in members), default=0)
            out.append((members, c))
    return sorted(out, key=lambda g: len(g[0]), reverse=True)


def threat(p: dict) -> float:
    r = p.get("recent") or {}
    kd = r.get("kd") or p["kd"] or 0
    adr = r.get("adr") or 75
    return kd * adr


def notes(players: list[dict], groups) -> list[str]:
    """Short Albanian tips shown under the scout image."""
    out = []
    top = max(players, key=threat, default=None)
    if top and (top.get("recent") or {}).get("kd"):
        r = top["recent"]
        adr = f", ADR {r['adr']:.0f}" if r.get("adr") else ""
        out.append(f"Më i rrezikshmi është {top['nickname']}: K/D {r['kd']:.2f}{adr} në {r['n']} ndeshjet e fundit.")
    for letter, (members, c) in zip("ABC", groups):
        out.append(f"Party {letter}: {', '.join(members)} ({c} ndeshje bashkë).")
    for p in players:
        if p["smurf"]:
            out.append(f"Smurf i mundshëm: {p['nickname']} ({p['matches']} ndeshje, niveli {p['level']}).")
    hot = [p["nickname"] for p in players if len(p["form"]) >= 5 and sum(p["form"]) >= 4]
    cold = [p["nickname"] for p in players if len(p["form"]) >= 5 and sum(p["form"]) <= 1]
    if hot:
        out.append(f"Në formë (4+ fitore në 5 të fundit): {', '.join(hot)}.")
    if cold:
        out.append(f"Në krizë (4+ humbje në 5 të fundit): {', '.join(cold)}.")
    return out[:5]


def player_line(p: dict) -> str:
    best, worst = best_worst(p)
    parts = [f"Niveli {p['level'] or '?'} · {p['elo'] or '?'} elo",
             f"{p['matches']} ndeshje · {p['winrate']:.0f}% fitore · K/D {p['kd']:.2f}"]
    if p["form"]:
        parts.append("forma `" + "".join("F" if w else "H" for w in p["form"]) + "`")
    line = f"**{p['nickname']}**" + (" 🕵️ **SMURF?**" if p["smurf"] else "") + "\n" + " · ".join(parts)
    if best and worst:
        line += (f"\n↑ {best[0]} {best[1]['winrate']:.0f}% ({best[1]['matches']})"
                 f"  ↓ {worst[0]} {worst[1]['winrate']:.0f}% ({worst[1]['matches']})")
    return line
