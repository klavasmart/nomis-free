"""Simple per-IP rate limiting for REST and SSE."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from ..core.config import settings

_hits: dict[str, deque[float]] = defaultdict(deque)
_sse_hits: dict[str, deque[float]] = defaultdict(deque)
_sse_open: dict[str, int] = defaultdict(int)


def reset_rate_limits() -> None:  # pragma: no cover - test helper
    _hits.clear()
    _sse_hits.clear()
    _sse_open.clear()


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self.rpm = max(1, settings.rate_limit_per_min)
        self.sse_rph = max(1, settings.rate_limit_sse_rph)
        self.max_sse = max(1, settings.max_sse_per_ip)
        self.disable_local = settings.rate_limit_disable_local

    async def dispatch(self, request: Request, call_next):
        ip = request.client.host if request.client else 'unknown'
        now = time.time()
        if self._should_bypass(ip, request):
            return await call_next(request)
        if self._is_sse(request):
            return await self._handle_sse(ip, now, request, call_next)
        return await self._handle_rest(ip, now, request, call_next)

    async def _handle_rest(self, ip: str, now: float, request: Request, call_next):
        bucket = _hits[ip]
        window = 60.0
        while bucket and now - bucket[0] > window:
            bucket.popleft()
        if len(bucket) >= self.rpm:
            return JSONResponse({'detail': 'rate limit (rpm)'}, status_code=429)
        bucket.append(now)
        return await call_next(request)

    async def _handle_sse(self, ip: str, now: float, request: Request, call_next):
        hour = 3600.0
        freq = _sse_hits[ip]
        while freq and now - freq[0] > hour:
            freq.popleft()
        if len(freq) >= self.sse_rph:
            return JSONResponse({'detail': 'rate limit (sse/hour)'}, status_code=429)
        if _sse_open[ip] >= self.max_sse:
            return JSONResponse({'detail': 'too many SSE connections'}, status_code=429)
        freq.append(now)
        _sse_open[ip] += 1
        try:
            return await call_next(request)
        finally:
            _sse_open[ip] = max(0, _sse_open.get(ip, 1) - 1)

    @staticmethod
    def _is_sse(request: Request) -> bool:
        accept = request.headers.get('accept') or request.headers.get('Accept') or ''
        return 'text/event-stream' in accept

    def _should_bypass(self, ip: str, request: Request) -> bool:
        if not self.disable_local:
            return False
        path = request.url.path or ''
        if ip in {'127.0.0.1', '::1', 'localhost'}:
            return True
        if path.startswith('/api/health'):
            return True
        if path == '/api/nomis/house':
            return True
        if path.startswith('/api/metrics'):
            return True
        return False
