#!/usr/bin/env python3
"""Apply the canonical CodeMemory FTS5 schema."""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

DEFAULT_DB = Path(os.environ.get("CODE_MEMORY_SQLITE",
                  "memory/code_retrieval.sqlite"))
SQL_FILE = Path(__file__).resolve(
).parents[1] / "scripts/sql/001_codememory_fts5.sql"


def main() -> int:
    db_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB
    if not SQL_FILE.exists():
        print(f"[error] migration SQL not found: {SQL_FILE}")
        return 1

    print(f"[i] migrating CodeMemory schema in {db_path}")
    sql = SQL_FILE.read_text(encoding="utf-8")

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(sql)
        conn.execute("VACUUM")
        conn.commit()
    finally:
        conn.close()

    print("[✓] migration complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
