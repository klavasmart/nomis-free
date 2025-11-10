from __future__ import annotations

import sqlite3


def open_sqlite(
    path: str, *, check_same_thread: bool = False, isolation_level: str | None = None
) -> sqlite3.Connection:
    """Open SQLite connection with sane defaults (WAL, normal sync).

    Args:
        path: database path
        check_same_thread: passed to sqlite3.connect
        isolation_level: isolation level; defaults to None (autocommit)
    """
    con = sqlite3.connect(
        path, check_same_thread=check_same_thread, isolation_level=isolation_level
    )
    try:
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        con.execute("PRAGMA temp_store=MEMORY;")
        con.execute("PRAGMA foreign_keys=ON;")
        con.execute("PRAGMA cache_size=-20000;")
        con.execute("PRAGMA locking_mode=NORMAL;")
    except Exception:
        # pragma statements are best-effort; ignore if unavailable
        pass
    return con


def q(con: sqlite3.Connection, sql: str, *args: object) -> sqlite3.Cursor:
    """Convenience helper for quick read-only queries."""
    return con.execute(sql, args)
