from core import subject_adapter
from core.brain import NomisBrain


def test_brain_returns_context_extras(tmp_path, monkeypatch):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))

    brain = NomisBrain()

    def fake_resolve(signals):  # pragma: no cover
        assert signals.get("retrieve_query") == "напомни"
        return (
            [{"source": "rag", "summary": "цитата", "citation_index": 1}],
            [{"chunk_id": "chunk-1", "file_id": "file-1", "index": 1}],
        )

    def fake_generate(system_prompt, user_prompt, memory_snippets, naura=None):  # pragma: no cover
        assert "цитата" in str(memory_snippets)
        return "ответ"

    monkeypatch.setattr(subject_adapter, "resolve_context_signals", fake_resolve)
    monkeypatch.setattr(subject_adapter, "generate_reply", fake_generate)

    result = brain.think("привет", meta={"context": {"retrieve_query": "напомни"}})
    context = result["context"]
    assert context["citations"][0]["chunk_id"] == "chunk-1"
    assert context["retrieve_query"] == "напомни"
    assert context["sources"]["files"] >= 1
