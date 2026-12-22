"""SQLite inventory: devices, the addresses they have used, and an activity log."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
  mac TEXT PRIMARY KEY,
  first_seen REAL NOT NULL,
  last_seen REAL NOT NULL,
  data TEXT NOT NULL            -- JSON: everything else (see Inventory in server.py)
);
CREATE TABLE IF NOT EXISTS ips (
  mac TEXT NOT NULL, ip TEXT NOT NULL, first_seen REAL NOT NULL, last_seen REAL NOT NULL,
  PRIMARY KEY (mac, ip)
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL, kind TEXT NOT NULL, mac TEXT, text TEXT
);
CREATE INDEX IF NOT EXISTS events_ts ON events (ts);
CREATE TABLE IF NOT EXISTS wifi (      -- signal strength (dBm), one row per device and quarter of an hour
  mac TEXT NOT NULL, t INTEGER NOT NULL, n INTEGER NOT NULL, total INTEGER NOT NULL,
  lo INTEGER NOT NULL, hi INTEGER NOT NULL, band TEXT,
  PRIMARY KEY (mac, t)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS items (     -- things that aren't on the network. AUTOINCREMENT: a printed label's number is never reused
  id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS files (     -- receipts and photos; the files themselves are in the data folder
  id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL,
  size INTEGER NOT NULL, path TEXT NOT NULL, added REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS files_ref ON files (ref);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


WIFI_STEP = 900
WIFI_DAYS = 30


def _marks(values: list[str]) -> str:
    return ",".join("?" * len(values))


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.folder = path.parent
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.executescript(SCHEMA)

    # devices
    def load_devices(self) -> dict[str, dict]:
        out = {}
        for r in self.db.execute("SELECT * FROM devices"):
            d = json.loads(r["data"])
            d.update(mac=r["mac"], first_seen=r["first_seen"], last_seen=r["last_seen"])
            out[r["mac"]] = d
        return out

    def save_device(self, d: dict) -> None:
        data = {k: v for k, v in d.items() if k not in ("mac", "first_seen", "last_seen")}
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO devices VALUES (?,?,?,?)",
                            (d["mac"], d["first_seen"], d["last_seen"], json.dumps(data, default=list)))

    def delete_device(self, mac: str, keep_history: bool = False) -> None:
        with self.lock, self.db:
            self.db.execute("DELETE FROM devices WHERE mac=?", (mac,))
            if not keep_history:
                self.db.execute("DELETE FROM ips WHERE mac=?", (mac,))
                self.db.execute("DELETE FROM wifi WHERE mac=?", (mac,))

    # IP history
    def seen_ip(self, mac: str, ip: str, ts: float) -> None:
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO ips VALUES (?,?,?,?) ON CONFLICT(mac, ip) DO UPDATE SET last_seen=excluded.last_seen",
                (mac, ip, ts, ts))

    def ip_history(self, macs: list[str]) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT ip, MIN(first_seen) AS first_seen, MAX(last_seen) AS last_seen FROM ips "
            f"WHERE mac IN ({_marks(macs)}) GROUP BY ip ORDER BY 3 DESC LIMIT 20", macs)]

    # belongings
    @staticmethod
    def _item(r: sqlite3.Row) -> dict:
        return {**json.loads(r["data"]), "id": r["id"], "created": r["created"]}

    def items(self) -> list[dict]:
        return [self._item(r) for r in self.db.execute("SELECT * FROM items ORDER BY id")]

    def item(self, item_id: int) -> dict | None:
        r = self.db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        return self._item(r) if r else None

    def save_item(self, it: dict) -> dict:
        data = json.dumps({k: v for k, v in it.items() if k not in ("id", "created")})
        with self.lock, self.db:
            if "id" in it:
                self.db.execute("UPDATE items SET data=? WHERE id=?", (data, it["id"]))
                return it
            ts = time.time()
            cur = self.db.execute("INSERT INTO items (created, data) VALUES (?,?)", (ts, data))
        return {**it, "id": cur.lastrowid, "created": ts}

    def delete_item(self, item_id: int) -> None:
        with self.lock, self.db:
            self.db.execute("DELETE FROM items WHERE id=?", (item_id,))

    def files(self, ref: str | None = None) -> list[dict]:
        where, args = (" WHERE ref=?", (ref,)) if ref is not None else ("", ())
        return [dict(r) for r in self.db.execute(f"SELECT * FROM files{where} ORDER BY id", args)]

    def file(self, file_id: int) -> dict | None:
        r = self.db.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
        return dict(r) if r else None

    def add_file(self, ref: str, name: str, kind: str, size: int, path: str, ts: float) -> dict:
        with self.lock, self.db:
            cur = self.db.execute("INSERT INTO files (ref, name, type, size, path, added) VALUES (?,?,?,?,?,?)",
                                  (ref, name, kind, size, path, ts))
        return {"id": cur.lastrowid, "ref": ref, "name": name, "type": kind, "size": size, "path": path, "added": ts}

    def delete_file(self, file_id: int) -> None:
        with self.lock, self.db:
            self.db.execute("DELETE FROM files WHERE id=?", (file_id,))

    def move_files(self, old: str, new: str) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE files SET ref=? WHERE ref=?", (new, old))

    # Wi-Fi signal history
    def add_signals(self, rows: list[tuple[str, int, str | None]], ts: float) -> None:
        """rows: (mac, dBm, band)"""
        t = int(ts) // WIFI_STEP * WIFI_STEP
        with self.lock, self.db:
            self.db.executemany(
                "INSERT INTO wifi VALUES (?,?,1,?,?,?,?) ON CONFLICT(mac, t) DO UPDATE SET n=n+1, "
                "total=total+excluded.total, lo=min(lo, excluded.lo), hi=max(hi, excluded.hi), band=excluded.band",
                [(mac, t, v, v, v, band) for mac, v, band in rows])

    def signals(self, since: float, step: int, macs: list[str] | None = None) -> list[dict]:
        """Average, lowest and highest per device and `step` seconds, oldest first."""
        step = max(step, WIFI_STEP)
        who = f" AND mac IN ({_marks(macs)})" if macs else ""
        return [dict(r) for r in self.db.execute(
            "SELECT mac, t / ? * ? AS t, SUM(n) AS n, SUM(total) AS total, MIN(lo) AS lo, MAX(hi) AS hi, MAX(band) AS band "
            f"FROM wifi WHERE t >= ?{who} GROUP BY mac, t / ? ORDER BY 2", (step, step, int(since), *(macs or []), step))]

    # events
    def add_event(self, kind: str, mac: str | None, text: str, ts: float | None = None) -> dict:
        ts = ts or time.time()
        with self.lock, self.db:
            cur = self.db.execute("INSERT INTO events (ts, kind, mac, text) VALUES (?,?,?,?)", (ts, kind, mac, text))
        return {"id": cur.lastrowid, "ts": ts, "kind": kind, "mac": mac, "text": text}

    def update_event(self, event_id: int, text: str) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE events SET text=? WHERE id=?", (text, event_id))

    def events(self, limit: int = 200, macs: list[str] | None = None, kinds: list[str] | None = None,
               before: int | None = None, text: str = "", text_macs: list[str] | None = None) -> list[dict]:
        """Newest first. The filters run in the database, so a busy log can't push out what was asked for.

        text: every word must be in the event's text, or the event is about one of text_macs.
        """
        where, args = [], []
        if macs:
            where.append(f"mac IN ({_marks(macs)})")
            args += macs
        if kinds:
            where.append(f"kind IN ({_marks(kinds)})")
            args += kinds
        words = text.split()
        if words:
            likes = " AND ".join(["text LIKE ? ESCAPE '!'"] * len(words))
            args += ["%" + "".join("!" + c if c in "!%_" else c for c in w) + "%" for w in words]
            about = f" OR mac IN ({_marks(text_macs)})" if text_macs else ""
            args += text_macs or []
            where.append(f"(({likes}){about})")
        if before is not None:
            where.append("id < ?")
            args.append(before)
        sql = "SELECT * FROM events" + (" WHERE " + " AND ".join(where) if where else "")
        return [dict(r) for r in self.db.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limit))]

    # meta
    def get_meta(self, k: str) -> str | None:
        r = self.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else None

    def set_meta(self, k: str, v: str | None) -> None:
        with self.lock, self.db:
            if v is None:
                self.db.execute("DELETE FROM meta WHERE k=?", (k,))
            else:
                self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (k, v))

    def prune(self, keep_days: int) -> None:
        cutoff = time.time() - keep_days * 86400
        with self.lock, self.db:
            self.db.execute("DELETE FROM events WHERE ts < ?", (cutoff,))
            self.db.execute("DELETE FROM ips WHERE last_seen < ?", (cutoff,))
            self.db.execute("DELETE FROM wifi WHERE t < ?", (int(time.time() - WIFI_DAYS * 86400),))
