import json

from fastapi.testclient import TestClient
import sqlalchemy as sa

from apps.api.app.main import app
from apps.api.app.db.models.continuum import PatternPatch
from apps.api.app.db.session import get_session
from apps.api.app.core.db import get_connection

client = TestClient(app)


def test_sync_message_includes_pattern_patch():
    with get_session() as session:
        session.execute(sa.delete(PatternPatch))
        session.add(
            PatternPatch(
                auto_thought="я застрял",
                patch_thought="есть варианты",
                micro_action="сделать вдох",
            )
        )

    chat_resp = client.post("/api/chats", json={"title": "Patch chat"})
    chat_resp.raise_for_status()
    chat_id = chat_resp.json()["id"]

    resp = client.post(
        f"/api/chats/{chat_id}/messages?sync=1",
        json={"content": "Расскажи, что делать дальше", "params": {"engine": "stub"}},
    )
    resp.raise_for_status()
    assistant_id = resp.json()["id"]

    with get_connection() as conn:
        row = conn.execute(
            "SELECT metadata FROM messages WHERE id=?",
            (assistant_id,),
        ).fetchone()

    assert row and row["metadata"], "metadata missing for assistant message"
    metadata = json.loads(row["metadata"])
    patch = metadata.get("nomis_extras", {}).get("mind_loop", {}).get("patch", {})
    assert patch.get("micro_action") == "сделать вдох"
