import json
import os
from pathlib import Path

from naura.rituals import (
    annotate_checkin_status,
    consume_entry_ritual,
    entry_questions_payload,
    generate_exit_actions,
)


def test_consume_entry_ritual_extracts_signals():
    meta = {"entry_check_pending": True}
    payload = "спала 3 часа назад, ела 2 часа назад, сил 4 из 10"
    signals = consume_entry_ritual(meta, payload)
    assert signals["last_sleep_hours"] == 3
    assert signals["last_meal_hours"] == 2
    assert signals["self_energy_0_10"] == 4
    assert meta["entry_check_pending"] is False
    extras = {}
    annotate_checkin_status(meta, extras)
    assert extras["naura_checkin"]["pending"] is False
    payload = entry_questions_payload()
    assert payload["required"] is True
    assert payload["pending"] is True


def test_generate_exit_actions_respects_flags():
    state = {
        "flags": ["overheat", "crisis"],
        "energy_level": "low",
        "emotional_load": "overwhelmed",
    }
    actions = generate_exit_actions(state, limit=4)
    assert any(action["id"] == "micro-break" for action in actions)
    assert any(action["id"] == "grounding" for action in actions)


def _prepare_memory_env(tmp_path, monkeypatch):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    monkeypatch.setenv("MODE", "embedded")


def test_naura_checkin_pending_flag(tmp_path, monkeypatch):
    _prepare_memory_env(tmp_path, monkeypatch)

    from service import chat_api

    result = chat_api.start_session()
    extras = result["reply"].get("extras", {})
    assert extras["naura_checkin"]["pending"] is True

    chat_api.end_session(result["session_id"])


def test_naura_exit_actions_and_continuum_event(tmp_path, monkeypatch):
    _prepare_memory_env(tmp_path, monkeypatch)

    from service import chat_api

    session = chat_api.start_session()
    session_id = session["session_id"]

    reply = chat_api.end_session(session_id)
    exit_actions = reply.get("extras", {}).get("naura_exit_actions")
    assert isinstance(exit_actions, list) and exit_actions

    log_path = Path(os.environ["NOMIC_MEMORY_DIR"]) / "memory" / "continuum_log.jsonl"
    assert log_path.exists()
    entries = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(entry.get("intent") == "naura-exit" for entry in entries)
