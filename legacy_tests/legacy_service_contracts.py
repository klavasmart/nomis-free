# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import pytest

httpx = pytest.importorskip("httpx")

pytestmark = pytest.mark.contract


def test_models_health(web):
    r = httpx.get(f"{web}/models/health", timeout=5)
    r.raise_for_status()
    j = r.json()
    assert j["ok"] is True


def test_core_status(web):
    r = httpx.get(f"{web}/core/status", timeout=5)
    r.raise_for_status()
    j = r.json()
    assert j["ok"] is True
    assert j.get("model")
    assert j.get("llm_url")


def test_ready(web):
    r = httpx.get(f"{web}/ready", timeout=5)
    r.raise_for_status()
    j = r.json()
    assert j["ok"] is True
    assert "degraded" in j
    assert "basics" in j
    assert "checks" in j
    assert "jsonl_rw" in j["checks"]
    metrics = httpx.get(f"{web}/metrics", timeout=5)
    metrics.raise_for_status()
    lines = [line for line in metrics.text.splitlines(
    ) if line.startswith("nomis_ready_degraded")]
    assert lines, "nomis_ready_degraded gauge not exposed"


def test_ark_chat_endpoint(web):
    payload = {"text": "привет, просто проверяю доступ"}
    r = httpx.post(f"{web}/ark/chat", json=payload, timeout=15)
    r.raise_for_status()
    j = r.json()
    assert j.get("ok") is True
    assert "final" in j
