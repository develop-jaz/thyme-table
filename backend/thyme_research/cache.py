"""SQLite JSON key/value cache with per-namespace TTL. One connection per call (thread-safe)."""
from __future__ import annotations
import hashlib, json, sqlite3, time
from .config import CACHE_PATH


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


class Cache:
    def __init__(self, path: str | None = None, enabled: bool = True):
        self.path, self.enabled = path or CACHE_PATH, enabled
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS kv (ns TEXT, k TEXT, ts REAL, v TEXT, PRIMARY KEY(ns,k))")

    def _db(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def get(self, ns: str, key: str, ttl: float):
        """Return (value, age_seconds) or None."""
        if not self.enabled:
            return None
        with self._db() as db:
            row = db.execute("SELECT ts,v FROM kv WHERE ns=? AND k=?", (ns, key)).fetchone()
        if not row or time.time() - row[0] > ttl:
            return None
        return json.loads(row[1]), time.time() - row[0]

    def put(self, ns: str, key: str, value):
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO kv VALUES (?,?,?,?)", (ns, key, time.time(), json.dumps(value, default=str)))

    def stats(self):
        with self._db() as db:
            return dict(db.execute("SELECT ns,COUNT(*) FROM kv GROUP BY ns").fetchall())
