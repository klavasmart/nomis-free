from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from core.db import open_sqlite

DEFAULT_JSONL = Path(os.getenv("CODE_MEMORY_JSONL",
                     "storage/code_entries.jsonl"))
DEFAULT_SQLITE = Path(os.getenv("CODE_MEMORY_SQLITE",
                      "memory/code_retrieval.sqlite"))
TOPK_DEFAULT = int(os.getenv("CODE_MEMORY_TOPK_DEFAULT", "8"))


def _ensure_dirs(jsonl_path: Path, sqlite_path: Path) -> None:
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)


def _ensure_sqlite(jsonl_path: Path, sqlite_path: Path) -> None:
    _ensure_dirs(jsonl_path, sqlite_path)
    with open_sqlite(str(sqlite_path)) as con:
        cur = con.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA synchronous=NORMAL;")

        cols = {row[1] for row in cur.execute(
            "PRAGMA table_info(code_entries_fts)").fetchall()}
        if cols and {"ts", "role", "text", "meta"} - cols:
            cur.execute("DROP TABLE IF EXISTS code_entries_fts")
            cols = set()

        if not cols:
            cur.execute(
                """
                CREATE VIRTUAL TABLE code_entries_fts
                USING fts5(ts UNINDEXED, role UNINDEXED, text, meta);
                """
            )
        con.commit()


def add_entry(
    role: str,
    text: str,
    meta: dict[str, Any] | None = None,
    *,
    jsonl_path: Path | None = None,
    sqlite_path: Path | None = None,
) -> dict[str, Any]:
    jsonl_path = jsonl_path or DEFAULT_JSONL
    sqlite_path = sqlite_path or DEFAULT_SQLITE
    _ensure_sqlite(jsonl_path, sqlite_path)

    ts = int(time.time())
    payload = {
        "ts": ts,
        "role": role or "agent",
        "text": text or "",
        "meta": meta or {},
    }

    with open(jsonl_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")

    with open_sqlite(str(sqlite_path)) as con:
        con.execute(
            "INSERT INTO code_entries_fts(ts, role, text, meta) VALUES(?,?,?,?)",
            (
                ts,
                payload["role"],
                payload["text"],
                json.dumps(payload["meta"], ensure_ascii=False),
            ),
        )
        con.commit()

    return {"ok": True, "ts": ts}


def recent(
    n: int = TOPK_DEFAULT,
    *,
    sqlite_path: Path | None = None,
) -> dict[str, Any]:
    sqlite_path = sqlite_path or DEFAULT_SQLITE
    _ensure_sqlite(DEFAULT_JSONL, sqlite_path)
    limit = max(1, int(n))
    with open_sqlite(str(sqlite_path)) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT ts, role, text, meta FROM code_entries_fts ORDER BY ts DESC LIMIT ?",
            (limit,),
        ).fetchall()
    items = [
        {
            "ts": row["ts"],
            "role": row["role"],
            "text": row["text"],
            "meta": json.loads(row["meta"] or "{}"),
        }
        for row in rows
    ]
    return {"items": items}


def search(
    q: str,
    k: int = TOPK_DEFAULT,
    *,
    sqlite_path: Path | None = None,
) -> dict[str, Any]:
    sqlite_path = sqlite_path or DEFAULT_SQLITE
    _ensure_sqlite(DEFAULT_JSONL, sqlite_path)
    query = (q or "").strip()
    if not query:
        return {"hits": []}
    limit = max(1, int(k))
    with open_sqlite(str(sqlite_path)) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            """
            SELECT ts, role, text, meta
            FROM code_entries_fts
            WHERE code_entries_fts MATCH ?
            ORDER BY bm25(code_entries_fts) ASC, ts DESC
            LIMIT ?
            """,
            (query, limit),
        ).fetchall()
    hits = [
        {
            "ts": row["ts"],
            "role": row["role"],
            "text": row["text"],
            "meta": json.loads(row["meta"] or "{}"),
        }
        for row in rows
    ]
    return {"hits": hits}


def mem_code_add(
    text: str, meta: dict[str, Any] | None = None, role: str = "agent"
) -> dict[str, Any]:
    return add_entry(role=role, text=text, meta=meta)


def mem_code_recent(n: int = TOPK_DEFAULT) -> dict[str, Any]:
    return recent(n)


def mem_code_search(q: str, k: int = TOPK_DEFAULT) -> dict[str, Any]:
    return search(q, k)
