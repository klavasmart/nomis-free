# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import pytest

httpx = pytest.importorskip("httpx")

pytestmark = pytest.mark.contract


def test_process_fast(web):
    r = httpx.post(f"{web}/process", json={"text": "ping"}, timeout=20)
    r.raise_for_status()
    j = r.json()
    assert j["ok"] is True
    assert isinstance(j.get("text", ""), str) and len(j["text"]) > 0


@pytest.mark.parametrize("payload", [{"text": "ping"}])
def test_process_sse_if_available(web, payload):
    # Optional: if SSE isn’t implemented, return 404 and we’ll skip.
    try:
        with httpx.stream("POST", f"{web}/process/sse", json=payload, timeout=20) as s:
            if s.status_code == 404:
                pytest.skip("SSE endpoint not available")
            s.raise_for_status()
            seen_data = False
            for chunk in s.iter_lines():
                if not chunk:
                    continue
                line = chunk.decode() if isinstance(chunk, bytes) else chunk
                if line.startswith("data:"):
                    seen_data = True
                    break
            assert seen_data
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            pytest.skip("SSE endpoint not available")
        raise
