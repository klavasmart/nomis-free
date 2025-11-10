"""Request logging middleware."""

from __future__ import annotations

import json
import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger('nomis.web')

class RequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get('x-request-id') or uuid.uuid4().hex[:12]
        request.state.request_id = rid
        start = time.perf_counter()
        response = await call_next(request)
        duration = (time.perf_counter() - start) * 1000
        response.headers['x-request-id'] = rid
        logger.info(
            json.dumps(
                {
                    'rid': rid,
                    'path': request.url.path,
                    'method': request.method,
                    'status': response.status_code,
                    'ms': round(duration, 2),
                },
                ensure_ascii=False,
            )
        )
        return response
