from __future__ import annotations


def test_retrieve_fts_highlight(rag_retrieve_client) -> None:
    chat_id = "chat-rag"
    resp = rag_retrieve_client.get(f"/api/chats/{chat_id}/retrieve", params={"q": "Nomis"})

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert len(data) == 1
    row = data[0]
    assert row["chunk_id"] == "chunk-1"
    assert row["filename"] == "guide.txt"
    assert "Nomis" in row["highlight"]
