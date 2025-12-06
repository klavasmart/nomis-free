import json
import os
import tempfile
from pathlib import Path
from typing import Any

TEMP_MEMORY_ROOT = Path(tempfile.mkdtemp(prefix="nomis-memory-root-"))
os.environ.setdefault("NOMIC_MEMORY_DIR", str(TEMP_MEMORY_ROOT))

from llm_engine import runner as llm_runner
from service import backend_policy, chat_api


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

    def fake_evaluate(*, session, user_message, extras=None):
        payload = {
            "state": {
                "energy_level": "low",
                "emotional_load": "overwhelmed",
                "ground_level": "G_weak",
                "flags": [],
            },
            "decision": {"depth": "E", "mode": "SWITOK", "applied_policies": []},
            "messages": ["перегрета"],
            "signals": {},
            "flags": [],
        }
        session["naura_state"] = payload["state"]
        session["naura_last_depth"] = "E"
        session["naura_last_mode"] = "SWITOK"
        session["pending_payload"] = payload
        return payload

    monkeypatch.setattr(chat_api, "evaluate_naura", fake_evaluate)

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
    assert any(entry.get("naura") for entry in dialogue_entries)

    architect_entries = [
        entry for entry in dialogue_entries if str(entry.get("source", "")).startswith("Архитектор")
    ]
    assert architect_entries
    assert any(entry.get("meta", {}).get("channel") == "cli" for entry in architect_entries)

    nomis_entry = nomis_dialogue[-1]
    meta_block = nomis_entry.get("meta") or {}
    assert meta_block.get("channel") == "cli"
    route_block = meta_block.get("route")
    assert route_block
    assert set(route_block.keys()) >= {"layer", "tags", "archetype_bias"}
    assert isinstance(route_block.get("archetype_bias"), dict)
    assert route_block.get("backend_profile") == "deep"


def test_naura_backend_policy_overrides_runner(monkeypatch, tmp_path):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    monkeypatch.setenv("MODE", "embedded")

    def fake_evaluate(*, session, user_message, extras=None):
        payload = {
            "state": {
                "energy_level": "steady",
                "emotional_load": "focused",
                "ground_level": "G_strong",
                "flags": [],
            },
            "decision": {"depth": "E", "mode": "deep", "applied_policies": []},
            "messages": [],
            "signals": {},
            "flags": [],
        }
        session["naura_state"] = payload["state"]
        session["naura_last_depth"] = "E"
        session["naura_last_mode"] = "deep"
        session["pending_payload"] = payload
        return payload

    monkeypatch.setattr(chat_api, "evaluate_naura", fake_evaluate)

    captured = {"backend": None}

    def fake_generate(system_prompt, user_prompt, memory_snippets, **kwargs):
        captured["backend"] = kwargs.get("backend")
        return "stub-response"

    monkeypatch.setattr(llm_runner, "generate", fake_generate)
    monkeypatch.setattr(backend_policy, "select_backend_for_naura", lambda mode, depth: "custom-backend")
    monkeypatch.setattr(llm_runner, "current_backend_label", lambda: captured.get("backend"))
    monkeypatch.setattr(llm_runner, "current_backend_path", lambda: "tests.backend")

    session = chat_api.start_session()
    reply = chat_api.send_message(session["session_id"], "привет Nomis")

    assert captured["backend"] == "custom-backend"
    assert reply["extras"]["backend"] == "custom-backend"
    assert reply["extras"]["route"].get("backend_label") == "custom-backend"

    chat_api.end_session(session["session_id"])


def test_anti_idol_policy_logged(monkeypatch, tmp_path):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    monkeypatch.setenv("MODE", "embedded")

    session = chat_api.start_session()
    reply = chat_api.send_message(
        session["session_id"],
        "Ты единственный, кто меня понимает, без тебя я не справлюсь",
    )

    policy_block = reply["extras"].get("policy", {}).get("anti_idol")
    assert policy_block and policy_block["triggered"] is True
    assert policy_block["reasons"]

    chat_api.end_session(session["session_id"])

    log_path = Path(os.environ["NOMIC_MEMORY_DIR"]) / "memory" / "continuum_log.jsonl"
    assert log_path.exists()
    entries = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    nomis_entries = [entry for entry in entries if entry.get("source") == "Nomis"]
    assert nomis_entries
    policy_blocks = [
        (entry.get("meta") or {}).get("policy") or {}
        for entry in nomis_entries
    ]
    assert any(block.get("anti_idol_trigger") for block in policy_blocks)
    assert any(block.get("anti_idol_reasons") for block in policy_blocks)


def test_force_deep_backend_override(monkeypatch, tmp_path):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    monkeypatch.setenv("MODE", "embedded")
    monkeypatch.setenv("NAURA_ALLOW_FORCE_DEEP_FOR_DEV", "1")

    captured: dict[str, Any] = {"backend": None, "profile": None}

    def fake_generate(system_prompt, user_prompt, memory_snippets, **kwargs):
        captured["backend"] = kwargs.get("backend")
        captured["profile"] = kwargs.get("backend_profile")
        return "forced-deep"

    monkeypatch.setattr(llm_runner, "generate", fake_generate)
    monkeypatch.setattr(llm_runner, "current_backend_label", lambda: captured.get("backend") or "stub")
    monkeypatch.setattr(llm_runner, "current_backend_path", lambda: "tests.backend")

    session = chat_api.start_session()
    reply = chat_api.send_message(
        session["session_id"],
        "Нужно максимально глубокое включение",
        meta={"naura_mode": "deep", "naura_force_deep": True},
    )

    assert captured["backend"] == "ollama"
    extras = reply["extras"]
    backend_info = extras.get("llm_backend") or {}
    assert backend_info.get("label") == "ollama"
    assert extras.get("route", {}).get("backend") == "ollama"
    assert extras.get("policy_guard", {}).get("naura_force_deep") is True
    assert extras.get("policy", {}).get("naura_force_deep") is True

    naura_decision = (extras.get("naura") or {}).get("decision") or {}
    assert naura_decision.get("forced_by_meta") is True
    assert naura_decision.get("force_requested") is True

    chat_api.end_session(session["session_id"])

    log_path = Path(os.environ["NOMIC_MEMORY_DIR"]) / "memory" / "continuum_log.jsonl"
    entries = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    nomis_entries = [
        entry
        for entry in entries
        if entry.get("source") == "Nomis" and entry.get("intent") == "dialogue"
    ]
    assert nomis_entries
    last_entry = nomis_entries[-1]
    route_meta = (last_entry.get("meta") or {}).get("route") or {}
    assert route_meta.get("backend") == "ollama"
    policy_meta = (last_entry.get("meta") or {}).get("policy") or {}
    assert policy_meta.get("naura_force_deep") is True
    naura_meta = (last_entry.get("naura") or {})
    decision_meta = naura_meta.get("decision") or {}
    assert decision_meta.get("forced_by_meta") is True
