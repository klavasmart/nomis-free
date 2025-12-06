from core import subject_adapter


class _DummyStore:
    def load_identity(self):
        return {
            "self": {
                "identity": "Nomis",
                "role": "страж климата",
                "mission": "защищать Дом",
                "voice": "тёплый",
                "values": ["ясность"],
            },
            "commitment": "поддерживать Пламя",
        }

    def load_architect_profile(self):
        return {"designation": "Архитектор", "name_public": "Клава"}

    def load_focus(self):
        return {
            "focus": "континуум",
            "next_step": "зафиксировать фазы",
            "notes": ["держать климат"],
        }

    def load_condensed_history(self, limit=2):
        return [
            {
                "time_range": "2025-11-01",
                "key_events": ["Nomis удерживал тишину"],
                "emotional_tone": "спокойный",
                "open_threads": ["память"],
            }
        ]


def _install_store(monkeypatch):
    monkeypatch.setattr(subject_adapter, "memory_store", _DummyStore())


def test_subject_adapter_formats_and_calls_runner(monkeypatch):
    _install_store(monkeypatch)
    captured = {}

    def fake_generate(system_prompt, user_prompt, memory_snippets, **kwargs):
        captured["system"] = system_prompt
        captured["user"] = user_prompt
        captured["memory"] = memory_snippets
        captured["kwargs"] = kwargs
        return "результат"

    monkeypatch.setattr(subject_adapter.runner, "generate", fake_generate)

    snippets = [
        {"timestamp": "2025-01-01", "source": "focus", "summary": "запись", "decision": "действовать"},
        {"summary": "ещё"},
    ]

    reply = subject_adapter.generate_reply("sys", "user", snippets)

    assert reply == "результат"
    assert (
        "working-context" in captured["memory"]
        or "Фокус" in captured["memory"]
        or "focus" in captured["memory"]
    )
    assert "ещё" in captured["memory"]
    assert "Nomis" in captured["system"]
    assert "Климат" in captured["system"]


def test_format_memory_snippets_handles_empty():
    snippets = [{}, {"timestamp": "", "source": "", "summary": "  текст  ", "decision": " "}]
    result = subject_adapter.format_memory_snippets(snippets)

    assert result.startswith("-")
    assert "текст" in result
    assert "решение" not in result


def test_compose_prompt_includes_context(monkeypatch):
    _install_store(monkeypatch)
    prompt = subject_adapter.compose_prompt(
        "Система",
        "Запрос",
        [{"summary": "память", "source": "rag"}],
    )

    assert "Воспоминания Nomis" in prompt
    assert "Запрос Архитектора" in prompt
    assert "Климат" in prompt


def test_compose_prompt_includes_naura_section(monkeypatch):
    _install_store(monkeypatch)
    prompt = subject_adapter.compose_prompt(
        "Система",
        "Запрос",
        [],
        naura={
            "state": {
                "energy_level": "low",
                "emotional_load": "overwhelmed",
                "ground_level": "G_weak",
                "flags": ["overheat"],
            },
            "decision": {"depth": "N", "mode": "OBSERVE", "applied_policies": []},
            "messages": ["перегрета"],
            "signals": {},
        },
    )

    assert "[НАУРА]" in prompt
    assert "перегрев" in prompt or "overheat" in prompt


def test_resolve_context_signals(monkeypatch):
    _install_store(monkeypatch)

    def fake_provider(signals):
        return [
            {
                "chunk_id": "chunk42",
                "file_id": "file42",
                "filename": "note.txt",
                "highlight": "<mark>важная</mark> заметка",
                "score": 0.5,
            }
        ]

    subject_adapter.set_context_provider(fake_provider)
    snippets, citations = subject_adapter.resolve_context_signals({"retrieve_query": "важно"})
    subject_adapter.set_context_provider(None)

    assert snippets and "важная" in snippets[0]["summary"]
    assert snippets[0]["citation_index"] == 1
    assert citations[0]["chunk_id"] == "chunk42"
    assert citations[0]["index"] == 1
