"""Strict smurf detection: flag only when every signal points the same way."""
import logging

log = logging.getLogger("smurf")
_logged = False

# All must hold for a SMURF? badge.
MAX_MATCHES = 100        # few FACEIT matches in total...
MIN_LEVEL = 8            # ...but already level 8+
MIN_WINRATE = 60.0       # wins most of the time
MIN_AVG_KD = 1.30        # dominates on average
MIN_MATCH_KD = 1.40      # and dominated this match too


def _num(d: dict, *keys, default=None):
    for k in keys:
        v = d.get(k)
        if v not in (None, "", "-"):
            try:
                return float(str(v).replace("%", ""))
            except ValueError:
                pass
    return default


async def check(faceit, player_id: str, match_kd: float) -> dict | None:
    """Returns the evidence dict if the player looks like a smurf, else None."""
    global _logged
    if match_kd < MIN_MATCH_KD:
        return None  # cheap exit: no extra API calls for normal performances
    try:
        player = await faceit.player_by_id(player_id) or {}
        life = await faceit.lifetime_stats(player_id)
    except Exception as ex:
        log.warning("smurf check failed for %s: %s", player_id, ex)
        return None
    if not _logged:
        log.info("SMURF-CHECK lifetime keys: %s", sorted(life.keys()))
        _logged = True
    cs2 = (player.get("games") or {}).get("cs2") or {}
    level = cs2.get("skill_level") or 0
    matches = _num(life, "Matches", "Total Matches")
    winrate = _num(life, "Win Rate %", "Win Rate")
    avg_kd = _num(life, "Average K/D Ratio", "K/D Ratio")
    if None in (matches, winrate, avg_kd):
        return None
    if (matches <= MAX_MATCHES and level >= MIN_LEVEL
            and winrate >= MIN_WINRATE and avg_kd >= MIN_AVG_KD):
        return {"matches": int(matches), "level": level, "winrate": winrate,
                "avg_kd": avg_kd, "match_kd": match_kd}
    return None
