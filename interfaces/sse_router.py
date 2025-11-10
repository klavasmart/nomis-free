from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

router = APIRouter()
VERSION = "sse-v5"
HEARTBEAT_S = 2.0
HEAVY_TIMEOUT_S_DEFAULT = 60.0

# --- optional external pipeline hook ---
try:
    from interfaces.nomis_pipeline import stream_chunks as ext_stream_chunks  # type: ignore
except Exception:
    ext_stream_chunks = None  # fallback below


def _sse(event: str, data) -> bytes:
    payload = json.dumps(data, ensure_ascii=False) if isinstance(
        data, (dict, list)) else str(data)
    return f"event: {event}\n".encode() + f"data: {payload}\n\n".encode()


def _parse_params(body: dict) -> dict:
    p = dict(body.get("params") or {})
    out = {}
    if "temperature" in p:
        out["temperature"] = float(p["temperature"])
    if "top_p" in p:
        out["top_p"] = float(p["top_p"])
    if "max_tokens" in p:
        out["max_tokens"] = int(p["max_tokens"])
    if "seed" in p:
        out["seed"] = int(p["seed"])
    return out


async def _fallback_chunks(text: str, *, route: str, params: dict) -> AsyncIterator[str]:
    # Демонстрационный чанкер: режем по 18 символов
    buf, step = text.strip(), 18
    for i in range(0, len(buf), step):
        await asyncio.sleep(0.08)
        yield buf[i : i + step]


async def _iter_chunks(text: str, *, route: str, params: dict) -> AsyncIterator[str]:
    if ext_stream_chunks is not None:
        # Пытаемся передать params; если у хука другая сигнатура — мягко деградируем
        try:
            async for c in ext_stream_chunks(text=text, route=route, params=params):
                if c:
                    yield str(c)
        except TypeError:
            async for c in ext_stream_chunks(text=text, route=route):
                if c:
                    yield str(c)
    else:
        async for c in _fallback_chunks(text, route=route, params=params):
            if c:
                yield c


@router.post("/process/sse")
async def process_sse(req: Request) -> StreamingResponse:
    body = await req.json()
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="empty text")
    route = (body.get("forced_route") or "auto").lower()
    params = _parse_params(body)
    heavy_timeout_s = float(body.get("timeout_s", HEAVY_TIMEOUT_S_DEFAULT))

    async def event_stream():
        started = time.perf_counter()
        last_ping = started
        yielded = 0
        try:
            # START
            yield _sse("start", {"ver": VERSION, "route": route, "params": params})
            # STREAM
            async for chunk in _iter_chunks(text, route=route, params=params):
                now = time.perf_counter()
                # HEARTBEAT
                if now - last_ping >= HEARTBEAT_S:
                    yield _sse("ping", {})
                    last_ping = now
                # DELTA
                yield _sse("delta", {"i": yielded, "chunk": chunk})
                yielded += 1
                # Таймаут для heavy
                if route == "heavy" and (now - started) > heavy_timeout_s:
                    raise TimeoutError("heavy_timeout")
                # Отключение клиента
                if await req.is_disconnected():
                    # клиент уже ушёл; попробуем мягко закрыть
                    yield _sse("stop", {"reason": "client_disconnected"})
                    return
            # END
            dur_ms = int((time.perf_counter() - started) * 1000)
            yield _sse("end", {"ok": True, "chunks": yielded, "ms": dur_ms})
        except TimeoutError as e:
            yield _sse("error", {"type": "timeout", "detail": str(e)})
        except asyncio.CancelledError:
            try:
                yield _sse("stop", {"reason": "cancelled"})
            finally:
                return
        except Exception as e:
            yield _sse("error", {"type": "exception", "detail": str(e)})

    headers = {"Cache-Control": "no-cache",
        "X-Accel-Buffering": "no", "Connection": "keep-alive"}
    return StreamingResponse(event_stream(), media_type="text/event-stream", headers=headers)
