# app/seed.py
"""First-run data: the crew (from the biometrics file), supplies and protocols (from the challenge JSON),
and the demo accounts. Only fills tables that are empty, so it is safe to run on every start."""
import csv
import json
import sqlite3

from app import config
from app.auth import hash_password
from app.db import now_iso

# The biometrics file gives names like "Cmdr. Yasmine B."; the title tells us the crew role.
ROLE_BY_TITLE = {"Cmdr.": "Commander", "Dr.": "Mission Physician", "Eng.": "Engineer",
                 "Spec.": "Mission Specialist", "Bio.": "Biologist"}

DEMO_STAFF = [("surgeon1", "Flight Surgeon 1", "medical"),
              ("surgeon2", "Flight Surgeon 2", "medical"),
              ("admin", "System Admin", "admin")]


def _crew_from_biometrics() -> list[tuple[str, str]]:
    crew: dict[str, str] = {}
    with open(config.RAW / "crew_biometrics_30240.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            crew.setdefault(row["crew_id"], row["crew_name"])
    return sorted(crew.items())


def _role_of(name: str) -> str:
    return ROLE_BY_TITLE.get(name.split()[0], "Crew member")


def _is_empty(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def seed_if_empty(conn: sqlite3.Connection) -> None:
    if _is_empty(conn, "astronauts"):
        conn.executemany("INSERT INTO astronauts (id, name, role) VALUES (?, ?, ?)",
                         [(cid, name, _role_of(name)) for cid, name in _crew_from_biometrics()])

    if _is_empty(conn, "countermeasures") or _is_empty(conn, "inventory"):
        data = json.loads((config.RAW / "countermeasures_inventory_and_links.json").read_text(encoding="utf-8"))
        protocols = data["permitted_countermeasures"]
        if _is_empty(conn, "countermeasures"):
            conn.executemany(
                "INSERT INTO countermeasures (action_id, name, indication, required_resource, units_per_use) VALUES (?, ?, ?, ?, ?)",
                [(p["action_id"], p["name"], p["indication"], p["required_resource"], p["units_per_use"]) for p in protocols])
        if _is_empty(conn, "inventory"):
            used_by_a_protocol = {p["required_resource"] for p in protocols if p["required_resource"]}
            conn.executemany("INSERT INTO inventory (item, remaining, total, linked) VALUES (?, ?, ?, ?)",
                             [(item, count, count, int(item in used_by_a_protocol))
                              for item, count in data["shipboard_inventory"].items()])

    if _is_empty(conn, "users"):
        demo_hash = hash_password(config.DEMO_PASSWORD)   # same password for every demo account
        now = now_iso()
        accounts = [(u, n, r, None) for u, n, r in DEMO_STAFF]
        for row in conn.execute("SELECT id, name FROM astronauts ORDER BY id"):
            accounts.append((row["id"].lower().replace("-", ""), row["name"], "astronaut", row["id"]))   # AST-02 -> ast02
        conn.executemany(
            "INSERT INTO users (username, name, role, astronaut_id, password_hash, active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            [(u, n, r, a, demo_hash, now) for u, n, r, a in accounts])
