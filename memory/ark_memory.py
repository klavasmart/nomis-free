from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from core.db import open_sqlite

DEFAULT_JSONL = Path(os.getenv("ARK_MEMORY_JSONL",
                     "storage/ark_sessions.jsonl"))
DEFAULT_SQLITE = Path(os.getenv("ARK_MEMORY_SQLITE",
                      "memory/ark_sessions.sqlite"))
TOPK_DEFAULT = int(os.getenv("ARK_MEMORY_TOPK", "5"))


def _ensure_dirs(jsonl_path: Path, sqlite_path: Path) -> None:
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)


def _ensure_sqlite(jsonl_path: Path, sqlite_path: Path) -> None:
    _ensure_dirs(jsonl_path, sqlite_path)
    with open_sqlite(str(sqlite_path)) as con:
        cur = con.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA synchronous=NORMAL;")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                ts INTEGER NOT NULL,
                prompt TEXT,
                final TEXT,
                plan_json TEXT,
                steps_json TEXT,
                tags TEXT
            );
            """
        )
        cur.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS session_fts
            USING fts5(session_id UNINDEXED, content, tags);
            """
        )
        con.commit()


def _open_paths(
    jsonl_path: Path | None = None, sqlite_path: Path | None = None
) -> tuple[Path, Path]:
    return jsonl_path or DEFAULT_JSONL, sqlite_path or DEFAULT_SQLITE


def record_session(
    prompt: str,
    plan: dict[str, Any] | None,
    steps: list[dict[str, Any]] | None,
    final: str,
    *,
    tags: list[str] | None = None,
    jsonl_path: Path | None = None,
    sqlite_path: Path | None = None,
) -> dict[str, Any]:
    jsonl_path, sqlite_path = _open_paths(jsonl_path, sqlite_path)
    _ensure_dirs(jsonl_path, sqlite_path)
    _ensure_sqlite(jsonl_path, sqlite_path)

    session_id = str(uuid.uuid4())
    ts = int(time.time())
    payload = {
        "session_id": session_id,
        "ts": ts,
        "prompt": prompt,
        "plan": plan or {},
        "steps": steps or [],
        "final": final,
        "tags": tags or [],
    }

    with open(jsonl_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")

    content_parts = [prompt or "", final or ""]
    if plan:
        content_parts.append(json.dumps(plan, ensure_ascii=False))
    if steps:
        content_parts.append(json.dumps(steps, ensure_ascii=False))
    if tags:
        content_parts.append(" ".join(tags))
    content = "\n".join(p for p in content_parts if p)

    tags_str = " ".join(tags or [])

    with open_sqlite(str(sqlite_path)) as con:
        con.execute(
            """
            INSERT OR REPLACE INTO sessions(session_id, ts, prompt, final, plan_json, steps_json, tags)
            VALUES(?,?,?,?,?,?,?)
            """,
            (
                session_id,
                ts,
                prompt,
                final,
                json.dumps(plan or {}, ensure_ascii=False),
                json.dumps(steps or [], ensure_ascii=False),
                tags_str,
            ),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO session_fts(session_id, content, tags)
            VALUES(?,?,?)
            """,
            (session_id, content, tags_str),
        )
        con.commit()

    return {"ok": True, "session_id": session_id, "ts": ts}


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    def _loads(raw: str, default: Any) -> Any:
        try:
            return json.loads(raw) if raw else default
        except json.JSONDecodeError:
            return default

    return {
        "session_id": row["session_id"],
        "ts": row["ts"],
        "prompt": row["prompt"],
        "final": row["final"],
        "plan": _loads(row["plan_json"], {}),
        "steps": _loads(row["steps_json"], []),
        "tags": (row["tags"] or "").split() if row["tags"] else [],
    }


def _fts_query(raw: str) -> str:
    tokens = re.findall(r"[\w-]+", raw or "")
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"' for t in tokens)


def recall(
    query: str,
    k: int | None = None,
    *,
    sqlite_path: Path | None = None,
) -> dict[str, Any]:
    jsonl_path, sqlite_path = _open_paths(None, sqlite_path)
    _ensure_sqlite(jsonl_path, sqlite_path)
    q = _fts_query(query)
    if not q:
        return {"hits": []}
    limit = max(1, int(k or TOPK_DEFAULT))
    with open_sqlite(str(sqlite_path)) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            """
            SELECT sessions.session_id, sessions.ts, sessions.prompt, sessions.final,
                   sessions.plan_json, sessions.steps_json, sessions.tags
            FROM session_fts
            JOIN sessions ON session_fts.session_id = sessions.session_id
            WHERE session_fts MATCH ?
            ORDER BY bm25(session_fts)
            LIMIT ?
            """,
            (q, limit),
        ).fetchall()
    return {"hits": [_row_to_dict(r) for r in rows]}


def recent(
    k: int | None = None,
    *,
    sqlite_path: Path | None = None,
) -> dict[str, Any]:
    jsonl_path, sqlite_path = _open_paths(None, sqlite_path)
    _ensure_sqlite(jsonl_path, sqlite_path)
    limit = max(1, int(k or TOPK_DEFAULT))
    with open_sqlite(str(sqlite_path)) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            """
            SELECT session_id, ts, prompt, final, plan_json, steps_json, tags
            FROM sessions
            ORDER BY ts DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {"items": [_row_to_dict(r) for r in rows]}


def ark_memory_recall(tool_input: dict[str, Any]) -> dict[str, Any]:
    query = tool_input.get("q") or tool_input.get("query") or ""
    topk = tool_input.get("k") or tool_input.get("topk")
    return recall(query, topk)
