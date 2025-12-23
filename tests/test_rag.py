import pytest


@pytest.mark.parametrize("query,expected", [
    ("кот", "кот"),
    ("собака", "собака"),
])
def test_rag_retrieve_orders_by_bm25(engine, query, expected):
    engine.rag.add_file_with_chunks(
        "doc1.md",
        ["кот сидит на окне", "собака бежит по парку", "кот и собака вместе"],
    )
    results = engine.rag.retrieve(query, limit=3)
    assert results, "RAG retrieval returned nothing"
    assert expected in (results[0].get("highlight") or "").lower()


def test_subject_adapter_citations_shape(engine, handle):
    engine.rag.add_file_with_chunks(
        "CONTINUUM.md",
        ["континуум и якоря", "фазы резонанс и интеграция"],
    )
    events = list(engine.stream_turn(handle, "дай ссылку на континуум", rag_query="континуум"))
    done_events = [ev for ev in events if ev.get("event") == "done"]
    assert done_events, "No done event produced"
    data = done_events[0].get("data", {})
    citations = data.get("citations", [])
    if citations:
        c0 = citations[0]
        assert "idx" in c0 and "path" in c0
