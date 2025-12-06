import asyncio
import types

import pytest

from llm_engine.http_backend import HTTPBackend


class _DummyAsyncStream:
    def __init__(self, lines, status=200):
        self._lines = lines
        self.status_code = status

    async def __aenter__(self):  # pragma: no cover - trivial
        return self

    async def __aexit__(self, exc_type, exc, tb):  # pragma: no cover
        return False

    def raise_for_status(self):  # pragma: no cover - no-op
        return None

    async def aiter_lines(self):
        for line in self._lines:
            yield line


class _DummyAsyncClient:
    def __init__(self, lines):
        self._lines = lines
        self.last_request = None
        self.closed = False

    async def __aenter__(self):  # pragma: no cover
        return self

    async def __aexit__(self, exc_type, exc, tb):  # pragma: no cover
        self.closed = True
        return False

    def stream(self, method, url, json=None, headers=None):
        self.last_request = types.SimpleNamespace(method=method, url=url, json=json, headers=headers)
        return _DummyAsyncStream(self._lines)


class _DummyResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):  # pragma: no cover
        return None

    def json(self):
        return self._payload


class _DummyClient:
    def __init__(self, payload):
        self.payload = payload
        self.last_request = None

    def post(self, url, json=None, timeout=None):
        self.last_request = types.SimpleNamespace(url=url, json=json, timeout=timeout)
        return _DummyResponse(self.payload)


def test_http_backend_generates(monkeypatch):
    monkeypatch.setenv("LLM_URL", "http://127.0.0.1:9999/v1")
    monkeypatch.setenv("NOMIS_MODEL", "nomis-test")
    dummy_client = _DummyClient({"choices": [{"message": {"content": "  ответ  "}}]})

    backend = HTTPBackend(client=dummy_client)
    result = backend.generate("system\nЗапрос Архитектора: Привет\nСохраняй тепло")

    assert result == "ответ"
    assert dummy_client.last_request.url.endswith("/chat/completions")
    assert dummy_client.last_request.json["model"] == "nomis-test"
    assert dummy_client.last_request.timeout == pytest.approx(30.0)


def test_http_backend_raises_on_empty(monkeypatch):
    monkeypatch.setenv("LLM_URL", "http://127.0.0.1:9999/v1")
    dummy_client = _DummyClient({"choices": [{"message": {"content": "   "}}]})

    backend = HTTPBackend(client=dummy_client)
    with pytest.raises(RuntimeError):
        backend.generate("Запрос Архитектора: test")


def test_http_backend_streams(monkeypatch):
    lines = [
        'data: {"choices":[{"delta":{"content":"foo"}}]}',
        'data: {"choices":[{"delta":{"content":"bar"}}]}',
        'data: [DONE]'
    ]

    async_client = _DummyAsyncClient(lines)

    def factory(timeout):  # pragma: no cover - trivial
        return async_client

    backend = HTTPBackend(async_client_factory=factory)
    payload = {
        "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "hi"},
        ],
        "temperature": 0.5,
    }

    async def _collect():
        results = []
        async for event in backend.stream_payload(payload, timeout=1.0):
            results.append(event)
        return results

    seen = asyncio.run(_collect())

    assert seen == [
        {"type": "delta", "delta": "foo"},
        {"type": "delta", "delta": "bar"},
        {"type": "done"},
    ]
