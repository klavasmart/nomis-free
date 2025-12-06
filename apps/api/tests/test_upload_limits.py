import io

import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

from apps.api.app.core.config import settings
from apps.api.app.middlewares import rate_limit as rl
from apps.api.app.middlewares.rate_limit import RateLimitMiddleware, reset_rate_limits
from apps.api.app.middlewares.security import SecurityHeadersMiddleware
from apps.api.app.routers import files as files_router


def make_upload(name: str, data: bytes, content_type: str = 'application/octet-stream'):
    from fastapi import UploadFile
    from starlette.datastructures import Headers

    upload = UploadFile(filename=name, file=io.BytesIO(data))
    upload.headers = Headers({'content-type': content_type})
    return upload


def test_upload_too_large(monkeypatch):
    big = b'0' * (settings.max_upload_bytes + 1)
    upload = make_upload('big.bin', big)
    with pytest.raises(Exception) as exc:
        files_router._read_upload(upload)
    assert 'too large' in str(exc.value)


def test_upload_bad_mime(monkeypatch):
    monkeypatch.setattr(files_router, 'magic', None)
    upload = make_upload('file.exe', b'data', 'application/x-msdownload')
    with pytest.raises(Exception) as exc:
        files_router._read_upload(upload)
    assert 'Unsupported file type' in str(exc.value)


def _build_app():
    app = FastAPI()

    @app.get('/ping')
    def ping():
        return {'ok': True}

    @app.get('/stream')
    def stream():
        return PlainTextResponse('ok', media_type='text/event-stream')

    @app.get('/api/health/ready')
    def ready():
        return {'ok': True}

    @app.get('/api/nomis/house')
    def house():
        return {'mode': 'fast'}

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware)
    return app


def test_rate_limit_rpm(monkeypatch):
    reset_rate_limits()
    monkeypatch.setattr(settings, 'rate_limit_per_min', 3)
    monkeypatch.setattr(settings, 'rate_limit_enabled', True)
    app = _build_app()
    client = TestClient(app)
    for _ in range(3):
        assert client.get('/ping').status_code == 200
    resp = client.get('/ping')
    assert resp.status_code == 429


def test_rate_limit_sse(monkeypatch):
    reset_rate_limits()
    monkeypatch.setattr(settings, 'rate_limit_sse_rph', 2)
    monkeypatch.setattr(settings, 'max_sse_per_ip', 1)
    monkeypatch.setattr(settings, 'rate_limit_enabled', True)
    app = _build_app()
    client = TestClient(app)
    headers = {'Accept': 'text/event-stream'}
    assert client.get('/stream', headers=headers).status_code == 200
    assert client.get('/stream', headers=headers).status_code == 200
    resp = client.get('/stream', headers=headers)
    assert resp.status_code == 429


def test_rate_limit_disabled(monkeypatch):
    reset_rate_limits()
    monkeypatch.setattr(settings, 'rate_limit_per_min', 1)
    monkeypatch.setattr(settings, 'rate_limit_enabled', False)
    app = _build_app()
    client = TestClient(app)
    for _ in range(5):
        assert client.get('/ping').status_code == 200


def test_health_endpoints_whitelisted(monkeypatch):
    reset_rate_limits()
    monkeypatch.setattr(settings, 'rate_limit_per_min', 1)
    monkeypatch.setattr(settings, 'rate_limit_enabled', True)
    app = _build_app()
    client = TestClient(app)
    for _ in range(5):
        assert client.get('/api/health/ready').status_code == 200
        assert client.get('/api/nomis/house').status_code == 200
    # regular endpoints still enforce limit
    assert client.get('/ping').status_code == 200
    assert client.get('/ping').status_code == 429
