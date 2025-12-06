import json
import os
from pathlib import Path

from service import chat_api


def test_session_start_and_exit(tmp_path, monkeypatch):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))

    result = chat_api.start_session()
    assert "session_id" in result
    assert "reply" in result

    session_id = result["session_id"]
    reply = result["reply"]

    assert set(reply.keys()) >= {
        "type",
        "text_for_architect",
        "voice_text",
        "voice_privacy",
        "continuum_logged",
        "debug_mode",
        "extras",
    }
    assert reply["type"] in {"reply", "status", "memory_view"}

    end_reply = chat_api.end_session(session_id)
    assert end_reply["type"] == "exit"
    assert end_reply["voice_privacy"] is True
    assert end_reply["continuum_logged"] is False

    session_file = Path(
        os.environ["NOMIC_MEMORY_DIR"]) / "memory" / "session_active.txt"
    assert session_file.exists()
    content = session_file.read_text(encoding="utf-8")
    assert "session_start" in content
    assert "session_end" in content


def test_send_message_logs_continuum(tmp_path, monkeypatch):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    monkeypatch.setenv("MODE", "embedded")

    session = chat_api.start_session()
    session_id = session["session_id"]

    chat_api.send_message(session_id, "привет Nomis")
    chat_api.end_session(session_id)

    log_path = Path(os.environ["NOMIC_MEMORY_DIR"]) / "memory" / "continuum_log.jsonl"
    assert log_path.exists()
    entries = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    dialogue_entries = [entry for entry in entries if entry.get("intent") == "dialogue"]
    assert dialogue_entries
    assert any("привет" in entry.get("summary", "") for entry in dialogue_entries)
    nomis_dialogue = [entry for entry in dialogue_entries if entry.get("source") == "Nomis"]
    assert nomis_dialogue
    assert all("confidence" in entry for entry in nomis_dialogue)
    prediction_entries = [
        entry for entry in entries if entry.get("intent") == "intent-prediction"
    ]
    assert prediction_entries
    assert all(
        "expected_intent" in entry and "actual_intent" in entry and "prediction_error" in entry
        for entry in prediction_entries
    )
