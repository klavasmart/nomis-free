from apps.api.app.services import llm


def test_build_payload_uses_subject_adapter(monkeypatch):
    captured = {}

    def fake_compose(system_prompt, user_prompt, memory_snippets, *, naura=None):
        captured["system"] = system_prompt
        captured["user"] = user_prompt
        captured["memory"] = list(memory_snippets)
        return "SYS\nЗапрос Архитектора: hi\nСохраняй тепло"

    monkeypatch.setattr(llm.subject_adapter, "compose_prompt", fake_compose)

    payload = llm._build_payload(
        "Привет",
        {"system": "Пламя"},
        context_hits=[{"filename": "file.txt", "highlight": "важное"}],
    )

    assert captured["system"] == "Пламя"
    assert captured["user"] == "Привет"
    assert captured["memory"][0]["source"] == "file.txt"
    assert captured["memory"][0]["summary"] == "важное"
    assert payload["messages"]
