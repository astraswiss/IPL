"""Minimal async client for the FACEIT Data API v4."""
import logging

import aiohttp

log = logging.getLogger("faceit")

BASE = "https://open.faceit.com/data/v4"


class FaceitError(Exception):
    pass


class Faceit:
    def __init__(self, api_key: str):
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._session: aiohttp.ClientSession | None = None

    async def _get(self, path: str, params: dict | None = None) -> dict | None:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers=self._headers, timeout=aiohttp.ClientTimeout(total=15)
            )
        async with self._session.get(BASE + path, params=params) as r:
            if r.status == 404:
                return None
            if r.status != 200:
                raise FaceitError(f"{r.status} on {path}: {await r.text()}")
            return await r.json()

    async def player_by_nickname(self, nickname: str) -> dict | None:
        return await self._get("/players", {"nickname": nickname, "game": "cs2"})

    async def player_by_id(self, player_id: str) -> dict | None:
        return await self._get(f"/players/{player_id}")

    async def player_stats(self, player_id: str) -> dict:
        """Full CS2 stats: {'lifetime': {...}, 'segments': [{type, label, stats}, ...]}."""
        return await self._get(f"/players/{player_id}/stats/cs2") or {}

    async def lifetime_stats(self, player_id: str) -> dict:
        return (await self.player_stats(player_id)).get("lifetime", {}) or {}

    async def match_details(self, match_id: str) -> dict | None:
        return await self._get(f"/matches/{match_id}")

    async def bans(self, player_id: str) -> list[dict]:
        data = await self._get(f"/players/{player_id}/bans")
        return (data or {}).get("items", []) or []

    async def recent_matches(self, player_id: str, limit: int = 5) -> list[dict]:
        data = await self._get(
            f"/players/{player_id}/history", {"game": "cs2", "offset": 0, "limit": limit}
        )
        return (data or {}).get("items", [])

    async def match_stats(self, match_id: str) -> dict | None:
        return await self._get(f"/matches/{match_id}/stats")

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()


def parse_stats(stats: dict) -> dict | None:
    """Flatten /matches/{id}/stats into something easy to render."""
    rounds = (stats or {}).get("rounds") or []
    if not rounds:
        return None
    rnd = rounds[0]
    rs = rnd.get("round_stats", {})
    try:
        n_rounds = int(rs.get("Rounds", 0) or 0)
    except (TypeError, ValueError):
        n_rounds = 0

    players = {}
    teams = {}
    for team in rnd.get("teams", []):
        team_id = team.get("team_id")
        ts = team.get("team_stats", {})
        try:
            final = int(ts.get("Final Score", 0) or 0)
        except (TypeError, ValueError):
            final = 0
        teams[team_id] = {"name": ts.get("Team", "?"), "score": final}
        for p in team.get("players", []):
            s = p.get("player_stats", {})
            def num(key, default=0.0):
                try:
                    return float(s.get(key, default))
                except (TypeError, ValueError):
                    return default

            players[p["player_id"]] = {
                "nickname": p.get("nickname", "?"),
                "team_id": team_id,
                "won": s.get("Result") == "1",
                "kills": int(num("Kills")),
                "deaths": int(num("Deaths")),
                "assists": int(num("Assists")),
                "kd": num("K/D Ratio"),
                "adr": num("ADR"),
                "hs": int(num("Headshots %")),
                "mvps": int(num("MVPs")),
                "k4": int(num("Quadro Kills")),
                "k5": int(num("Penta Kills")),
                "clutch_1v2": int(num("1v2Wins")),
                "first_kills": int(num("First Kills")),
                "flashed": int(num("Enemies Flashed")),
                "knife": int(num("Knife Kills")),
                "zeus": int(num("Zeus Kills")),
            }
    return {
        "map": rs.get("Map", "?").replace("de_", "").capitalize(),
        "score": rs.get("Score", "?"),
        "rounds": n_rounds,
        "players": players,
        "teams": teams,
    }
