#!/usr/bin/env python3
import json
import sqlite3
from pathlib import Path

DB = Path("memory/retrieval.sqlite")


def ensure_column(con):
    cols = {r[1] for r in con.execute("PRAGMA table_info(entries)")}
    if "session_id" not in cols:
        con.execute("ALTER TABLE entries ADD COLUMN session_id TEXT")
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_entries_session_ts ON entries(session_id, ts)")


def main(apply=False):
    con = sqlite3.connect(DB)
    try:
        ensure_column(con)
        rows = list(
            con.execute(
                'SELECT id, meta FROM entries WHERE session_id IS NULL OR session_id = ""')
        )
        to_update = []
        for eid, meta in rows:
            try:
                m = json.loads(meta or "{}")
            except Exception:
                m = {}
            sid = (m or {}).get("session_id")
            if sid:
                to_update.append((sid, eid))
        print(
            f"candidates={len(rows)}; will_update={len(to_update)}; apply={apply}")
        if apply and to_update:
            con.executemany(
                "UPDATE entries SET session_id = ? WHERE id = ?", to_update)
            con.commit()
            print("updated:", len(to_update))
    finally:
        con.close()


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    main(apply=a.apply)
