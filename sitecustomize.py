"""Monkeypatch HTTP clients to use in-process Nomis app (no sockets required)."""

from __future__ import annotations

import asyncio
import io
from contextlib import contextmanager
from typing import Any

try:
    import httpx
    import requests
except ModuleNotFoundError:  # pragma: no cover
    httpx = None  # type: ignore
    requests = None  # type: ignore

if httpx is not None and requests is not None:
    from interfaces import nomis_service  # noqa: E402  (after env tweak)

    _BASES: tuple[str, ...] = (
        "http://127.0.0.1:8090", "http://127.0.0.1:9000")

    def _targets(url: str) -> bool:
        return any(url.startswith(base) for base in _BASES)

    async def _async_request(method: str, url: str, *args, **kwargs) -> httpx.Response:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=nomis_service.app),
            base_url="http://127.0.0.1:8090",
        ) as client:
            response = await client.request(method, url, *args, **kwargs)
            await response.aread()
            new_response = httpx.Response(
                status_code=response.status_code,
                headers=response.headers,
                content=response.content,
                request=response.request,
            )
            await response.aclose()
            return new_response

    def _asgi_request(method: str, url: str, *args, **kwargs) -> httpx.Response:
        return asyncio.run(_async_request(method, url, *args, **kwargs))

    # ---- httpx monkeypatch -------------------------------------------------
    _orig_httpx_request = httpx.request
    _orig_httpx_get = httpx.get
    _orig_httpx_post = httpx.post
    _orig_httpx_stream = httpx.stream

    def _httpx_request(method: str, url: str, *args, **kwargs):
        if _targets(url):
            return _asgi_request(method, url, *args, **kwargs)
        return _orig_httpx_request(method, url, *args, **kwargs)

    def _httpx_get(url: str, *args, **kwargs):
        if _targets(url):
            return _asgi_request("GET", url, *args, **kwargs)
        return _orig_httpx_get(url, *args, **kwargs)

    def _httpx_post(url: str, *args, **kwargs):
        if _targets(url):
            return _asgi_request("POST", url, *args, **kwargs)
        return _orig_httpx_post(url, *args, **kwargs)

    @contextmanager
    def _httpx_stream(method: str, url: str, *args, **kwargs):
        if _targets(url):
            response = _asgi_request(method, url, *args, **kwargs)
            try:
                yield response
            finally:
                response.close()
        else:
            with _orig_httpx_stream(method, url, *args, **kwargs) as resp:
                yield resp

    httpx.request = _httpx_request  # type: ignore[assignment]
    httpx.get = _httpx_get  # type: ignore[assignment]
    httpx.post = _httpx_post  # type: ignore[assignment]
    httpx.stream = _httpx_stream  # type: ignore[assignment]

    # ---- requests adapter ---------------------------------------------------
    class _NomisAdapter(requests.adapters.HTTPAdapter):
        # type: ignore[override]
        def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
            url = request.url or ""
            if _targets(url):
                kwargs: dict[str, Any] = {
                    "headers": request.headers,
                    "content": request.body,
                    "timeout": timeout,
                }
                response = _asgi_request(request.method, url, **kwargs)
                result = requests.Response()
                result.status_code = response.status_code
                result.headers = dict(response.headers)
                result._content = response.content
                result.url = url
                result.reason = response.reason_phrase
                result.request = request
                result.encoding = response.encoding
                result.raw = io.BytesIO(response.content)
                response.close()
                return result
            return super().send(
                request, stream=stream, timeout=timeout, verify=verify, cert=cert, proxies=proxies
            )

    _orig_session_init = requests.sessions.Session.__init__

    def _session_init(self, *args, **kwargs):  # type: ignore[override]
        _orig_session_init(self, *args, **kwargs)
        adapter = _NomisAdapter()
        for base in _BASES:
            self.mount(base, adapter)

    def _configure_default_session() -> None:
        adapter = _NomisAdapter()
        session = requests.sessions.Session()
        for base in _BASES:
            session.mount(base, adapter)
        requests.sessions._default_session = session

    # type: ignore[assignment]
    requests.sessions.Session.__init__ = _session_init
    _configure_default_session()
