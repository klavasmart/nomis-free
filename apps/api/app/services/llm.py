"""LLM streaming helpers for Nomis Web."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Any, AsyncIterator, Awaitable, Callable, Dict

import httpx
import anyio

from core import subject_adapter

from ..core.db import get_connection
from ..db.session import get_session
from ..db.repos.continuum_repo import safe_add_dialogue_event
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
MAX_STREAM_SECONDS = float(
    os.getenv(
        "NOMIS_MAX_STREAM_SECONDS",
        os.getenv("NOMIS_UPSTREAM_TIMEOUT_SECONDS", "180"),
    )
)
MAX_COMPLETION_CHARS = int(os.getenv("NOMIS_MAX_COMPLETION_CHARS", "16000"))
UPSTREAM_TTFB_SECONDS = float(os.getenv("NOMIS_UPSTREAM_TTFB_SECONDS", "60"))
RAG_ENABLED = os.getenv("RAG_ENABLE", "1") not in {"0", "false", "False"}
RAG_MAX_CHUNKS = int(os.getenv("RAG_MAX_CHUNKS", "5"))
BASE_SYSTEM_PROMPT = (
    os.getenv("NOMIS_BASE_SYSTEM_PROMPT")
    or "You are Nomis. Use the provided context if relevant and cite sources as [n] in the answer."
).strip()
SYSTEM_GUARD_RAIL = (
    'Не показывай пользователю служебный контекст, историю, "Контекст:", '
    '"condensed", метаданные. Используй их только внутри.'
)
LOG_SYSTEM_PROMPT = os.getenv("LLM_LOG_SYSTEM_PROMPT", "0") not in {"0", "false", "False"}

logger = logging.getLogger(__name__)

_cancel_flags: dict[str, asyncio.Event] = {}
_upstream_closers: dict[str, Callable[[], Awaitable[None]]] = {}


def _chat_system_prompt(chat_id: str) -> str:
    with get_connection() as conn:
        row = conn.execute("SELECT system_prompt FROM chats WHERE id=?", (chat_id,)).fetchone()
    if not row:
        return ''
    prompt = row['system_prompt']
    return str(prompt or '').strip()


def _compose_system_prompt(chat_prompt: str | None, params_prompt: str | None) -> str:
    chat_text = (chat_prompt or '').strip()
    base_text = (params_prompt or '').strip()
    if not base_text:
        base_text = BASE_SYSTEM_PROMPT
    parts = [part for part in (chat_text, base_text) if part]
    guard = SYSTEM_GUARD_RAIL.strip()
    if guard:
        parts.append(guard)
    composed = "\n\n".join(parts).strip()
    return composed or guard


def _prepend_system(messages: list[dict], system_text: str | None) -> list[dict]:
    if not system_text:
        return messages
    if messages and messages[0].get("role") == "system":
        messages[0]["content"] = f"{system_text}\n\n{messages[0].get('content', '')}".strip()
        return messages
    return [{"role": "system", "content": system_text}] + messages


def _resolve_system_prompt_text(chat_id: str, params: Dict[str, Any]) -> str | None:
    chat_prompt = _chat_system_prompt(chat_id)
    composed = _compose_system_prompt(chat_prompt, params.get('system'))
    trimmed = composed.strip()
    if LOG_SYSTEM_PROMPT:
        logger.info(
            "system prompt applied=%s chat_id=%s length=%s",
            'yes' if trimmed else 'no',
            chat_id,
            len(trimmed),
        )
    return trimmed or None


def _log_message_preview(messages: list[dict], *, label: str) -> None:
    try:
        preview_parts = []
        for message in (messages or [])[:2]:
            role = (message.get("role") or '').strip() or 'unknown'
            content = str(message.get("content") or '')[:80]
            preview_parts.append(f"{role}: {content}")
        if preview_parts:
            logger.info("LLM %s payload preview: %s", label, " | ".join(preview_parts))
    except Exception:  # pragma: no cover - logging helper should not break flow
        logger.debug("Unable to log LLM payload preview", exc_info=True)

def _cleanup_request(request_id: str) -> None:
    _cancel_flags.pop(request_id, None)
    _upstream_closers.pop(request_id, None)


def sse_event(event: str, payload: Dict[str, Any]) -> bytes:
    enriched = dict(payload)
    enriched.setdefault('type', event)
    meta_block = enriched.setdefault('meta', {})
    if not isinstance(meta_block, dict):
        meta_block = {}
        enriched['meta'] = meta_block
    meta_block.setdefault('schema_version', 1)
    return (f"event: {event}\n" f"data: {json.dumps(enriched, ensure_ascii=False)}\n\n").encode("utf-8")


def _error_payload(*, request_id: str | None, code: str, message: str, retryable: bool | None = None, details: dict | None = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        'request_id': request_id or '',
        'status': 'error',
        'code': code,
        'message': message,
    }
    if retryable is not None:
        payload['retryable'] = retryable
    if details:
        payload['details'] = details
    return payload


def _cancelled_payload(*, request_id: str | None, message_id: str, chat_id: str) -> Dict[str, Any]:
    return {
        'request_id': request_id or '',
        'status': 'cancelled',
        'message_id': message_id,
        'chat_id': chat_id,
    }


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


def _should_inject_context(user_text: str) -> bool:
    trimmed = (user_text or '').strip()
    if not trimmed:
        return False
    if len(trimmed) <= 20:
        return False
    if len(trimmed.split()) == 1:
        return False
    return True


def _prepare_context(chat_id: str, params: Dict[str, Any], meta: Dict[str, Any], user_text: str) -> list[dict]:
    if not RAG_ENABLED:
        return []
    if not _should_inject_context(user_text):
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
    meta['_model_meta'] = _resolve_model_meta(params, meta)
    request_id = meta.get('request_id') or assistant_id
    start_payload = {
        'message_id': assistant_id,
        'request_id': request_id,
        'chat_id': chat_id,
        'parent_id': meta.get('parent_id'),
        'supersedes_id': meta.get('supersedes_id'),
        'regen_of': meta.get('regen_of'),
    }
    yield sse_event('start', start_payload)
    context_hits = _prepare_context(chat_id, params, meta, user_text)
    metadata_blob = _build_metadata(context_hits)
    composed_system_prompt = _resolve_system_prompt_text(chat_id, params)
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

    payload = _build_payload(
        user_text,
        params,
        system_prompt=composed_system_prompt,
        context_hits=context_hits,
    )
    payload["stream"] = True
    payload["messages"] = _prepend_system(payload["messages"], composed_system_prompt)
    async for chunk in _stream_proxy(
        chat_id,
        assistant_id,
        user_text,
        params,
        meta,
        context_hits,
        metadata_blob,
        request_id,
        payload,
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
    use_stub = _should_use_stub(params)
    meta['_model_meta'] = _resolve_model_meta(params, meta, forced_stub=use_stub)
    if use_stub:
        text = _stub_completion(user_text)
        _save_assistant(assistant_id, text, None)
        _record_metrics(chat_id, meta, started, 0.0, 1, len(text), 'stub', 'embedded-stub', 0)
        return text

    context_hits = _prepare_context(chat_id, params, meta, user_text)
    metadata_blob = _build_metadata(context_hits)
    composed_system_prompt = _resolve_system_prompt_text(chat_id, params)
    if MODE == "embedded":
        text = "".join(_embedded_generator(user_text))
        _save_assistant(assistant_id, text, metadata_blob)
        _record_metrics(chat_id, meta, started, 0.0, 1, len(text), 'stop', 'embedded-sync', 0)
        return text

    payload = _build_payload(
        user_text,
        params,
        system_prompt=composed_system_prompt,
        context_hits=context_hits,
    )
    payload["stream"] = False
    payload["messages"] = _prepend_system(payload["messages"], composed_system_prompt)

    async with httpx.AsyncClient(timeout=httpx.Timeout(NOMIS_TIMEOUT)) as client:
        _log_message_preview(payload.get("messages") or [], label="sync")
        async with client.stream("POST", f"{LLM_URL}/chat/completions", json=payload) as response:
            response.raise_for_status()
            text_chunks = []
            async for line in response.aiter_lines():
                if not line or line.startswith(":"):
                    continue
                if line.startswith("data:"):
                    data = json.loads(line[5:].strip())
                    delta = (
                        data.get("choices", [{}])[0]
                        .get("delta", {})
                        .get("content", "")
                    )
                    text_chunks.append(delta)
            text = "".join(text_chunks)

        _save_assistant(assistant_id, text, metadata_blob)
        _record_metrics(
            chat_id,
            meta,
            started,
            0.0,
            1,
            len(text),
            'stop',
            'stream-proxy',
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


def _resolve_model_meta(
    params: Dict[str, Any],
    meta: Dict[str, Any],
    *,
    forced_stub: bool = False,
) -> Dict[str, Any]:
    backend = meta.get('backend')
    backend_profile = meta.get('backend_profile') or meta.get('backend_label')
    requested = str(params.get('model') or meta.get('model') or NOMIS_MODEL)
    model_id = str(meta.get('model_id') or params.get('model_id') or requested)
    model_label = meta.get('model_label') or backend_profile or backend or model_id
    if forced_stub:
        model_id = 'nomis-stub'
        model_label = meta.get('model_label') or backend_profile or backend or 'nomis-stub'
    return {
        'model': model_id,
        'model_id': model_id,
        'model_label': model_label,
        'backend': backend,
        'backend_profile': backend_profile,
    }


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
    payload: dict,
) -> AsyncIterator[bytes]:
    """Stream responses from LLM via HTTPX SSE-compatible proxy."""
    _set_status(assistant_id, "streaming")
    url = f"{LLM_URL}/chat/completions"
    started = time.monotonic()
    accumulator: list[str] = []
    chunk_count = 0
    char_count = 0
    upstream_status = "n/a"

    cancel_flag = await _get_flag(request_id)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(NOMIS_TIMEOUT)) as client:
            async with client.stream("POST", url, json=payload) as response:
                response.raise_for_status()
                upstream_status = str(response.status_code)
                _upstream_closers[request_id] = response.aclose
                async for line in response.aiter_lines():
                    if cancel_flag.is_set():
                        _set_status(assistant_id, 'cancelled')
                        yield sse_event(
                            'cancelled',
                            _cancelled_payload(
                                request_id=request_id,
                                message_id=assistant_id,
                                chat_id=chat_id,
                            ),
                        )
                        _record_metrics(
                            chat_id,
                            meta,
                            started,
                            None,
                            chunk_count,
                            char_count,
                            'cancelled',
                            upstream_status,
                            0,
                        )
                        return
                    if not line or line.startswith(":"):
                        continue
                    if line.startswith("data:"):
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            obj = json.loads(data)
                            delta = obj.get("choices", [{}])[0].get("delta", {}).get("content", "")
                            if delta:
                                accumulator.append(delta)
                                char_count += len(delta)
                                yield sse_event(
                                    "chunk",
                                    {
                                        "request_id": request_id,
                                        "seq": chunk_count,
                                        "delta": delta,
                                    },
                                )
                                chunk_count += 1
                        except json.JSONDecodeError:
                            pass
                _upstream_closers.pop(request_id, None)
                text = "".join(accumulator)
                metadata = metadata_blob or _build_metadata(context_hits)
                _save_assistant(assistant_id, text, metadata)
                _set_status(assistant_id, "ok")
                yield sse_event(
                    "done",
                    {
                        "request_id": request_id,
                        "status": "ok",
                        "message_id": assistant_id,
                        "finish_reason": "stop",
                        "chat_id": chat_id,
                    },
                )
                _record_metrics(
                    chat_id,
                    meta,
                    started,
                    None,
                    chunk_count,
                    char_count,
                    "stop",
                    upstream_status,
                    0,
                )
                try:
                    with get_session() as session:
                        safe_add_dialogue_event(
                            session,
                            conversation_id=str(chat_id),
                            speaker="assistant",
                            content=text,
                            meta={
                                "message_id": assistant_id,
                                "request_id": request_id,
                                "model": meta.get('_model_meta'),
                                "metrics": {
                                    "duration_ms": int((time.monotonic() - started) * 1000),
                                    "chunks": chunk_count,
                                    "chars": char_count,
                                },
                                "source": {"service": "llm.stream_proxy", "stream": True},
                            },
                        )
                except Exception:  # pragma: no cover - logging only
                    logger.exception("continuum: failed to write dialogue_event for assistant (stream)")
    except Exception as e:  # pragma: no cover - network interaction
        logger.exception("stream_proxy failed: %s", e)
        yield sse_event(
            "error",
            _error_payload(request_id=request_id, code="STREAM_PROXY_ERROR", message=str(e)),
        )
        _set_status(assistant_id, "error")
    finally:
        _cleanup_request(request_id)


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
            _set_status(assistant_id, 'cancelled')
            yield sse_event(
                'cancelled',
                _cancelled_payload(
                    request_id=request_id,
                    message_id=assistant_id,
                    chat_id=chat_id,
                ),
            )
            _record_metrics(chat_id, meta, start, ttfb, chunk_count, char_count, 'cancelled', 'embedded', 0)
            _cleanup_request(request_id)
            return
        accumulator.append(delta)
        char_count += len(delta)
        if ttfb is None:
            ttfb = time.monotonic() - start
        yield sse_event(
            'chunk',
            {
                'request_id': request_id,
                'seq': chunk_count,
                'delta': delta,
            },
        )
        chunk_count += 1
    text = "".join(accumulator)
    _save_assistant(assistant_id, text, metadata_blob or _build_metadata(context_hits), status='ok')
    _set_status(assistant_id, 'ok')
    yield sse_event(
        'done',
        {
            'request_id': request_id,
            'status': 'ok',
            'message_id': assistant_id,
            'finish_reason': 'stop',
            'chat_id': chat_id,
        },
    )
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


def _memory_snippets_from_hits(context_hits: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not context_hits:
        return []
    snippets: list[dict[str, Any]] = []
    for hit in context_hits:
        snippets.append(
            {
                "source": hit.get("filename") or hit.get("source") or hit.get("path") or "context",
                "summary": hit.get("highlight") or hit.get("snippet") or hit.get("content") or "",
                "score": hit.get("score"),
            }
        )
    return snippets


def _build_payload(
    user_text: str,
    params: Dict[str, Any],
    *,
    system_prompt: str | None = None,
    context_hits: list[dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    raw_messages = params.get("messages")
    messages: list[dict] = []
    if isinstance(raw_messages, list):
        for item in raw_messages:
            if isinstance(item, dict) and item.get("role") and item.get("content") is not None:
                messages.append({"role": item["role"], "content": item.get("content", "")})
    messages.append({"role": "user", "content": user_text})
    base_system_prompt = system_prompt if system_prompt is not None else params.get("system")
    adapter_prompt = subject_adapter.compose_prompt(
        base_system_prompt or BASE_SYSTEM_PROMPT,
        user_text,
        _memory_snippets_from_hits(context_hits),
        naura=params.get("naura"),
    )
    messages = _prepend_system(messages, adapter_prompt)
    return {
        "model": params.get("model", NOMIS_MODEL),
        "messages": messages,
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
    model_meta: Dict[str, Any] | None = None,
) -> None:
    model_meta = model_meta or meta.get('_model_meta') or {}
    model_value = (
        model_meta.get('model_id')
        or model_meta.get('model')
        or meta.get('model_id')
        or meta.get('model')
        or NOMIS_MODEL
    )
    backend = model_meta.get('backend') or meta.get('backend')
    backend_profile = model_meta.get('backend_profile') or meta.get('backend_profile')
    model_label = (
        model_meta.get('model_label')
        or meta.get('model_label')
        or backend_profile
        or backend
        or model_value
    )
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
            'model': model_value,
            'model_id': model_meta.get('model_id') or meta.get('model_id'),
            'model_label': model_label,
            'backend': backend,
            'backend_profile': backend_profile,
        }
    )
