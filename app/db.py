# app/db.py
"""SQLite database: schema, connection helper and first-run seeding.

One file (data/state/bioastra.db), no server to install. Every request opens its own short
connection. FastAPI may enter the dependency, run the endpoint, and close the connection on
different worker threads, so each request-scoped connection allows sequential cross-thread use.
"""
import sqlite3
from datetime import datetime, timezone

from app import config

DB_FILE = config.DB_FILE   # tests replace this with a temporary file


def now_iso() -> str:
    """UTC timestamp in the same shape the rest of the project uses (sortable as text)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


SCHEMA = """
CREATE TABLE IF NOT EXISTS astronauts (
    id          TEXT PRIMARY KEY,               -- AST-01 ... (same ids as the biometrics data)
    name        TEXT NOT NULL,
    role        TEXT NOT NULL,
    age         INTEGER,                        -- medical file: NULL until someone fills it in
    blood_type  TEXT,
    allergies   TEXT,
    notes       TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS users (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    username       TEXT NOT NULL UNIQUE,
    name           TEXT NOT NULL,
    role           TEXT NOT NULL CHECK (role IN ('medical', 'admin', 'astronaut')),
    astronaut_id   TEXT REFERENCES astronauts(id),
    password_hash  TEXT NOT NULL,
    active         INTEGER NOT NULL DEFAULT 1,
    created_at     TEXT NOT NULL,
    CHECK ((role = 'astronaut') = (astronaut_id IS NOT NULL))   -- astronaut accounts must point to an astronaut
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash  TEXT PRIMARY KEY,               -- SHA-256 of the token; the token itself is never stored
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS countermeasures (    -- the permitted protocols (from the challenge JSON)
    action_id         TEXT PRIMARY KEY,         -- CM-01 ...
    name              TEXT NOT NULL,
    indication        TEXT NOT NULL,
    required_resource TEXT,                     -- NULL = needs no supplies
    units_per_use     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS inventory (
    item       TEXT PRIMARY KEY,
    remaining  INTEGER NOT NULL CHECK (remaining >= 0),
    total      INTEGER NOT NULL,
    linked     INTEGER NOT NULL DEFAULT 1       -- 0 = no protocol uses this supply
);

CREATE TABLE IF NOT EXISTS tasks (              -- what a surgeon sends to an astronaut
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    astronaut_id  TEXT NOT NULL REFERENCES astronauts(id),
    protocol      TEXT NOT NULL,                -- an action_id, or 'custom'
    label         TEXT NOT NULL,
    how           TEXT NOT NULL,
    why           TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
    assigned_by   TEXT NOT NULL,
    note          TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    done_at       TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_astronaut ON tasks(astronaut_id, status);

CREATE TABLE IF NOT EXISTS task_supplies (      -- supplies a task is expected to use
    task_id  INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    item     TEXT NOT NULL REFERENCES inventory(item),
    needed   INTEGER NOT NULL CHECK (needed > 0),
    PRIMARY KEY (task_id, item)
);

CREATE TABLE IF NOT EXISTS usage_log (          -- supplies really used (this is what lowers stock)
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    at            TEXT NOT NULL,
    astronaut_id  TEXT NOT NULL REFERENCES astronauts(id),
    item          TEXT NOT NULL REFERENCES inventory(item),
    qty           INTEGER NOT NULL CHECK (qty > 0),
    protocol      TEXT,
    task_id       INTEGER REFERENCES tasks(id)
);

CREATE TABLE IF NOT EXISTS checkins (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    astronaut_id  TEXT NOT NULL REFERENCES astronauts(id),
    at            TEXT NOT NULL,
    feeling       TEXT NOT NULL,
    symptoms      TEXT NOT NULL DEFAULT '[]',   -- JSON list
    note          TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS alerts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    astronaut_id  TEXT NOT NULL REFERENCES astronauts(id),
    level         TEXT NOT NULL CHECK (level IN ('advisory', 'critical')),
    created_at    TEXT NOT NULL,
    acked_by      TEXT,
    acked_at      TEXT
);

CREATE TABLE IF NOT EXISTS packets (            -- the delay-tolerant (DTN) queue
    id          TEXT PRIMARY KEY,
    priority    TEXT NOT NULL CHECK (priority IN ('critical', 'routine')),
    sender      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'queued',
    attempts    INTEGER NOT NULL DEFAULT 0
);
"""


def connect() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def get_db():
    """FastAPI dependency: one connection per request, always closed."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Create the tables (if missing) and fill the empty ones with the demo data."""
    from app.seed import seed_if_empty   # imported here to avoid a circular import
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        seed_if_empty(conn)
        conn.commit()
    finally:
        conn.close()
