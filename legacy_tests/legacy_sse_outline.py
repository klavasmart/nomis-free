# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import time

import pytest

from core.response_scheduler import ResponseScheduler


class _DummyMemory:
    def search(self, q: str, top_k: int = 4):
        return []

    def recent(self, n: int):
        return []


@pytest.mark.contract
def test_heavy_timeout_falls_back_to_outline(monkeypatch):
    scheduler = ResponseScheduler(
        service_cfg={},
        thresholds={"heavy": {"timeout_ms": 100},
            "fallback": {"timeout_ms": 50}},
        memory=_DummyMemory(),
        persona={},
    )

    def slow_generate(*args, **kwargs):
        time.sleep((scheduler.heavy_outline_deadline_ms / 1000.0) + 0.1)
        return "too late"

    monkeypatch.setattr(scheduler.model, "generate", slow_generate)
    reply, meta = scheduler.heavy_with_meta("тест", {})
    assert meta.get("fallback") == "outline"
    assert "fallback" in meta
    assert "тест" in reply or reply
