"""Utility to backfill dialogue_event rows from legacy message history."""

from __future__ import annotations

from sqlalchemy import text
import argparse
import sqlite3
from datetime import datetime
from typing import Iterator

from apps.api.app.core.db import get_connection
from apps.api.app.db.repos import continuum_repo
from apps.api.app.db.session import get_session


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chat-id", dest="chat_id", help="Limit to a specific chat UUID")
    parser.add_argument("--since", dest="since", help="ISO timestamp filter (inclusive)")
    parser.add_argument("--limit", dest="limit", type=int, help="Process at most N messages")
    parser.add_argument("--dry-run", action="store_true", help="Only report counts without writing")
    return parser.parse_args()


def _configure_row_factory(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row  # type: ignore[attr-defined]


def _iter_messages(
    conn: sqlite3.Connection,
    *,
    chat_id: str | None,
    since: str | None,
    limit: int | None,
) -> Iterator[sqlite3.Row]:
    clauses = ["role IN ('user','assistant')"]
    params: list = []
    if chat_id:
        clauses.append("chat_id = ?")
        params.append(chat_id)
    if since:
        clauses.append("datetime(created_at) >= datetime(?)")
        params.append(since)
    where = " AND ".join(clauses)
    query = f"SELECT id, chat_id, role, content, created_at, request_id FROM messages WHERE {where} ORDER BY datetime(created_at) ASC"
    if limit:
        query += " LIMIT ?"
        params.append(limit)
    for row in conn.execute(query, params):
        yield row


def _event_exists(session, message_id: str) -> bool:
    stmt = (
        "SELECT 1 FROM dialogue_event WHERE json_extract(meta, '$.message_id') = :mid LIMIT 1"
    )
    return session.execute(text(stmt), {"mid": message_id}).first() is not None


def _coerce_dt(value: str | None) -> datetime:
    if not value:
        return datetime.utcnow()
    # Support both ISO with Z and naive ISO
    cleaned = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return datetime.utcnow()


def run(*, dry_run: bool, chat_id: str | None, since: str | None, limit: int | None) -> None:
    total = 0
    created = 0
    with get_connection() as conn:
        _configure_row_factory(conn)
        with get_session() as session:
            for row in _iter_messages(conn, chat_id=chat_id, since=since, limit=limit):
                total += 1
                message_id = row["id"]
                if _event_exists(session, message_id):
                    continue
                created += 1
                if dry_run:
                    continue
                continuum_repo.safe_add_dialogue_event(
                    session,
                    conversation_id=str(row["chat_id"]),
                    speaker=row["role"],
                    content=row["content"] or "",
                    meta={
                        "message_id": message_id,
                        "source": "backfill",
                        "request_id": row["request_id"],
                    },
                    occurred_at=_coerce_dt(row["created_at"]),
                )
    if dry_run:
        print(f"[dry-run] would create {created} dialogue_event rows (scanned {total})")
    else:
        print(f"Created {created} dialogue_event rows (scanned {total})")


if __name__ == "__main__":
    args = _parse_args()
    run(dry_run=args.dry_run, chat_id=args.chat_id, since=args.since, limit=args.limit)
