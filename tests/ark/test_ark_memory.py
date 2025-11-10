import importlib


def _reload_with_paths(monkeypatch, tmp_path):
    jsonl = tmp_path / "ark_sessions.jsonl"
    sqlite = tmp_path / "ark_sessions.sqlite"
    monkeypatch.setenv("ARK_MEMORY_JSONL", str(jsonl))
    monkeypatch.setenv("ARK_MEMORY_SQLITE", str(sqlite))

    import memory.ark_memory as ark_memory_module

    ark_memory = importlib.reload(ark_memory_module)

    import core.agent_loop as agent_loop_module

    agent_loop = importlib.reload(agent_loop_module)

    return ark_memory, agent_loop


def test_record_and_recall(monkeypatch, tmp_path):
    ark_memory, _ = _reload_with_paths(monkeypatch, tmp_path)

    plan = {"plan": "analyse utils", "ops": [
        {"tool": "fs_read", "path": "utils/math.py"}]}
    steps = [{"tool": "fs_read", "result": {
        "path": "utils/math.py", "text": "# sample"}}]
    rec = ark_memory.record_session(
        "Inspect utils", plan, steps, "Captured utils overview", tags=["analysis"]
    )

    assert rec["ok"] is True

    hits = ark_memory.recall("utils")
    assert hits["hits"], "expected recall to return at least one hit"
    assert hits["hits"][0]["final"] == "Captured utils overview"

    recent = ark_memory.recent(1)
    assert recent["items"], "expected recent sessions"
    assert recent["items"][0]["plan"]["plan"] == "analyse utils"


def test_ark_agent_fallback(monkeypatch, tmp_path):
    ark_memory, agent_loop = _reload_with_paths(monkeypatch, tmp_path)

    def fake_chat(self, messages, **kwargs):  # noqa: ANN001
        return "not-a-json"

    monkeypatch.setattr(agent_loop.ModelAdapter, "chat",
                        fake_chat, raising=False)

    agent = agent_loop.ArkAgent()
    result = agent.run("list repo")

    assert result["ok"] is True
    assert result["plan"]["plan"] == "Локальный fallback план"

    stored = ark_memory.recent(1)["items"]
    assert stored, "expected session to be stored"
    assert stored[0]["final"]
