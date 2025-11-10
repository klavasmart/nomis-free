#!/usr/bin/env python3
import os
import sqlite3

DB = os.path.expanduser("~/nomis_project/memory_engine/storage.db")


def get_context(query: str, limit: int = 3):
    if not os.path.exists(DB):
        return []
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    q = f"%{query}%"
    cur.execute(
        "SELECT text FROM memory WHERE text LIKE ? ORDER BY created_at DESC LIMIT ?", (
            q, limit)
    )
    rows = [r[0] for r in cur.fetchall()]
    conn.close()
    return rows
