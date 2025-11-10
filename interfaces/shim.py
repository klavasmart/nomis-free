from __future__ import annotations

import json
import time as _t
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import parse_qs

ASGIApp = Callable[[dict[str, Any], Callable[..., Any],
    Callable[..., Any]], Awaitable[None]]


def json_bytes(
    obj: dict[str, Any],
    status: int = 200,
    headers: list[tuple[bytes, bytes]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    body = (json.dumps(obj, ensure_ascii=False) or "{}").encode("utf-8")
    head: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"content-length", str(len(body)).encode("ascii")),
        (b"access-control-allow-origin", b"*"),
    ]
    if headers:
        head.extend(headers)
    return (
        {"type": "http.response.start", "status": status, "headers": head},
        {"type": "http.response.body", "body": body},
    )


def sse_bytes(event: str, data: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


def _extract_json(receive) -> Callable[[], Awaitable[dict[str, Any]]]:
    async def _inner() -> dict[str, Any]:
        body = b""
        while True:
            msg = await receive()
            if msg["type"] != "http.request":
                continue
            body += msg.get("body", b"")
            if not msg.get("more_body"):
                break
        try:
            return json.loads(body.decode("utf-8") or "{}")
        except Exception:
            return {}

    return _inner


def _log(route: str, **kwargs: Any) -> None:
    try:
        record = {"route": route, **kwargs}
        print("[shim]", record, flush=True)
    except Exception:
        pass


def make_router(
    legacy: ASGIApp,
    run_tool: Callable[[dict[str, Any]], dict[str, Any]],
    mem_search: Callable[[str, int], list[dict[str, Any]]],
    process_handler: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> ASGIApp:
    async def app(scope, receive, send):
        if scope.get("type") != "http":
            return await legacy(scope, receive, send)

        method = (scope.get("method") or "GET").upper()
        path = scope.get("path") or "/"
        read_json = _extract_json(receive)

        if method == "OPTIONS":
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": [
                        (b"access-control-allow-origin", b"*"),
                        (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
                        (b"access-control-allow-headers", b"content-type, accept"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return

        if method == "POST" and path == "/process" and process_handler is not None:
            started = _t.time()
            payload = await read_json()
            response = process_handler(payload or {})
            start, body = json_bytes(response)
            await send(start)
            await send(body)
            _log(
                "process",
                duration_ms=int((_t.time() - started) * 1000),
                idempotent=bool(response.get("idempotent")),
            )
            return

        if method == "POST" and path == "/process/sse" and process_handler is not None:
            started = _t.time()
            payload = await read_json()
            response = process_handler(payload or {})
            final_text = response.get("final") or response.get("text", "")
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [
                        (b"content-type", b"text/event-stream"),
                        (b"cache-control", b"no-cache"),
                        (b"connection", b"keep-alive"),
                        (b"access-control-allow-origin", b"*"),
                    ],
                }
            )
            await send(
                {"type": "http.response.body", "body": sse_bytes(
                    "start", {}), "more_body": True}
            )
            await send(
                {
                    "type": "http.response.body",
                    "body": sse_bytes("final", {"final": final_text}),
                    "more_body": True,
                }
            )
            await send(
                {
                    "type": "http.response.body",
                    "body": sse_bytes("done", {"ok": True}),
                    "more_body": False,
                }
            )
            _log(
                "process/sse",
                duration_ms=int((_t.time() - started) * 1000),
                final_len=len(final_text or ""),
            )
            return

        if method == "GET" and path == "/memory/search":
            try:
                raw_qs = (scope.get("query_string") or b"").decode("utf-8")
            except Exception:
                raw_qs = ""
            qs = {k: v[0] for k, v in parse_qs(raw_qs).items()}
            q = qs.get("q", "") or ""
            try:
                k = int(qs.get("k", "10"))
            except Exception:
                k = 10

            started = _t.time()
            items = mem_search(q, k)
            start, body = json_bytes({"ok": True, "items": items})
            await send(start)
            await send(body)
            _log(
                "memory/search",
                duration_ms=int((_t.time() - started) * 1000),
                q=q,
                k=k,
                items_count=len(items),
            )
            return

        return await legacy(scope, receive, send)

    return app
