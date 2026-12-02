"""Minimal async client for the FACEIT Data API v4."""
import logging

import aiohttp

log = logging.getLogger("faceit")
_logged_keys = False
RATING_KEYS = ("FACEIT Rating", "Faceit Rating", "Rating")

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

    async def recent_matches(self, player_id: str, limit: int = 5) -> list[dict]:
        data = await self._get(
            f"/players/{player_id}/history", {"game": "cs2", "offset": 0, "limit": limit}
        )
        return (data or {}).get("items", [])

    async def match_stats(self, match_id: str) -> dict | None:
        return await self._get(f"/matches/{match_id}/stats")

    async def player(self, player_id: str) -> dict | None:
        return await self._get(f"/players/{player_id}")

    async def download(self, url: str) -> bytes | None:
        """Fetch an image (e.g. avatar) from FACEIT's CDN, without the API auth header."""
        headers = {"User-Agent": "Mozilla/5.0 (X11; Linux aarch64) FaceitDiscordBot/1.0"}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10), headers=headers) as s:
                async with s.get(url) as r:
                    if r.status != 200:
                        log.warning("avatar download %s -> HTTP %s", url, r.status)
                        return None
                    return await r.read()
        except Exception as ex:
            log.warning("avatar download %s failed: %r", url, ex)
            return None

    async def avatar(self, player_id: str) -> bytes | None:
        try:
            p = await self.player(player_id)
        except FaceitError as ex:
            log.warning("player %s lookup failed: %s", player_id, ex)
            return None
        url = (p or {}).get("avatar")
        if not url:
            log.info("player %s has no avatar", player_id)
            return None
        return await self.download(url)

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()


def hltv1_rating(kills: int, deaths: int, rounds: int, k2: int, k3: int, k4: int, k5: int) -> float | None:
    """Classic HLTV 1.0 rating (1.00 = average), from the stats the FACEIT API provides."""
    if rounds <= 0:
        return None
    k1 = max(kills - 2 * k2 - 3 * k3 - 4 * k4 - 5 * k5, 0)  # rounds with exactly one kill
    kill_rating = kills / rounds / 0.679
    survival_rating = (rounds - deaths) / rounds / 0.317
    multi_rating = (k1 + 4 * k2 + 9 * k3 + 16 * k4 + 25 * k5) / rounds / 1.277
    return (kill_rating + 0.7 * survival_rating + multi_rating) / 2.7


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
    global _logged_keys
    players = {}
    for team in rnd.get("teams", []):
        team_id = team.get("team_id")
        for p in team.get("players", []):
            s = p.get("player_stats", {})
            if not _logged_keys:
                log.info("FACEIT player_stats keys: %s", sorted(s.keys()))
                _logged_keys = True
            rating = None
            for key in RATING_KEYS:
                if s.get(key) not in (None, "", "-"):
                    try:
                        rating = float(s[key])
                        break
                    except (TypeError, ValueError):
                        pass

            def num(key, default=0.0):
                try:
                    return float(s.get(key, default))
                except (TypeError, ValueError):
                    return default

            if rating is None:
                rating = hltv1_rating(
                    int(num("Kills")), int(num("Deaths")), n_rounds,
                    int(num("Double Kills")), int(num("Triple Kills")),
                    int(num("Quadro Kills")), int(num("Penta Kills")),
                )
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
                "rating": rating,
            }
    return {
        "map": rs.get("Map", "?").replace("de_", "").capitalize(),
        "score": rs.get("Score", "?"),
        "rounds": n_rounds,
        "players": players,
    }
