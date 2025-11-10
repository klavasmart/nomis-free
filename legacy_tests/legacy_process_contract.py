# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import pytest

httpx = pytest.importorskip("httpx")

pytestmark = pytest.mark.contract
WEB = "http://127.0.0.1:8090"


def test_process_contract():
    r = httpx.post(f"{WEB}/process", json={"text": "ping"}, timeout=10)
    r.raise_for_status()
    j = r.json()
    assert j["ok"] is True and j["final"] == "ping" and isinstance(
        j["text"], str)
    assert isinstance(j["session_id"], str)
    assert re.fullmatch(r"[0-9a-f-]{32,36}", j["session_id"])


def test_idempotent_flip():
    rid = f"rid-{int(time.time() * 1000)}"
    j1 = httpx.post(f"{WEB}/process", json={"text": "ping",
                    "request_id": rid}, timeout=10).json()
    j2 = httpx.post(f"{WEB}/process", json={"text": "ping",
                    "request_id": rid}, timeout=10).json()
    assert j1["idempotent"] is False and j2["idempotent"] is True
