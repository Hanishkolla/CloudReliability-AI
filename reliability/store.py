"""Bounded SQLite telemetry storage; each call opens its own connection."""
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager
from .config import DATABASE

SCHEMA = """CREATE TABLE IF NOT EXISTS spans (
 id INTEGER PRIMARY KEY, ts REAL NOT NULL, trace_id TEXT NOT NULL,
 source TEXT NOT NULL, target TEXT NOT NULL, duration_ms REAL NOT NULL,
 status INTEGER NOT NULL, operation TEXT NOT NULL, started_ts REAL, error_kind TEXT);
 CREATE INDEX IF NOT EXISTS spans_ts ON spans(ts);
 CREATE INDEX IF NOT EXISTS spans_trace ON spans(trace_id);"""

class Store:
    def __init__(self, path=DATABASE):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)
            cols={row["name"] for row in conn.execute("PRAGMA table_info(spans)")}
            for name,kind in (("started_ts","REAL"),("error_kind","TEXT")):
                if name not in cols:
                    conn.execute(f"ALTER TABLE spans ADD COLUMN {name} {kind}")

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def add(self, span):
        self.add_many([span])

    def add_many(self, spans):
        values=[(s.get("ts",time.time()),s["trace_id"],s["source"],s["target"],s["duration_ms"],
                 s["status"],s["operation"],s.get("started_ts"),s.get("error_kind")) for s in spans]
        with self.connect() as conn:
            conn.executemany("INSERT INTO spans(ts,trace_id,source,target,duration_ms,status,operation,started_ts,error_kind) VALUES(?,?,?,?,?,?,?,?,?)",values)

    def recent(self, minutes=60, limit=50000):
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM spans WHERE ts>=? ORDER BY id DESC LIMIT ?", (time.time()-minutes*60, limit)).fetchall()
        return [dict(row) for row in reversed(rows)]

    def trace(self, trace_id):
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM spans WHERE trace_id=? ORDER BY id", (trace_id,)).fetchall()
        return [dict(row) for row in rows]

    def prune(self, hours=24):
        with self.connect() as conn:
            conn.execute("DELETE FROM spans WHERE ts<?", (time.time()-hours*3600,))
