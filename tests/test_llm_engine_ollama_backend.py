import types

from llm_engine.ollama_backend import OllamaBackend


class _DummyResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):  # pragma: no cover - nothing to raise in tests
        return None

    def json(self):
        return self._payload


class _DummySession:
    def __init__(self, payload):
        self.payload = payload
        self.last_request = None

    def post(self, url, json=None, timeout=None):
        self.last_request = types.SimpleNamespace(url=url, json=json, timeout=timeout)
        return _DummyResponse(self.payload)


def test_ollama_backend_generates(monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    dummy_session = _DummySession({"response": "  привет  "})

    backend = OllamaBackend(session=dummy_session)
    result = backend.generate("ping")

    assert result == "привет"
    assert dummy_session.last_request is not None
    assert dummy_session.last_request.url.endswith("/api/generate")
    assert dummy_session.last_request.json["model"]
