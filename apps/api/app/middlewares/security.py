"""Security headers middleware."""

from __future__ import annotations

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from ..core.config import settings


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Inject standard security headers if enabled."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self.enabled = settings.security_headers_enable
        self.csp = settings.content_security_policy

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if not self.enabled:
            return response
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('Referrer-Policy', 'same-origin')
        response.headers.setdefault('X-Frame-Options', 'DENY')
        if self.csp:
            response.headers.setdefault('Content-Security-Policy', self.csp)
        return response
