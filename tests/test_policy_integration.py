import pytest

from core import policy
from memory import store as memory_store

conversation_engine = pytest.importorskip(
    "service.conversation_engine",
    reason="Conversation engine module is required",
    allow_module_level=True,
)



def test_conversation_engine_respects_policy(monkeypatch, tmp_path):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    memory_store.configure_memory_root(tmp_path)

    decision = policy.PolicyDecision(level="boundary", reason="Нужно сделать паузу", signals={})
    monkeypatch.setattr(policy, "evaluate_policy", lambda signals: decision)

    handle, _ = conversation_engine.start_conversation(channel="cli")
    try:
        reply = conversation_engine.handle_message(handle, "проверка политики", channel="cli")
        assert reply["type"] == "boundary"
        assert reply["extras"]["policy_guard"]["level"] == "boundary"
    finally:
        conversation_engine.end_conversation(handle, channel="cli")
