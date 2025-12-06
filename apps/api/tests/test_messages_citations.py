from __future__ import annotations

from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.app.routers import messages as messages_router
from apps.api.app.services import conversation_bridge


def test_sync_message_persists_citations(rag_test_db, monkeypatch):
    conn = rag_test_db["connection"]
    chat_id = "chat-rag"
    now = datetime.now(UTC).isoformat()

    conn.execute(
        """
        INSERT INTO chats (id, title, archived, created_at, updated_at)
        VALUES (?, ?, 0, ?, ?)
        """,
        (chat_id, "Test", now, now),
    )
    conn.commit()

    monkeypatch.setattr(messages_router, "get_connection", rag_test_db["context_manager"])

    def fake_process_sync_message(chat, text, *, params=None, meta=None):  # pragma: no cover
        return {
            "text_for_architect": "Ответ [1]",
            "finish_status": "ok",
            "extras": {
                "citations": [
                    {
                        "index": 1,
                        "chunk_id": "chunk-1",
                        "file_id": "file-1",
                        "filename": "guide.txt",
                        "score": 0.0,
                    }
                ]
            },
        }

    monkeypatch.setattr(
        conversation_bridge,
        "process_sync_message",
        fake_process_sync_message,
    )

    app = FastAPI(lifespan=None)
    app.include_router(messages_router.router)
    client = TestClient(app)

    resp = client.post(
        f"/api/chats/{chat_id}/messages?sync=1",
        json={"content": "ping", "params": {"engine": "nomis"}},
    )

    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["role"] == "assistant"
    metadata = payload.get("metadata") or {}
    citations = metadata.get("citations") or []
    assert len(citations) == 1
    assert citations[0]["chunk_id"] == "chunk-1"
    assert citations[0]["index"] == 1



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

    def fake_process_sync_message(chat, text, *, params=None, meta=None):  # pragma: no cover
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
