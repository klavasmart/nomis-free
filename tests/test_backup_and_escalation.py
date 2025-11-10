import json

from service import chat_api


def test_backup_and_escalation(tmp_path, monkeypatch):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))

    mem_dir = tmp_path / "memory"
    mem_dir.mkdir()

    (mem_dir / "persona_memory.json").write_text(
        json.dumps(
            {
                "self": {
                    "identity": "Nomis",
                    "values": [],
                    "style": "тёплый",
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (mem_dir / "architect_profile.json").write_text(
        json.dumps(
            {
                "designation": "Архитектор",
                "name_public": "Клава",
                "protocol_of_address": ["Архитектор Клава", "Клава"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (mem_dir / "working_context.json").write_text(
        json.dumps(
            {
                "focus": "задачи",
                "next_step": "поддержка",
                "notes": ["быть рядом"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (mem_dir / "self_audit_last.txt").write_text(
        "соответствие голосу подтверждено",
        encoding="utf-8",
    )
    (mem_dir / "todos.json").write_text(
        json.dumps({"tasks": []}, ensure_ascii=False),
        encoding="utf-8",
    )

    start = chat_api.start_session()
    session_id = start["session_id"]

    ans_backup = chat_api.send_message(session_id, ":backup")
    assert ans_backup["type"] == "backup"
    assert ans_backup["continuum_logged"] is False
    assert ans_backup["voice_privacy"] is True
    assert "backup_file_name" in ans_backup["extras"]

    manifest_path = mem_dir / "backup_manifest.json"
    assert manifest_path.exists()
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert isinstance(manifest_data, list)
    assert any("archive_name" in entry for entry in manifest_data)

    ans_escalate = chat_api.send_message(session_id, ":edit_architect_profile")
    assert ans_escalate["type"] == "escalation"
    assert ans_escalate["continuum_logged"] is True
    assert ans_escalate["voice_privacy"] is True
    assert ans_escalate["extras"].get(
        "escalation_action") == "architect_profile"
