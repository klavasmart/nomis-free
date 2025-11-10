"""LLM streaming helpers for Nomis Web."""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any, AsyncIterator, Awaitable, Callable, Dict

import httpx
import anyio

from ..core.db import get_connection
from . import metrics
from . import retrieve as rag_retrieve
from . import files as file_service
from .context import build_system_with_context

LLM_URL = os.getenv("LLM_URL", "http://127.0.0.1:8010/v1").rstrip("/")
NOMIS_MODEL = os.getenv("NOMIS_MODEL", "nomis")
NOMIS_TIMEOUT = float(os.getenv("NOMIS_TIMEOUT", "60"))
MODE = (os.getenv("NOMIS_BACKEND_MODE") or os.getenv("MODE") or "proxy").lower()
SSE_PING_INTERVAL = float(os.getenv("SSE_PING_SEC", os.getenv("NOMIS_SSE_PING_INTERVAL", "15")))
SSE_MAX_RETRIES = int(os.getenv("SSE_MAX_RETRIES", "2"))
SSE_RETRY_BACKOFF_MS = int(os.getenv("SSE_RETRY_BACKOFF_MS", "250"))
SSE_CLIENT_GRACE_MS = int(os.getenv("SSE_CLIENT_GRACE_MS", "800"))
MAX_STREAM_SECONDS = float(os.getenv("NOMIS_MAX_STREAM_SECONDS", "180"))
MAX_COMPLETION_CHARS = int(os.getenv("NOMIS_MAX_COMPLETION_CHARS", "16000"))
MAX_TTFB_SECONDS = float(os.getenv("NOMIS_MAX_TTFB_SECONDS", "20"))
RAG_ENABLED = os.getenv("RAG_ENABLE", "1") not in {"0", "false", "False"}
RAG_MAX_CHUNKS = int(os.getenv("RAG_MAX_CHUNKS", "5"))

_cancel_flags: dict[str, asyncio.Event] = {}
_upstream_closers: dict[str, Callable[[], Awaitable[None]]] = {}


def _cleanup_request(request_id: str) -> None:
    _cancel_flags.pop(request_id, None)
    _upstream_closers.pop(request_id, None)


def sse_event(event: str, payload: Dict[str, Any]) -> bytes:
    return (f"event: {event}\n" f"data: {json.dumps(payload, ensure_ascii=False)}\n\n").encode("utf-8")


async def _get_flag(request_id: str) -> asyncio.Event:
    flag = _cancel_flags.get(request_id)
    if flag is None:
        flag = asyncio.Event()
        _cancel_flags[request_id] = flag
    else:
        flag.clear()
    return flag


def _save_assistant(
    assistant_id: str,
    content: str,
    metadata: dict | None = None,
    status: str = 'ok',
) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE messages SET content=?, metadata=?, status=? WHERE id=?",
            (
                content.strip(),
                json.dumps(metadata, ensure_ascii=False) if metadata else None,
                status,
                assistant_id,
            ),
        )
        conn.commit()


def _set_status(message_id: str, status: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE messages SET status=? WHERE id=?",
            (status, message_id),
        )
        conn.commit()


def _prepare_context(chat_id: str, params: Dict[str, Any], meta: Dict[str, Any]) -> list[dict]:
    if not RAG_ENABLED:
        return []
    retrieve_query = (params.get("retrieve_query") or "").strip()
    limit = int(params.get("retrieve_k") or RAG_MAX_CHUNKS)
    attachments = meta.get('attachments') or []
    hits: list[dict] = []
    with get_connection() as conn:
        if retrieve_query:
            hits = rag_retrieve.search_chunks(conn, chat_id, retrieve_query, limit)
        else:
            file_ids = [att.get('id') for att in attachments if isinstance(att, dict) and att.get('id')]
            if file_ids:
                try:
                    file_service.ingest_files(
                        conn,
                        chat_id,
                        file_ids,
                        max_chars=None,
                        chunk=int(params.get('chunk_size', 1200) or 1200),
                        overlap=int(params.get('chunk_overlap', 120) or 120),
                    )
                except FileNotFoundError:
                    hits = []
                hits = rag_retrieve.chunks_for_files(conn, chat_id, file_ids, limit)
    if hits:
        params['system'] = build_system_with_context(params.get('system', ''), hits)
    return hits


def _build_metadata(hits: list[dict]) -> dict | None:
    if not hits:
        return None
    citations = []
    for hit in hits:
        citations.append(
            {
                'chunk_id': hit.get('chunk_id'),
                'file_id': hit.get('file_id'),
                'filename': hit.get('filename'),
                'highlight': hit.get('highlight'),
                'start': hit.get('start'),
                'end': hit.get('end'),
                'score': hit.get('score'),
            }
        )
    return {'citations': citations}


async def stream_response(
    chat_id: str,
    assistant_id: str,
    user_text: str,
    params: Dict[str, Any],
    meta: Dict[str, Any] | None = None,
) -> AsyncIterator[bytes]:
    meta = meta or {}
    params = params or {}
    request_id = meta.get('request_id') or assistant_id
    start_payload = {
        'message_id': assistant_id,
        'request_id': request_id,
        'parent_id': meta.get('parent_id'),
        'supersedes_id': meta.get('supersedes_id'),
        'regen_of': meta.get('regen_of'),
    }
    yield sse_event('start', start_payload)
    context_hits = _prepare_context(chat_id, params, meta)
    metadata_blob = _build_metadata(context_hits)
    if MODE == "embedded":
        async for chunk in _stream_embedded(
            chat_id,
            assistant_id,
            user_text,
            params,
            meta,
            context_hits,
            metadata_blob,
            request_id,
        ):
            yield chunk
        return

    async for chunk in _stream_proxy(
        chat_id,
        assistant_id,
        user_text,
        params,
        meta,
        context_hits,
        metadata_blob,
        request_id,
    ):
        yield chunk


async def generate_sync(
    chat_id: str,
    assistant_id: str,
    user_text: str,
    params: Dict[str, Any],
    meta: Dict[str, Any] | None = None,
) -> str:
    meta = meta or {}
    params = params or {}
    started = time.monotonic()
    if _should_use_stub(params):
        text = _stub_completion(user_text)
        _save_assistant(assistant_id, text, None)
        _record_metrics(chat_id, meta, started, 0.0, 1, len(text), 'stub', 'embedded-stub', 0)
        return text

    context_hits = _prepare_context(chat_id, params, meta)
    metadata_blob = _build_metadata(context_hits)
    if MODE == "embedded":
        text = "".join(_embedded_generator(user_text))
        _save_assistant(assistant_id, text, metadata_blob)
        _record_metrics(chat_id, meta, started, 0.0, 1, len(text), 'stop', 'embedded-sync', 0)
        return text

    payload = _build_payload(user_text, params)
    payload["stream"] = False

    async with httpx.AsyncClient(timeout=httpx.Timeout(NOMIS_TIMEOUT)) as client:
        resp = await client.post(f"{LLM_URL}/chat/completions", json=payload)
        resp.raise_for_status()
        data = resp.json()
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        _save_assistant(assistant_id, text, metadata_blob)
        _record_metrics(
            chat_id,
            meta,
            started,
            0.0,
            1,
            len(text),
            'stop',
            str(resp.status_code),
            0,
        )
        return text


def _stub_completion(user_text: str) -> str:
    preview = user_text.strip()
    if preview:
        preview = preview[:140]
    return f"stub:{preview or 'ok'}"


def _should_use_stub(params: Dict[str, Any]) -> bool:
    if MODE != "embedded":
        return False
    engine = (params.get('engine') or '').strip().lower()
    return engine in {'', 'stub', 'default', 'auto'}


def _retry_delay(attempt: int) -> float:
    return (SSE_RETRY_BACKOFF_MS * (2 ** max(0, attempt - 1))) / 1000.0


async def _stream_proxy(
    chat_id: str,
    assistant_id: str,
    user_text: str,
    params: Dict[str, Any],
    meta: Dict[str, Any],
    context_hits: list[dict],
    metadata_blob: dict | None,
    request_id: str,
) -> AsyncIterator[bytes]:
    payload = _build_payload(user_text, params)
    payload["stream"] = True
    cancel = await _get_flag(request_id)
    retries = 0
    while True:
        accumulator: list[str] = []
        start = time.monotonic()
        last_ping = start
        ttfb = None
        char_count = 0
        chunk_count = 0
        first_token_seen = False
        finish_reason = 'error'
        upstream_status = 'n/a'
        done_received = False
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(NOMIS_TIMEOUT, read=NOMIS_TIMEOUT)) as client:
                url = f"{LLM_URL}/chat/completions"
                async with client.stream("POST", url, json=payload, headers={"Accept": "text/event-stream"}) as resp:
                    resp.raise_for_status()
                    upstream_status = str(resp.status_code)
                    _upstream_closers[request_id] = resp.aclose
                    line_iter = resp.aiter_lines()
                    ttfb_deadline = start + max(0.0, MAX_TTFB_SECONDS)
                    stream_deadline = start + max(0.0, MAX_STREAM_SECONDS)
                    while True:
                        try:
                            timeout = None
                            if MAX_STREAM_SECONDS > 0:
                                timeout = stream_deadline - time.monotonic()
                                if timeout <= 0:
                                    raise asyncio.TimeoutError
                            if not first_token_seen and MAX_TTFB_SECONDS > 0:
                                ttfb_remaining = ttfb_deadline - time.monotonic()
                                if ttfb_remaining <= 0:
                                    raise asyncio.TimeoutError
                                timeout = ttfb_remaining if timeout is None else min(timeout, ttfb_remaining)
                            if timeout is None:
                                raw = await line_iter.__anext__()
                            else:
                                raw = await asyncio.wait_for(line_iter.__anext__(), timeout)
                        except StopAsyncIteration:
                            break
                        except asyncio.TimeoutError:
                            detail = 'upstream_ttfb_timeout' if not first_token_seen else 'max_seconds'
                            finish_reason = 'ttfb_timeout' if detail == 'upstream_ttfb_timeout' else 'timeout'
                            yield sse_event('error', {'detail': detail})
                            _set_status(assistant_id, 'error')
                            _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, finish_reason, upstream_status, retries)
                            _cleanup_request(request_id)
                            return
                        now = time.monotonic()
                        if now - last_ping >= SSE_PING_INTERVAL:
                            yield sse_event('ping', {'ts': int(time.time() * 1000)})
                            last_ping = now
                        if cancel.is_set():
                            finish_reason = 'cancelled'
                            yield sse_event('error', {'detail': 'cancelled'})
                            _set_status(assistant_id, 'cancelled')
                            _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, finish_reason, upstream_status, retries)
                            _cleanup_request(request_id)
                            return
                        if not raw or not raw.startswith("data: "):
                            continue
                        chunk = raw[6:].strip()
                        if chunk == "[DONE]":
                            first_token_seen = True
                            done_received = True
                            text = "".join(accumulator)
                            _save_assistant(assistant_id, text, metadata_blob, status='ok')
                            yield sse_event('done', {"message_id": assistant_id, "finish_reason": "stop"})
                            finish_reason = 'stop'
                            _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, finish_reason, upstream_status, retries)
                            _cleanup_request(request_id)
                            return
                        try:
                            obj = json.loads(chunk)
                        except json.JSONDecodeError:
                            yield sse_event('error', {'detail': 'bad_upstream_chunk'})
                            continue
                        delta = (obj.get("choices") or [{}])[0].get("delta", {}).get("content")
                        if not delta:
                            continue
                        if ttfb is None:
                            ttfb = now - start
                        first_token_seen = True
                        accumulator.append(delta)
                        char_count += len(delta)
                        chunk_count += 1
                        yield sse_event('chunk', {"delta": delta})
                        if char_count > MAX_COMPLETION_CHARS:
                            finish_reason = 'length'
                            yield sse_event('error', {'detail': 'max_chars'})
                            _set_status(assistant_id, 'error')
                            _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, finish_reason, upstream_status, retries)
                            _cleanup_request(request_id)
                            return
        except httpx.HTTPStatusError as exc:
            upstream_status = str(exc.response.status_code)
            if not first_token_seen and exc.response.status_code >= 500 and retries < SSE_MAX_RETRIES:
                retries += 1
                await asyncio.sleep(_retry_delay(retries))
                continue
            finish_reason = f"upstream_{exc.response.status_code}"
            yield sse_event('error', {'detail': finish_reason})
            _set_status(assistant_id, 'error')
            _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, finish_reason, upstream_status, retries)
            _cleanup_request(request_id)
            return
        except (httpx.ReadError, httpx.RemoteProtocolError, anyio.EndOfStream, httpx.TransportError) as exc:
            if not first_token_seen and retries < SSE_MAX_RETRIES:
                retries += 1
                await asyncio.sleep(_retry_delay(retries))
                continue
            detail = 'upstream_stream_closed' if first_token_seen else 'upstream_early_close'
            finish_reason = detail
            yield sse_event('error', {'detail': detail})
            _set_status(assistant_id, 'error')
            _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, finish_reason, upstream_status, retries)
            _cleanup_request(request_id)
            return
        finally:
            _upstream_closers.pop(request_id, None)
        if done_received:
            return
        if not first_token_seen and retries < SSE_MAX_RETRIES:
            retries += 1
            await asyncio.sleep(_retry_delay(retries))
            continue
        yield sse_event('error', {'detail': 'upstream_stream_closed'})
        finish_reason = 'upstream_stream_closed'
        _set_status(assistant_id, 'error')
        _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, finish_reason, upstream_status, retries)
        _cleanup_request(request_id)
        return


async def _stream_embedded(
    chat_id: str,
    assistant_id: str,
    user_text: str,
    params: Dict[str, Any],
    meta: Dict[str, Any],
    context_hits: list[dict],
    metadata_blob: dict | None,
    request_id: str,
) -> AsyncIterator[bytes]:
    cancel = await _get_flag(request_id)
    accumulator: list[str] = []
    start = time.monotonic()
    ttfb = None
    chunk_count = 0
    char_count = 0
    for delta in _embedded_generator(user_text):
        if cancel.is_set():
            yield sse_event('error', {'detail': 'cancelled'})
            _set_status(assistant_id, 'cancelled')
            _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, 'cancelled', 'embedded', 0)
            _cleanup_request(request_id)
            return
        accumulator.append(delta)
        char_count += len(delta)
        chunk_count += 1
        if ttfb is None:
            ttfb = time.monotonic() - start
        yield sse_event('chunk', {'delta': delta})
    text = "".join(accumulator)
    _save_assistant(assistant_id, text, metadata_blob or _build_metadata(context_hits), status='ok')
    yield sse_event('done', {"message_id": assistant_id, "finish_reason": "stop"})
    _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, 'stop', 'embedded', 0)
    _cleanup_request(request_id)


async def cancel_request(request_id: str) -> None:
    flag = _cancel_flags.get(request_id)
    if flag:
        flag.set()
    closer = _upstream_closers.get(request_id)
    if closer:
        await asyncio.sleep(SSE_CLIENT_GRACE_MS / 1000.0)
        try:
            await closer()
        except Exception:  # pragma: no cover - network cleanup
            pass
    _cleanup_request(request_id)


def _build_payload(user_text: str, params: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "model": params.get("model", NOMIS_MODEL),
        "messages": [
            {"role": "system", "content": params.get("system", "")},
            {"role": "user", "content": user_text},
        ],
        "temperature": params.get("temperature", 0.7),
        "top_p": params.get("top_p", 1.0),
        "max_tokens": params.get("max_tokens"),
    }


def _embedded_generator(user_text: str) -> list[str]:
    return ["Обрабатываю запрос: ", user_text, " (локальный Nomis)."]


def _record_metrics(
    chat_id: str,
    meta: Dict[str, Any],
    start: float,
    ttfb: float | None,
    chunks: int,
    chars: int,
    finish: str,
    upstream_status: str,
    retries: int,
) -> None:
    metrics.record(
        {
            'chat_id': chat_id,
            'rid': meta.get('request_id', ''),
            'ms_total': round((time.monotonic() - start) * 1000, 2),
            'ms_ttfb': round((ttfb or 0) * 1000, 2),
            'chunks': chunks,
            'chars': chars,
            'finish': finish,
            'upstream': upstream_status,
            'retry_count': retries,
            'regen': bool(meta.get('regen_of')),
        }
    )
