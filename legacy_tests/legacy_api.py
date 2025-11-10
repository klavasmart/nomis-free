# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import time

import pytest

httpx = pytest.importorskip("httpx")

WEB = "http://127.0.0.1:8090"


def test_core_status():
    r = httpx.get(f"{WEB}/core/status", timeout=5)
    r.raise_for_status()
    j = r.json()
    assert j["ok"] is True and j["model"] and j["llm_url"]


def test_models_health():
    r = httpx.get(f"{WEB}/models/health", timeout=5)
    r.raise_for_status()
    j = r.json()
    assert j.get("ok", True) is True or (
        j.get("models", {}).get("object") == "list")


def test_process_and_memory():
    r = httpx.post(f"{WEB}/process", json={"text": "ping"}, timeout=20)
    r.raise_for_status()
    j = r.json()
    assert j["ok"] is True and isinstance(
        j["text"], str) and len(j["text"]) > 0
    assert j.get("session_id")
    r2 = httpx.get(f"{WEB}/memory/recent?n=5", timeout=5)
    r2.raise_for_status()
    roles = [x["role"] for x in r2.json()["items"]]
    assert "user" in roles and "assistant" in roles


def test_process_idempotent():
    rid = f"rid-{int(time.time() * 1000)}"
    payload = {"text": "ping", "request_id": rid}
    r1 = httpx.post(f"{WEB}/process", json=payload, timeout=20)
    r1.raise_for_status()
    first = r1.json()
    r2 = httpx.post(f"{WEB}/process", json=payload, timeout=20)
    r2.raise_for_status()
    second = r2.json()
    assert second.get("idempotent") is True
    assert first.get("session_id") == second.get("session_id")
    assert first.get("text") == second.get("text")


def test_process_sse():
    payload = {"text": "ping"}
    with httpx.stream("POST", f"{WEB}/process/sse", json=payload, timeout=20) as resp:
        resp.raise_for_status()
        data = "".join(resp.iter_text())
    assert "event: done" in data


def test_fts5_search():
    tag = f"RAGTEST-{int(time.time())}"
    httpx.post(f"{WEB}/process",
               json={"text": f"{tag}: проверка FTS5 поиска"}, timeout=20)
    r = httpx.get(f"{WEB}/memory/search", params={"q": tag, "k": 5}, timeout=5)
    r.raise_for_status()
    j = r.json()
    assert len(j["items"]) >= 1, j
