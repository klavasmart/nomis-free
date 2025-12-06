from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from uuid import uuid4

from apps.api.app.repositories import messages as repo


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE messages (
            id TEXT PRIMARY KEY,
            chat_id TEXT NOT NULL,
            parent_id TEXT,
            role TEXT NOT NULL,
            status TEXT NOT NULL,
            content TEXT,
            created_at TEXT NOT NULL,
            attachments TEXT,
            metadata TEXT,
            supersedes_id TEXT,
            superseded_by_id TEXT,
            request_id TEXT,
            params TEXT
        )
        """
    )
    return conn


def _insert(
    conn: sqlite3.Connection,
    *,
    chat_id: str,
    role: str,
    created_at: datetime,
    parent_id: str | None = None,
    supersedes_id: str | None = None,
    superseded_by_id: str | None = None,
    status: str = 'ok',
    content: str = '',
) -> str:
    message_id = str(uuid4())
    conn.execute(
        """
        INSERT INTO messages (
            id, chat_id, parent_id, role, status, content, created_at,
            attachments, metadata, supersedes_id, superseded_by_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, '[]', NULL, ?, ?)
        """,
        (
            message_id,
            chat_id,
            parent_id,
            role,
            status,
            content,
            created_at.isoformat(),
            supersedes_id,
            superseded_by_id,
        ),
    )
    conn.commit()
    return message_id


def test_get_current_assistant_prefers_leaf():
    conn = _make_conn()
    chat_id = str(uuid4())
    base = datetime.utcnow()
    user_id = _insert(
        conn,
        chat_id=chat_id,
        role='user',
        created_at=base,
        content='hello',
    )
    first = _insert(
        conn,
        chat_id=chat_id,
        role='assistant',
        parent_id=user_id,
        created_at=base + timedelta(seconds=1),
        superseded_by_id=str(uuid4()),
        content='draft',
    )
    second = _insert(
        conn,
        chat_id=chat_id,
        role='assistant',
        parent_id=user_id,
        created_at=base + timedelta(seconds=2),
        supersedes_id=first,
        content='final',
    )
    conn.execute(
        "UPDATE messages SET superseded_by_id=? WHERE id=?",
        (second, first),
    )
    conn.commit()

    current = repo.get_current_assistant_for_user(conn, user_id)
    assert current is not None
    assert str(current.id) == second


def test_get_current_assistant_falls_back_to_latest_when_no_leaves():
    conn = _make_conn()
    chat_id = str(uuid4())
    base = datetime.utcnow()
    user_id = _insert(
        conn,
        chat_id=chat_id,
        role='user',
        created_at=base,
    )
    _insert(
        conn,
        chat_id=chat_id,
        role='assistant',
        parent_id=user_id,
        created_at=base + timedelta(seconds=1),
        superseded_by_id=str(uuid4()),
    )
    latest = _insert(
        conn,
        chat_id=chat_id,
        role='assistant',
        parent_id=user_id,
        created_at=base + timedelta(seconds=5),
        superseded_by_id=str(uuid4()),
    )

    current = repo.get_current_assistant_for_user(conn, user_id)
    assert current is not None
    assert str(current.id) == latest


def test_chat_timeline_pairs_user_with_current_response():
    conn = _make_conn()
    chat_id = str(uuid4())
    base = datetime.utcnow()
    first_user = _insert(
        conn,
        chat_id=chat_id,
        role='user',
        created_at=base,
        content='u1',
    )
    _insert(
        conn,
        chat_id=chat_id,
        role='assistant',
        parent_id=first_user,
        created_at=base + timedelta(seconds=1),
        content='a1',
    )
    second_user = _insert(
        conn,
        chat_id=chat_id,
        role='user',
        created_at=base + timedelta(seconds=2),
        content='u2',
    )

    timeline = repo.get_chat_timeline(conn, chat_id)
    assert len(timeline) == 2
    assert str(timeline[0].user.id) == first_user
    assert len(timeline[0].assistants) == 1
    assert timeline[0].assistants[0].content == 'a1'
    assert timeline[0].current_assistant_id == timeline[0].assistants[0].id
    assert str(timeline[1].user.id) == second_user
    assert timeline[1].assistants == []
    assert timeline[1].current_assistant_id is None
