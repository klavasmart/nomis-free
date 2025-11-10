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
