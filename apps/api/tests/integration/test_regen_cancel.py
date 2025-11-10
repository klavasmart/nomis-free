from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import requests

from apps.api.app.core.db import get_connection

SYNC_HEADERS = {'Accept': 'application/json', 'X-Force-Sync': '1'}


def _create_chat(base: str) -> str:
    resp = requests.post(base + '/api/chats', json={'title': 'regen'}, timeout=2)
    resp.raise_for_status()
    return resp.json()['id']


def _send_sync(base: str, chat_id: str, content: str = 'ping') -> dict:
    resp = requests.post(
        f"{base}/api/chats/{chat_id}/messages?sync=1",
        headers=SYNC_HEADERS,
        json={'content': content, 'params': {'engine': 'stub'}},
        timeout=3,
    )
    resp.raise_for_status()
    return resp.json()


def test_regen_supersedes_flow(live_api):
    base = live_api['base']
    chat_id = _create_chat(base)

    first = _send_sync(base, chat_id, 'Hello agent')
    regen = requests.post(
        f"{base}/api/chats/{chat_id}/messages/{first['id']}/regen?sync=1",
        headers=SYNC_HEADERS,
        json={'params': {'engine': 'stub'}},
        timeout=3,
    )
    regen.raise_for_status()
    regen_msg = regen.json()
    assert regen_msg['supersedes_id'] == first['id']

    history = requests.get(f"{base}/api/chats/{chat_id}/messages", timeout=2)
    history.raise_for_status()
    assistants = [msg for msg in history.json() if msg['role'] == 'assistant']
    assert assistants[-2]['status'] == 'superseded'
    assert assistants[-1]['id'] == regen_msg['id']


def test_cancel_pending_message(live_api):
    base = live_api['base']
    chat_id = _create_chat(base)
    user_id = str(uuid4())
    assistant_id = str(uuid4())
    request_id = f"req_{uuid4().hex}"
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO messages (id, chat_id, parent_id, role, status, content, created_at, attachments)
            VALUES (?, ?, NULL, 'user', 'ok', ?, ?, '[]')
            """,
            (user_id, chat_id, 'cancel please', now),
        )
        conn.execute(
            """
            INSERT INTO messages (
                id, chat_id, parent_id, role, status, content, created_at,
                attachments, request_id
            ) VALUES (?, ?, ?, 'assistant', 'pending', '', ?, '[]', ?)
            """,
            (assistant_id, chat_id, user_id, now, request_id),
        )
        conn.commit()

    resp = requests.post(
        f"{base}/api/chats/{chat_id}/messages/{assistant_id}/cancel",
        timeout=2,
    )
    resp.raise_for_status()
    body = resp.json()
    assert body['ok'] is True
    assert body['message_id'] == assistant_id

    with get_connection() as conn:
        row = conn.execute(
            "SELECT status FROM messages WHERE id=?",
            (assistant_id,),
        ).fetchone()
        assert row['status'] == 'cancelled'
