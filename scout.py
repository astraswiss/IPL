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


async def scout_player(faceit, pid: str, nickname: str) -> dict:
    player, stats = await asyncio.gather(faceit.player_by_id(pid), faceit.player_stats(pid))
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
    recent = life.get("Recent Results") or []
    evidence = await smurf.check(faceit, pid, 99.0)  # strict career-based check
    return {
        "nickname": nickname,
        "level": cs2.get("skill_level"),
        "elo": cs2.get("faceit_elo"),
        "matches": int(_f(life.get("Matches"))),
        "winrate": _f(life.get("Win Rate %")),
        "kd": _f(life.get("Average K/D Ratio")),
        "form": "".join("V" if str(r) == "1" else "S" for r in recent[-5:]),
        "maps": maps,
        "smurf": evidence,
    }


def team_maps(players: list[dict]) -> list[tuple[str, int, float]]:
    """(map, total matches, weighted win rate) for the whole team, most played first."""
    agg = {}
    for p in players:
        for name, m in p["maps"].items():
            a = agg.setdefault(name, [0, 0.0])
            a[0] += m["matches"]
            a[1] += m["matches"] * m["winrate"]
    out = [(name, n, w / n) for name, (n, w) in agg.items() if n >= MIN_MAP_MATCHES * 2]
    return sorted(out, key=lambda x: x[1], reverse=True)


def player_line(p: dict) -> str:
    good = [(n, m) for n, m in p["maps"].items() if m["matches"] >= MIN_MAP_MATCHES]
    best = max(good, key=lambda x: x[1]["winrate"], default=None)
    worst = min(good, key=lambda x: x[1]["winrate"], default=None)
    parts = [f"Livello {p['level'] or '?'} · {p['elo'] or '?'} elo",
             f"{p['matches']} partite · {p['winrate']:.0f}% vittorie · K/D {p['kd']:.2f}"]
    if p["form"]:
        parts.append(f"forma `{p['form']}`")
    line = f"**{p['nickname']}**" + (" 🕵️ **SMURF?**" if p["smurf"] else "") + "\n" + " · ".join(parts)
    if best and worst and best[0] != worst[0]:
        line += (f"\n↑ {best[0]} {best[1]['winrate']:.0f}% ({best[1]['matches']})"
                 f"  ↓ {worst[0]} {worst[1]['winrate']:.0f}% ({worst[1]['matches']})")
    return line
