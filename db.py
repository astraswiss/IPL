"""SQLite storage: linked players, report channels, processed matches."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    guild_id INTEGER, user_id INTEGER, player_id TEXT, nickname TEXT,
    PRIMARY KEY (guild_id, user_id)
);
CREATE TABLE IF NOT EXISTS channels (guild_id INTEGER PRIMARY KEY, channel_id INTEGER);
CREATE TABLE IF NOT EXISTS last_seen (player_id TEXT PRIMARY KEY, match_id TEXT);
CREATE TABLE IF NOT EXISTS posted (guild_id INTEGER, match_id TEXT, PRIMARY KEY (guild_id, match_id));
"""


class DB:
    def __init__(self, path: str = "bot.db"):
        self.c = sqlite3.connect(path)
        self.c.executescript(SCHEMA)
        # League points never go below 0 (rule from 2 Dec 2026); fix rows saved before it.
        self._ensure_league()
        self.c.execute("UPDATE league SET points=0 WHERE points<0")
        self.c.commit()

    def link(self, guild_id, user_id, player_id, nickname):
        self.c.execute(
            "INSERT OR REPLACE INTO links VALUES (?,?,?,?)", (guild_id, user_id, player_id, nickname)
        )
        self.c.commit()

    def unlink(self, guild_id, user_id) -> bool:
        cur = self.c.execute("DELETE FROM links WHERE guild_id=? AND user_id=?", (guild_id, user_id))
        self.c.commit()
        return cur.rowcount > 0

    def guild_links(self, guild_id) -> list[tuple]:
        return self.c.execute(
            "SELECT user_id, player_id, nickname FROM links WHERE guild_id=?", (guild_id,)
        ).fetchall()

    def all_player_ids(self) -> list[str]:
        return [r[0] for r in self.c.execute("SELECT DISTINCT player_id FROM links")]

    def guilds_for_player(self, player_id) -> list[int]:
        return [r[0] for r in self.c.execute(
            "SELECT DISTINCT guild_id FROM links WHERE player_id=?", (player_id,)
        )]

    def set_channel(self, guild_id, channel_id):
        self.c.execute("INSERT OR REPLACE INTO channels VALUES (?,?)", (guild_id, channel_id))
        self.c.commit()

    def channel(self, guild_id) -> int | None:
        r = self.c.execute("SELECT channel_id FROM channels WHERE guild_id=?", (guild_id,)).fetchone()
        return r[0] if r else None

    def last_seen(self, player_id) -> str | None:
        r = self.c.execute("SELECT match_id FROM last_seen WHERE player_id=?", (player_id,)).fetchone()
        return r[0] if r else None

    def set_last_seen(self, player_id, match_id):
        self.c.execute("INSERT OR REPLACE INTO last_seen VALUES (?,?)", (player_id, match_id))
        self.c.commit()

    def mark_posted(self, guild_id, match_id) -> bool:
        """Returns True if this is the first time (should post)."""
        cur = self.c.execute("INSERT OR IGNORE INTO posted VALUES (?,?)", (guild_id, match_id))
        self.c.commit()
        return cur.rowcount > 0

    def owner_of(self, guild_id, player_id) -> int | None:
        r = self.c.execute(
            "SELECT user_id FROM links WHERE guild_id=? AND player_id=?", (guild_id, player_id)
        ).fetchone()
        return r[0] if r else None

    def is_posted(self, guild_id, match_id) -> bool:
        return self.c.execute(
            "SELECT 1 FROM posted WHERE guild_id=? AND match_id=?", (guild_id, match_id)
        ).fetchone() is not None

    # --- level roles ---
    def _ensure_settings(self):
        self.c.execute(
            "CREATE TABLE IF NOT EXISTS settings (guild_id INTEGER PRIMARY KEY, level_roles INTEGER DEFAULT 0)"
        )

    def set_level_roles(self, guild_id, enabled: bool):
        self._ensure_settings()
        self.c.execute(
            "INSERT INTO settings (guild_id, level_roles) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET level_roles=excluded.level_roles",
            (guild_id, int(enabled)),
        )
        self.c.commit()

    def level_roles_guilds(self) -> list[int]:
        self._ensure_settings()
        return [r[0] for r in self.c.execute("SELECT guild_id FROM settings WHERE level_roles=1")]

    def level_roles_enabled(self, guild_id) -> bool:
        return guild_id in self.level_roles_guilds()

    # --- ban watch: opponents to re-check for later bans ---
    def _ensure_watch(self):
        self.c.execute(
            "CREATE TABLE IF NOT EXISTS ban_watch ("
            "guild_id INTEGER, match_id TEXT, player_id TEXT, nickname TEXT, map TEXT, "
            "played_at REAL, bans_at_match INTEGER, announced INTEGER DEFAULT 0, "
            "PRIMARY KEY (guild_id, match_id, player_id))"
        )

    def watch_opponent(self, guild_id, match_id, player_id, nickname, map_name, played_at, bans_now):
        self._ensure_watch()
        self.c.execute(
            "INSERT OR IGNORE INTO ban_watch VALUES (?,?,?,?,?,?,?,0)",
            (guild_id, match_id, player_id, nickname, map_name, played_at, bans_now),
        )
        self.c.commit()

    def watched(self, since: float) -> list[tuple]:
        self._ensure_watch()
        return self.c.execute(
            "SELECT guild_id, match_id, player_id, nickname, map, played_at, bans_at_match "
            "FROM ban_watch WHERE announced=0 AND played_at>=?", (since,)
        ).fetchall()

    def mark_announced(self, guild_id, match_id, player_id):
        self._ensure_watch()
        self.c.execute(
            "UPDATE ban_watch SET announced=1 WHERE guild_id=? AND match_id=? AND player_id=?",
            (guild_id, match_id, player_id),
        )
        self.c.commit()

    # --- live leaderboard messages ---
    def _ensure_lb(self):
        self.c.execute(
            "CREATE TABLE IF NOT EXISTS leaderboards (guild_id INTEGER PRIMARY KEY, channel_id INTEGER, message_id INTEGER)"
        )

    def set_leaderboard(self, guild_id, channel_id, message_id):
        self._ensure_lb()
        self.c.execute("INSERT OR REPLACE INTO leaderboards VALUES (?,?,?)", (guild_id, channel_id, message_id))
        self.c.commit()

    def leaderboards(self) -> list[tuple]:
        self._ensure_lb()
        return self.c.execute("SELECT guild_id, channel_id, message_id FROM leaderboards").fetchall()

    def leaderboard(self, guild_id) -> tuple | None:
        self._ensure_lb()
        return self.c.execute(
            "SELECT channel_id, message_id FROM leaderboards WHERE guild_id=?", (guild_id,)
        ).fetchone()

    # --- monthly full-stack league ---
    def _ensure_league(self):
        self.c.executescript(
            "CREATE TABLE IF NOT EXISTS league (guild_id INTEGER, month TEXT, user_id INTEGER, "
            "points INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, "
            "PRIMARY KEY (guild_id, month, user_id));"
            "CREATE TABLE IF NOT EXISTS league_matches (guild_id INTEGER, match_id TEXT, "
            "PRIMARY KEY (guild_id, match_id));"
            "CREATE TABLE IF NOT EXISTS league_announced (guild_id INTEGER, month TEXT, "
            "PRIMARY KEY (guild_id, month));"
        )

    def league_award(self, guild_id, match_id, month, user_ids, won: bool, points: int) -> bool:
        """Give points to a full stack once per match. Returns False if already counted."""
        self._ensure_league()
        cur = self.c.execute("INSERT OR IGNORE INTO league_matches VALUES (?,?)", (guild_id, match_id))
        if cur.rowcount == 0:
            return False
        for uid in user_ids:
            self.c.execute("INSERT OR IGNORE INTO league (guild_id, month, user_id) VALUES (?,?,?)",
                           (guild_id, month, uid))
            self.c.execute(
                "UPDATE league SET points=MAX(0, points+?), wins=wins+?, losses=losses+? "
                "WHERE guild_id=? AND month=? AND user_id=?",
                (points, int(won), int(not won), guild_id, month, uid),
            )
        self.c.commit()
        return True

    def league_table(self, guild_id, month) -> list[tuple]:
        self._ensure_league()
        return self.c.execute(
            "SELECT user_id, points, wins, losses FROM league WHERE guild_id=? AND month=? "
            "ORDER BY points DESC, wins DESC", (guild_id, month)
        ).fetchall()

    def league_guilds(self, month) -> list[int]:
        self._ensure_league()
        return [r[0] for r in self.c.execute("SELECT DISTINCT guild_id FROM league WHERE month=?", (month,))]

    def league_mark_announced(self, guild_id, month) -> bool:
        self._ensure_league()
        cur = self.c.execute("INSERT OR IGNORE INTO league_announced VALUES (?,?)", (guild_id, month))
        self.c.commit()
        return cur.rowcount > 0

    def _ensure_league_cfg(self):
        self.c.execute("CREATE TABLE IF NOT EXISTS league_cfg (guild_id INTEGER PRIMARY KEY, min_stack INTEGER)")

    def set_min_stack(self, guild_id, n: int):
        self._ensure_league_cfg()
        self.c.execute("INSERT OR REPLACE INTO league_cfg VALUES (?,?)", (guild_id, n))
        self.c.commit()

    def min_stack(self, guild_id, default: int = 1) -> int:
        self._ensure_league_cfg()
        r = self.c.execute("SELECT min_stack FROM league_cfg WHERE guild_id=?", (guild_id,)).fetchone()
        return r[0] if r else default

    # --- self-updating league board messages ---
    def _ensure_lboard(self):
        self.c.execute(
            "CREATE TABLE IF NOT EXISTS league_boards (guild_id INTEGER PRIMARY KEY, channel_id INTEGER, message_id INTEGER)"
        )

    def set_league_board(self, guild_id, channel_id, message_id):
        self._ensure_lboard()
        self.c.execute("INSERT OR REPLACE INTO league_boards VALUES (?,?,?)", (guild_id, channel_id, message_id))
        self.c.commit()

    def league_boards(self) -> list[tuple]:
        self._ensure_lboard()
        return self.c.execute("SELECT guild_id, channel_id, message_id FROM league_boards").fetchall()

    def league_board(self, guild_id) -> tuple | None:
        self._ensure_lboard()
        return self.c.execute(
            "SELECT channel_id, message_id FROM league_boards WHERE guild_id=?", (guild_id,)
        ).fetchone()

    def drop_league_board(self, guild_id):
        self._ensure_lboard()
        self.c.execute("DELETE FROM league_boards WHERE guild_id=?", (guild_id,))
        self.c.commit()

    def player_of(self, guild_id, user_id) -> str | None:
        r = self.c.execute("SELECT player_id FROM links WHERE guild_id=? AND user_id=?", (guild_id, user_id)).fetchone()
        return r[0] if r else None

    def league_bonus(self, guild_id, month, user_id, points):
        """Staff correction: add (or remove, if negative) points without touching wins/losses. Never below 0."""
        self._ensure_league()
        self.c.execute("INSERT OR IGNORE INTO league (guild_id, month, user_id) VALUES (?,?,?)", (guild_id, month, user_id))
        self.c.execute("UPDATE league SET points=MAX(0, points+?) WHERE guild_id=? AND month=? AND user_id=?",
                       (points, guild_id, month, user_id))
        self.c.commit()

    # --- reports waiting for FACEIT stats (kept across restarts) ---
    def _ensure_pending(self):
        self.c.execute("CREATE TABLE IF NOT EXISTS pending_reports (guild_id INTEGER, match_id TEXT, "
                       "first_seen REAL, PRIMARY KEY (guild_id, match_id))")

    def pending_add(self, guild_id, match_id, first_seen):
        self._ensure_pending()
        self.c.execute("INSERT OR IGNORE INTO pending_reports VALUES (?,?,?)", (guild_id, match_id, first_seen))
        self.c.commit()

    def pending_drop(self, guild_id, match_id):
        self._ensure_pending()
        self.c.execute("DELETE FROM pending_reports WHERE guild_id=? AND match_id=?", (guild_id, match_id))
        self.c.commit()

    def pending_all(self) -> dict:
        self._ensure_pending()
        return {(g, m): t for g, m, t in self.c.execute("SELECT guild_id, match_id, first_seen FROM pending_reports")}

    def backup(self, path: str):
        import sqlite3
        dest = sqlite3.connect(path)
        with dest:
            self.c.backup(dest)
        dest.close()

    # --- servers managed by the layout sync ---
    def _ensure_managed(self):
        self.c.execute("CREATE TABLE IF NOT EXISTS managed (guild_id INTEGER PRIMARY KEY, name TEXT)")

    def set_managed(self, guild_id, name):
        self._ensure_managed()
        self.c.execute("INSERT OR REPLACE INTO managed VALUES (?,?)", (guild_id, name))
        self.c.commit()

    def managed(self) -> list[tuple]:
        self._ensure_managed()
        return self.c.execute("SELECT guild_id, name FROM managed").fetchall()

    def managed_name(self, guild_id) -> str | None:
        self._ensure_managed()
        r = self.c.execute("SELECT name FROM managed WHERE guild_id=?", (guild_id,)).fetchone()
        return r[0] if r else None

    def drop_leaderboard(self, guild_id):
        self._ensure_lb()
        self.c.execute("DELETE FROM leaderboards WHERE guild_id=?", (guild_id,))
        self.c.commit()

    # --- bot-owned content messages (welcome, rules, ...) kept in sync with the layout ---
    def _ensure_content(self):
        self.c.execute("CREATE TABLE IF NOT EXISTS content_msgs (guild_id INTEGER, channel_id INTEGER, "
                       "message_id INTEGER, hash TEXT, PRIMARY KEY (guild_id, channel_id))")

    def content_msg(self, guild_id, channel_id) -> tuple | None:
        self._ensure_content()
        return self.c.execute("SELECT message_id, hash FROM content_msgs WHERE guild_id=? AND channel_id=?",
                              (guild_id, channel_id)).fetchone()

    def set_content_msg(self, guild_id, channel_id, message_id, h):
        self._ensure_content()
        self.c.execute("INSERT OR REPLACE INTO content_msgs VALUES (?,?,?,?)", (guild_id, channel_id, message_id, h))
        self.c.commit()

    # --- channel banners ---
    def _ensure_banner(self):
        self.c.execute("CREATE TABLE IF NOT EXISTS banner_msgs (guild_id INTEGER, channel_id INTEGER, "
                       "message_id INTEGER, hash TEXT, PRIMARY KEY (guild_id, channel_id))")

    def banner_msg(self, guild_id, channel_id) -> tuple | None:
        self._ensure_banner()
        return self.c.execute("SELECT message_id, hash FROM banner_msgs WHERE guild_id=? AND channel_id=?",
                              (guild_id, channel_id)).fetchone()

    def set_banner_msg(self, guild_id, channel_id, message_id, h):
        self._ensure_banner()
        self.c.execute("INSERT OR REPLACE INTO banner_msgs VALUES (?,?,?,?)", (guild_id, channel_id, message_id, h))
        self.c.commit()

    def drop_content_msg(self, guild_id, channel_id):
        self._ensure_content()
        self.c.execute("DELETE FROM content_msgs WHERE guild_id=? AND channel_id=?", (guild_id, channel_id))
        self.c.commit()

    def drop_banner_msg(self, guild_id, channel_id):
        self._ensure_banner()
        self.c.execute("DELETE FROM banner_msgs WHERE guild_id=? AND channel_id=?", (guild_id, channel_id))
        self.c.commit()
