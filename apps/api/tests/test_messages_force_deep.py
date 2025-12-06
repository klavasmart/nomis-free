from __future__ import annotations

from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.app.routers import messages as messages_router
from apps.api.app.services import conversation_bridge


def test_http_meta_propagates_naura_force_deep(monkeypatch, rag_test_db):
    conn = rag_test_db["connection"]
    chat_id = "chat-force"
    now = datetime.now(UTC).isoformat()
    conn.execute(
        """
        INSERT INTO chats (id, title, archived, created_at, updated_at)
        VALUES (?, ?, 0, ?, ?)
        """,
        (chat_id, "Force", now, now),
    )
    conn.commit()

    captured: dict[str, object] = {}

    def fake_process_sync_message(chat, text, *, params=None, meta=None):
        captured["params"] = params or {}
        captured["meta"] = meta or {}
        return {
            "text_for_architect": "ok",
            "finish_status": "ok",
            "extras": {},
        }

    monkeypatch.setattr(messages_router, "get_connection", rag_test_db["context_manager"])
    monkeypatch.setattr(conversation_bridge, "process_sync_message", fake_process_sync_message)

    app = FastAPI(lifespan=None)
    app.include_router(messages_router.router)
    client = TestClient(app)

    payload = {
        "content": "force",
        "meta": {"naura_mode": "deep", "naura_force_deep": True},
    }
    resp = client.post(f"/api/chats/{chat_id}/messages?sync=1", json=payload)
    assert resp.status_code == 200

    forwarded_meta = captured["meta"]
    assert forwarded_meta["naura_mode"] == "deep"
    assert forwarded_meta["naura_force_deep"] is True
