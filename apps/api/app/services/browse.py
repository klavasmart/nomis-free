"""HTTP browse helper with caching and metrics."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import urlparse

import httpx

from ..core.config import settings
from . import metrics

logger = logging.getLogger("browse")

ALLOWED_SCHEMES = {"https"}
DEFAULT_MODE = "html"
VALID_MODES = {"html", "text"}
PREVIEW_LIMIT = 20000
HARD_MAX_BYTES = 200_000
USER_AGENT = "NomisBrowse/0.1"


@dataclass
class FetchResult:
    status: int
    headers: dict[str, str]
    content: bytes


class BrowseError(Exception):
    """Base browse error."""


class BrowseValidationError(BrowseError):
    """Raised for invalid input."""


class BrowseTooLarge(BrowseError):
    """Raised when upstream payload exceeds caller limits."""

    def __init__(self, size: int, limit: int) -> None:
        super().__init__(f"Payload {size} bytes exceeds max_bytes={limit}")
        self.size = size
        self.limit = limit


class BrowseUpstreamError(BrowseError):
    """Raised when upstream request fails."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _ensure_mode(mode: str | None) -> str:
    if not mode:
        return DEFAULT_MODE
    normalized = mode.lower()
    if normalized not in VALID_MODES:
        raise BrowseValidationError("mode must be html or text")
    return normalized


def _ensure_limits(max_bytes: int | None, timeout_ms: int | None) -> tuple[int, int]:
    max_bytes = max_bytes or HARD_MAX_BYTES
    timeout_ms = timeout_ms or 3000
    if max_bytes <= 0:
        raise BrowseValidationError("max_bytes must be positive")
    if timeout_ms < 200 or timeout_ms > 10_000:
        raise BrowseValidationError("timeout_ms must be between 200 and 10000")
    max_bytes = min(max_bytes, HARD_MAX_BYTES)
    return max_bytes, timeout_ms


def _domain_allowed(netloc: str) -> bool:
    host = netloc.lower()
    for allowed in settings.browse_allowlist:
        allowed = allowed.strip().lower()
        if not allowed:
            continue
        if host == allowed or host.endswith('.' + allowed):
            return True
    return False


def _sanitize_url(raw_url: str) -> str:
    if not raw_url:
        raise BrowseValidationError("url is required")
    parsed = urlparse(raw_url)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise BrowseValidationError("Only https URLs are allowed")
    if not parsed.netloc:
        raise BrowseValidationError("URL missing host")
    if not _domain_allowed(parsed.netloc):
        raise BrowseValidationError("Domain not allowed")
    safe = parsed._replace(fragment="")
    return safe.geturl()


def _cache_path(url: str, mode: str) -> Path:
    digest = hashlib.sha256(f"{url}|{mode}".encode('utf-8')).hexdigest()
    return settings.browse_cache_dir / f"{digest}.json"


def _load_cache(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError:
        path.unlink(missing_ok=True)
        return None


def _save_cache(path: Path, payload: dict) -> None:
    tmp = path.with_suffix('.tmp')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.chunks: list[str] = []

    def handle_data(self, data: str) -> None:  # pragma: no cover - stdlib
        if data:
            self.chunks.append(data)

    def get_text(self) -> str:
        return ' '.join(part.strip() for part in self.chunks if part.strip())


def _html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    return parser.get_text()


def _http_fetch(url: str, timeout_ms: int, max_bytes: int) -> FetchResult:
    timeout = httpx.Timeout(timeout_ms / 1000)
    headers = {'User-Agent': USER_AGENT}
    total = 0
    chunks: list[bytes] = []
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        with client.stream('GET', url, headers=headers) as response:
            if response.status_code >= 400:
                raise BrowseUpstreamError(response.status_code, f"upstream status {response.status_code}")
            for chunk in response.iter_bytes():
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise BrowseTooLarge(total, max_bytes)
                chunks.append(chunk)
            content = b''.join(chunks)
            headers_map = {k.lower(): v for k, v in response.headers.items()}
            return FetchResult(status=response.status_code, headers=headers_map, content=content)


def _decode_body(content: bytes, headers: dict[str, str]) -> str:
    charset = 'utf-8'
    ctype = headers.get('content-type', '')
    if 'charset=' in ctype:
        charset = ctype.split('charset=')[-1].split(';')[0].strip()
    try:
        return content.decode(charset, errors='replace')
    except LookupError:
        return content.decode('utf-8', errors='replace')


def fetch(
    url: str,
    *,
    mode: str | None = None,
    max_bytes: int | None = None,
    timeout_ms: int | None = None,
    fetcher: Callable[[str, int, int], FetchResult] | None = None,
) -> dict:
    normalized_mode = _ensure_mode(mode)
    limit, timeout = _ensure_limits(max_bytes, timeout_ms)
    sanitized = _sanitize_url(url)
    cache_file = _cache_path(sanitized, normalized_mode)
    started = time.perf_counter()
    cache_hit = False
    payload = _load_cache(cache_file)
    if payload:
        cache_hit = True
    else:
        fetcher = fetcher or _http_fetch
        result = fetcher(sanitized, timeout, limit)
        if len(result.content) > limit:
            raise BrowseTooLarge(len(result.content), limit)
        body_str = _decode_body(result.content, result.headers)
        preview = body_str[:PREVIEW_LIMIT]
        truncated = len(body_str) > PREVIEW_LIMIT
        if normalized_mode == 'text':
            preview = _html_to_text(preview)
        payload = {
            'url': sanitized,
            'mode': normalized_mode,
            'status': result.status,
            'content_type': result.headers.get('content-type'),
            'bytes': len(result.content),
            'truncated': truncated,
            'preview': preview,
            'fetched_at': datetime.now(timezone.utc).isoformat(),
        }
        _save_cache(cache_file, payload)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    metrics.record(
        {
            'type': 'browse',
            'ms_total': elapsed_ms,
            'bytes': payload.get('bytes', 0),
            'cached': cache_hit,
            'status': payload.get('status', 0),
        }
    )
    log_entry = {
        'event': 'browse',
        'cached': cache_hit,
        'url': payload.get('url'),
        'mode': payload.get('mode'),
        'status': payload.get('status'),
        'bytes': payload.get('bytes'),
        'ms_total': elapsed_ms,
    }
    try:
        logger.info(json.dumps(log_entry, ensure_ascii=False))
    except Exception:  # pragma: no cover - logging best-effort
        logger.debug("browse log failure", exc_info=True)
    payload = dict(payload)
    payload['cached'] = cache_hit
    payload['ms_total'] = elapsed_ms
    return payload


__all__ = [
    'fetch',
    'BrowseError',
    'BrowseValidationError',
    'BrowseTooLarge',
    'BrowseUpstreamError',
]
