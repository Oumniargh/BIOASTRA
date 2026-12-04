"""Create (or reset) the database.

Run from the repo root:
    python -m scripts.init_db            # create it if missing, fill empty tables
    python -m scripts.init_db --reset    # delete the file and start again from the demo data
"""
import argparse

from app import db


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the BioAstra database.")
    parser.add_argument("--reset", action="store_true", help="delete the database file first")
    args = parser.parse_args()

    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            path = db.DB_FILE.with_name(db.DB_FILE.name + suffix)
            if path.exists():
                path.unlink()
        print("Old database deleted.")

    db.init_db()
    conn = db.connect()
    for table in ("astronauts", "users", "inventory", "countermeasures"):
        print(f"{table:16} {conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]} rows")
    conn.close()
    print(f"Database ready: {db.DB_FILE}")


if __name__ == "__main__":
    main()
