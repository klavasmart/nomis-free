import json

from service import chat_api


def test_memory_view_and_fuzzy(tmp_path, monkeypatch):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))

    mem_dir = tmp_path / "memory"
    mem_dir.mkdir()

    (mem_dir / "working_context.json").write_text(
        json.dumps(
            {
                "focus": "проверить напоминания",
                "next_step": "сохранять курс и поддерживать архитектора",
                "notes": ["держать курс", "быть бережным"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    (mem_dir / "persona_memory.json").write_text(
        json.dumps(
            {
                "self": {
                    "identity": "Nomis, постоянный персональный интеллект Архитектора",
                    "values": [
                        "уважение",
                        "бережность",
                        "инициатива без самоуправства",
                    ],
                    "style": "тёплый партнёрский тон",
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    start = chat_api.start_session()
    session_id = start["session_id"]

    ans1 = chat_api.send_message(session_id, "memory/working_context.json")
    assert ans1["type"] == "memory_view"
    assert ans1["continuum_logged"] is True
    assert ans1["voice_privacy"] is False
    assert "фокус" in ans1["text_for_architect"].lower()

    ans2 = chat_api.send_message(session_id, "memory/working_context.jso")
    assert ans2["type"] == "memory_view"
    assert ans2["extras"].get(
        "requested_memory") == "memory/working_context.json"

    dbg_on = chat_api.send_message(session_id, ":debug on")
    assert dbg_on["type"] == "reply"
    assert dbg_on["debug_mode"] is True
    assert dbg_on["continuum_logged"] is False

    dbg_ans = chat_api.send_message(session_id, "привет")
    assert dbg_ans["debug_mode"] is True
    assert len(dbg_ans["text_for_architect"]) > 20

    dbg_off = chat_api.send_message(session_id, ":debug off")
    assert dbg_off["debug_mode"] is False
