import json

import pytest

from memory import store


@pytest.fixture()
def temp_memory_root(tmp_path):
    original_root = store.MEMORY_ROOT
    store.configure_memory_root(tmp_path)
    try:
        yield tmp_path
    finally:
        store.configure_memory_root(original_root)


def test_self_audit_roundtrip(temp_memory_root):
    assert store.load_self_audit_last() is None
    store.save_self_audit_last("status ok")
    assert store.load_self_audit_last() == "status ok"


def test_focus_roundtrip(temp_memory_root):
    payload = {"focus": "тест", "next_step": "перерыв", "notes": ["a", "b"]}
    store.save_focus(payload)
    loaded = store.load_focus()
    assert loaded.get("focus") == "тест"
    assert "notes" in loaded


def test_append_continuum_event_writes_jsonl(temp_memory_root):
    store.append_continuum_event(
        source="Nomis",
        intent="test",
        summary="проверка",
    )
    content = store.CONTINUUM_PATH.read_text(encoding="utf-8").strip()
    assert content
    entry = json.loads(content)
    assert entry["intent"] == "test"
