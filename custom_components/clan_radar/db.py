"""Point storage for Clan Radar.

Every location is stored by the time the phone recorded it (OwnTracks `tst`),
not by when it arrived, so a phone that was out of signal and uploads its
backlog later fills its trail in the right place.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import Any

FIELDS = (
    "tst", "lat", "lon", "acc", "vel", "alt", "cog", "batt", "bs",
    "conn", "trig", "received", "backfilled",
)
DRIVING_FIELDS = ("tst", "lat", "lon", "acc", "vel")


class PointDB:
    """Small SQLite store, used only from executor threads."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None

    def _db(self) -> sqlite3.Connection:
        if self._conn is None:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            conn = sqlite3.connect(self._path, check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS points (
                    member TEXT NOT NULL,
                    tst INTEGER NOT NULL,
                    lat REAL NOT NULL, lon REAL NOT NULL,
                    acc REAL, vel REAL, alt REAL, cog REAL,
                    batt INTEGER, bs INTEGER, conn TEXT, trig TEXT,
                    received INTEGER NOT NULL,
                    backfilled INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (member, tst)
                )"""
            )
            # Check-ins: someone telling the family where they are. No coordinates: when it was made, the place they
            # named, how old their location was (pos_tst, stale) and which login sent it (by_user) are all that's kept.
            conn.execute(
                """CREATE TABLE IF NOT EXISTS checkins (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    member TEXT NOT NULL,
                    tst INTEGER NOT NULL,
                    pos_tst INTEGER,
                    stale INTEGER NOT NULL DEFAULT 0,
                    place TEXT,
                    by_user TEXT
                )"""
            )
            conn.execute("CREATE INDEX IF NOT EXISTS checkins_member_tst ON checkins(member, tst, id)")
            # Location forwarding (forward.py): which stored points still have to go to which server. Never where they are.
            conn.execute(
                """CREATE TABLE IF NOT EXISTS forward_queue (
                    target TEXT NOT NULL,
                    member TEXT NOT NULL,
                    tst INTEGER NOT NULL,
                    PRIMARY KEY (target, member, tst)
                ) WITHOUT ROWID"""
            )
            # Saved before 0.9.8.14 refused them, an infinite position kept Clan Radar from starting (#190).
            conn.execute("DELETE FROM points WHERE NOT (lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180)")
            conn.commit()
            self._conn = conn
        return self._conn

    def add(self, member: str, p: dict[str, Any], forward_to: tuple[str, ...] = ()) -> bool:
        """Insert a point; returns False if it was a duplicate. Together with it, in one go: that it still has to be
        passed on to these servers (forward.py)."""
        with self._lock:
            cur = self._db().execute(
                "INSERT OR IGNORE INTO points (member,"
                + ",".join(FIELDS)
                + ") VALUES (?" + ",?" * len(FIELDS) + ")",
                (member, *(p.get(f) for f in FIELDS)),
            )
            new = cur.rowcount > 0
            if new and forward_to:
                self._db().executemany(
                    "INSERT OR IGNORE INTO forward_queue (target,member,tst) VALUES (?,?,?)",
                    [(target, member, p["tst"]) for target in forward_to],
                )
            self._db().commit()
            return new

    def add_many(self, member: str, rows: list[dict[str, Any]]) -> int:
        """Insert many points at once; returns how many were new."""
        with self._lock:
            db = self._db()
            before = db.total_changes
            db.executemany(
                "INSERT OR IGNORE INTO points (member," + ",".join(FIELDS) + ") VALUES (?" + ",?" * len(FIELDS) + ")",
                [(member, *(p.get(f) for f in FIELDS)) for p in rows],
            )
            db.commit()
            return db.total_changes - before

    def track(self, member: str, start: int, end: int, limit: int = 20000) -> list[list]:
        with self._lock:
            rows = self._db().execute(
                "SELECT " + ",".join(FIELDS) + " FROM points WHERE member=? AND tst BETWEEN ? AND ?"
                " ORDER BY tst LIMIT ?",
                (member, start, end, limit),
            ).fetchall()
        return [list(r) for r in rows]

    def driving_points(self, member: str, start: int, end: int, limit: int = -1) -> list[dict[str, Any]]:
        """Just what driving.py needs, for the driving report (weeks of points, kept lean). limit: only the oldest so many."""
        with self._lock:
            rows = self._db().execute(
                "SELECT tst,lat,lon,acc,vel FROM points WHERE member=? AND tst BETWEEN ? AND ? ORDER BY tst LIMIT ?",
                (member, start, end, limit),
            ).fetchall()
        return [dict(zip(DRIVING_FIELDS, r)) for r in rows]

    def newest_points(self, member: str, start: int, end: int, limit: int) -> list[dict[str, Any]]:
        """The same, but the newest so many. Oldest first too."""
        with self._lock:
            rows = self._db().execute(
                "SELECT tst,lat,lon,acc,vel FROM points WHERE member=? AND tst BETWEEN ? AND ? ORDER BY tst DESC LIMIT ?",
                (member, start, end, limit),
            ).fetchall()
        return [dict(zip(DRIVING_FIELDS, r)) for r in reversed(rows)]

    def sure_points(self, member: str, start: int, end: int, acc: float, kmh: float, limit: int) -> list[dict[str, Any]]:
        """The newest so many that are this sure and this slow, oldest first."""
        with self._lock:
            rows = self._db().execute(
                "SELECT tst,lat,lon,acc,vel FROM points WHERE member=? AND tst BETWEEN ? AND ?"
                " AND acc<=? AND ifnull(vel,0)<? ORDER BY tst DESC LIMIT ?",
                (member, start, end, acc, kmh, limit),
            ).fetchall()
        return [dict(zip(DRIVING_FIELDS, r)) for r in reversed(rows)]

    def latest(self, member: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db().execute(
                "SELECT " + ",".join(FIELDS) + " FROM points WHERE member=? ORDER BY tst DESC LIMIT 1",
                (member,),
            ).fetchone()
        return dict(zip(FIELDS, row)) if row else None

    def filled_in(self, member: str, before: int) -> bool:
        """Did another tracker fill in for this member's OwnTracks before that moment?"""
        with self._lock:
            row = self._db().execute(
                "SELECT 1 FROM points WHERE member=? AND trig='tracker' AND tst<? LIMIT 1", (member, before)
            ).fetchone()
        return row is not None

    def last_battery(self, member: str, since: int) -> int | None:
        """When a point since then last said how full the battery was."""
        with self._lock:
            row = self._db().execute(
                "SELECT MAX(tst) FROM points WHERE member=? AND tst>=? AND batt IS NOT NULL", (member, since)
            ).fetchone()
        return row[0]

    def recent(self, member: str, seconds: int) -> list[dict[str, Any]]:
        since = int(time.time()) - seconds
        with self._lock:
            rows = self._db().execute(
                "SELECT " + ",".join(FIELDS) + " FROM points WHERE member=? AND tst>=? ORDER BY tst",
                (member, since),
            ).fetchall()
        return [dict(zip(FIELDS, r)) for r in rows]

    def member_ids(self, base: str) -> set[str]:
        """Ids that still have stored history (points or check-ins) and are `base` or start with `base_`: the only
        ones a new member with that name could be given. The index keeps it from reading everyone else's points."""
        lo, hi = base + "_", base + "_\uffff"
        with self._lock:
            rows = self._db().execute(
                "SELECT member FROM points WHERE member=? OR (member>? AND member<?)"
                " UNION SELECT member FROM checkins WHERE member=? OR (member>? AND member<?)",
                (base, lo, hi, base, lo, hi),
            ).fetchall()
        return {r[0] for r in rows}

    # ---------- check-ins ----------
    def add_checkin(self, member: str, row: dict[str, Any]) -> int:
        with self._lock:
            cur = self._db().execute(
                "INSERT INTO checkins (member,tst,pos_tst,stale,place,by_user) VALUES (?,?,?,?,?,?)",
                (member, row["tst"], row.get("pos_tst"), 1 if row.get("stale") else 0, row.get("place"),
                 row.get("by_user")),
            )
            self._db().commit()
            return int(cur.lastrowid)

    def checkins_page(
        self, member: str, start: int, end: int, after: tuple[int, int] | None = None, limit: int = 500
    ) -> list[dict[str, Any]]:
        """Check-ins oldest first. `after` is the (tst, id) of the last row already read, for the next page."""
        sql = "SELECT id,tst,place,stale FROM checkins WHERE member=? AND tst BETWEEN ? AND ?"
        args: list[Any] = [member, start, end]
        if after is not None:
            sql += " AND (tst>? OR (tst=? AND id>?))"
            args += [after[0], after[0], after[1]]
        sql += " ORDER BY tst, id LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self._db().execute(sql, args).fetchall()
        return [{"id": r[0], "tst": r[1], "place": r[2], "stale": bool(r[3])} for r in rows]

    def latest_checkin_ids(self) -> dict[str, int]:
        """The newest check-in id per member, so the card knows when to fetch them again."""
        with self._lock:
            rows = self._db().execute("SELECT member, MAX(id) FROM checkins GROUP BY member").fetchall()
        return {r[0]: int(r[1]) for r in rows}

    def delete_member(self, member: str) -> None:
        with self._lock:
            self._db().execute("DELETE FROM points WHERE member=?", (member,))
            self._db().execute("DELETE FROM checkins WHERE member=?", (member,))
            self._db().execute("DELETE FROM forward_queue WHERE member=?", (member,))
            self._db().commit()

    def prune(self, days: int) -> int:
        cutoff = int(time.time()) - days * 86400
        with self._lock:
            cur = self._db().execute("DELETE FROM points WHERE tst<?", (cutoff,))
            self._db().execute("DELETE FROM checkins WHERE tst<?", (cutoff,))
            self._db().commit()
            return cur.rowcount

    # ---------- location forwarding (forward.py) ----------
    # Always read together with the points: one that was deleted here is never passed on afterwards.
    _WAITING = " FROM forward_queue q JOIN points p ON p.member=q.member AND p.tst=q.tst"

    def forward_next(self, target: str, member: str, after: int, limit: int) -> list[dict[str, Any]]:
        """What still has to go to this server for this person, oldest first."""
        with self._lock:
            rows = self._db().execute(
                "SELECT " + ",".join("p." + f for f in FIELDS) + self._WAITING
                + " WHERE q.target=? AND q.member=? AND q.tst>? ORDER BY q.tst LIMIT ?",
                (target, member, after, limit),
            ).fetchall()
        return [dict(zip(FIELDS, r)) for r in rows]

    def forward_newest(self, target: str, member: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db().execute(
                "SELECT " + ",".join("p." + f for f in FIELDS) + self._WAITING
                + " WHERE q.target=? AND q.member=? ORDER BY q.tst DESC LIMIT 1",
                (target, member),
            ).fetchone()
        return dict(zip(FIELDS, row)) if row else None

    def forward_done(self, target: str, member: str, tsts: list[int]) -> None:
        with self._lock:
            self._db().executemany(
                "DELETE FROM forward_queue WHERE target=? AND member=? AND tst=?", [(target, member, t) for t in tsts])
            self._db().commit()

    def forward_counts(self) -> dict[tuple[str, str], int]:
        with self._lock:
            rows = self._db().execute("SELECT q.target, q.member, COUNT(*)" + self._WAITING + " GROUP BY 1, 2").fetchall()
        return {(r[0], r[1]): r[2] for r in rows}

    def forward_keep(self, target: str, members: list[str]) -> None:
        """Drop what waits for this server, except for these people."""
        with self._lock:
            self._db().execute(
                "DELETE FROM forward_queue WHERE target=? AND member NOT IN (" + ",".join("?" * len(members)) + ")",
                (target, *members),
            )
            self._db().commit()

    def forward_prune(self, days: int, most: int) -> dict[str, int]:
        """Drop what waited longer than this many days, what history no longer has, and the oldest when there are too
        many. Returns how many never went out, per server."""
        cutoff = int(time.time()) - days * 86400
        lost: dict[str, int] = {}
        with self._lock:
            db = self._db()
            before = dict(db.execute("SELECT target, COUNT(*) FROM forward_queue GROUP BY target").fetchall())
            db.execute(
                "DELETE FROM forward_queue WHERE tst<? OR NOT EXISTS"
                " (SELECT 1 FROM points p WHERE p.member=forward_queue.member AND p.tst=forward_queue.tst)", (cutoff,))
            total = db.execute("SELECT COUNT(*) FROM forward_queue").fetchone()[0]
            if total > most:
                db.execute(
                    "DELETE FROM forward_queue WHERE (target,member,tst) IN"
                    " (SELECT target,member,tst FROM forward_queue ORDER BY tst LIMIT ?)", (total - most,))
            after = dict(db.execute("SELECT target, COUNT(*) FROM forward_queue GROUP BY target").fetchall())
            db.commit()
        for target, n in before.items():
            if n > after.get(target, 0):
                lost[target] = n - after.get(target, 0)
        return lost

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
