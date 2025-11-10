from __future__ import annotations

import os

import pytest

os.environ.setdefault('MODE', 'embedded')
os.environ.setdefault('APP_ENABLE_OBS_MW', '0')

from apps.api.app.services import browse  # noqa: E402
from apps.api.app.services import metrics  # noqa: E402
from apps.api.app.core.config import settings  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_cache(tmp_path):
    settings.browse_cache_dir = tmp_path / 'browse_cache'
    settings.browse_cache_dir.mkdir(parents=True, exist_ok=True)
    settings.browse_allowlist = ['example.com']
    yield


def _fake_fetch(content: bytes, status: int = 200, headers: dict | None = None):
    headers = headers or {'content-type': 'text/html; charset=utf-8'}

    def _inner(url: str, timeout_ms: int, max_bytes: int):
        return browse.FetchResult(status=status, headers=headers, content=content)

    return _inner


def test_browse_fetch_and_cache(monkeypatch):
    calls = {'count': 0}

    def _instrumented(url: str, timeout_ms: int, max_bytes: int):
        calls['count'] += 1
        return browse.FetchResult(
            status=200,
            headers={'content-type': 'text/html; charset=utf-8'},
            content=b"<html><body>Nomis</body></html>",
        )

    result = browse.fetch('https://example.com/doc', fetcher=_instrumented, mode='text')
    assert result['cached'] is False
    assert 'Nomis' in result['preview']
    second = browse.fetch('https://example.com/doc', fetcher=_instrumented, mode='text')
    assert second['cached'] is True
    assert calls['count'] == 1
    snapshots = metrics.snapshot(5)
    assert snapshots and snapshots[-1]['type'] == 'browse'


def test_invalid_url_scheme():
    with pytest.raises(browse.BrowseValidationError):
        browse.fetch('http://example.com/doc', fetcher=_fake_fetch(b'hi'))


def test_domain_not_allowed():
    settings.browse_allowlist = ['nomis.ai']
    with pytest.raises(browse.BrowseValidationError):
        browse.fetch('https://example.com/doc', fetcher=_fake_fetch(b'hi'))


def test_payload_too_large():
    with pytest.raises(browse.BrowseTooLarge):
        browse.fetch('https://example.com/big', fetcher=_fake_fetch(b'x' * 50), max_bytes=10)
