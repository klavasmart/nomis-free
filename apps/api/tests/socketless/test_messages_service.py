from __future__ import annotations

import os
import sqlite3
from datetime import datetime

import pytest

os.environ.setdefault('MODE', 'embedded')
os.environ.setdefault('APP_ENABLE_OBS_MW', '0')

from apps.api.app.services import messages as message_svc  # noqa: E402


@pytest.fixture()
def conn():
    connection = sqlite3.connect(':memory:')
    connection.row_factory = sqlite3.Row
    connection.executescript(
        """
        CREATE TABLE chats (
            id TEXT PRIMARY KEY,
            title TEXT,
            archived INTEGER DEFAULT 0,
            meta TEXT,
            system_prompt TEXT,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE messages (
            id TEXT PRIMARY KEY,
            chat_id TEXT NOT NULL,
            parent_id TEXT,
            role TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'ok',
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            attachments TEXT,
            tool_calls TEXT,
            token_usage TEXT,
            metadata TEXT,
            supersedes_id TEXT,
            superseded_by_id TEXT,
            request_id TEXT,
            params TEXT
        );
        """
    )
    yield connection
    connection.close()


def _seed_chat(conn) -> tuple[str, str, str]:
    chat_id = 'chat-1'
    user_id = 'user-1'
    assistant_id = 'assistant-1'
    now = datetime.utcnow().isoformat()
    conn.execute(
        "INSERT INTO chats (id, title, archived, created_at, updated_at) VALUES (?, ?, 0, ?, ?)",
        (chat_id, 'Seed', now, now),
    )
    conn.execute(
        """
        INSERT INTO messages (id, chat_id, role, status, content, created_at, attachments)
        VALUES (?, ?, 'user', 'ok', ?, ?, ?)
        """,
        (user_id, chat_id, 'Hello', now, '[{"id":"file-1"}]'),
    )
    conn.execute(
        """
        INSERT INTO messages (id, chat_id, parent_id, role, status, content, created_at, params, request_id)
        VALUES (?, ?, ?, 'assistant', 'ok', 'Old reply', ?, '{"temperature": 0.2}', 'req-old')
        """,
        (assistant_id, chat_id, user_id, now),
    )
    conn.commit()
    return chat_id, user_id, assistant_id


def test_prepare_regen_creates_pending_message(conn):
    chat_id, user_id, assistant_id = _seed_chat(conn)

    result = message_svc.prepare_regen(
        conn,
        chat_id=chat_id,
        assistant_id=assistant_id,
        spec={'request_id': 'regen-1', 'params': {'tone': 'calm'}},
    )

    assert result['idempotent'] is False
    assert result['pending']['parent_id'] == user_id
    assert result['attachments'][0]['id'] == 'file-1'
    assert result['params']['tone'] == 'calm'
    # Old message should now be superseded in the database
    old_status = conn.execute(
        "SELECT status, superseded_by_id FROM messages WHERE id=?",
        (assistant_id,),
    ).fetchone()
    assert old_status['status'] == 'superseded'
    assert old_status['superseded_by_id'] == result['pending']['id']
    # Pending row must reference the original assistant message
    pending = conn.execute(
        "SELECT supersedes_id, request_id, params FROM messages WHERE id=?",
        (result['pending']['id'],),
    ).fetchone()
    assert pending['supersedes_id'] == assistant_id
    assert pending['request_id'] == 'regen-1'
    assert 'tone' in pending['params']


def test_prepare_regen_is_idempotent(conn):
    chat_id, _, assistant_id = _seed_chat(conn)
    first = message_svc.prepare_regen(conn, chat_id, assistant_id, {'request_id': 'regen-dup'})
    second = message_svc.prepare_regen(conn, chat_id, assistant_id, {'request_id': 'regen-dup'})
    assert second['idempotent'] is True
    assert second['pending']['id'] == first['pending']['id']
    count = conn.execute(
        "SELECT COUNT(*) AS c FROM messages WHERE chat_id=? AND role='assistant' AND supersedes_id IS NOT NULL",
        (chat_id,),
    ).fetchone()
    assert count['c'] == 1


def test_cancel_pending_message_marks_status(conn):
    chat_id, user_id, _ = _seed_chat(conn)
    conn.execute(
        """
        INSERT INTO messages (id, chat_id, parent_id, role, status, content, created_at, request_id)
        VALUES ('assistant-pending', ?, ?, 'assistant', 'pending', '', ?, 'regen-cancel')
        """,
        (chat_id, user_id, datetime.utcnow().isoformat()),
    )
    conn.commit()

    result = message_svc.cancel_pending_message(conn, chat_id, 'assistant-pending')
    assert result['updated'] is True
    status = conn.execute(
        "SELECT status FROM messages WHERE id=?",
        ('assistant-pending',),
    ).fetchone()
    assert status['status'] == 'cancelled'

    second = message_svc.cancel_pending_message(conn, chat_id, 'assistant-pending')
    assert second['updated'] is False
    assert second['status'] == 'cancelled'
