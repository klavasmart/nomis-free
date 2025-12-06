import json
from pathlib import Path

from memory import store as memory_store
from self_audit import check_identity as self_audit


def test_self_audit_appends_continuum(tmp_path, monkeypatch):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    memory_store.configure_memory_root(tmp_path)
    memory_store.ensure_memory_files()

    result = self_audit.run()
    assert result.summary

    log_path = Path(tmp_path) / "memory" / "continuum_log.jsonl"
    assert log_path.exists()
    entries = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(entry.get("intent") == "self-audit" for entry in entries)
