# service/llm.py
"""
Nomis LLM adapter — async gateway to llama.cpp server (stream + sync helpers).
"""

import os
import json
import aiohttp
import asyncio
from datetime import datetime
from typing import Any, AsyncIterator

from llm_engine import runner as llm_runner
from apps.api.app.core.db import get_connection

llm = llm_runner

LLM_API_URL = os.getenv("LLM_API_URL", "http://127.0.0.1:8010/v1/completions")
DEFAULT_MODEL = os.getenv("NOMIS_MODEL", "nomis")
NOMIS_LLM_API = os.getenv("NOMIS_LLM_API", "http://127.0.0.1:8010/v1/completions")
NOMIS_LLM_TIMEOUT = float(os.getenv("NOMIS_LLM_TIMEOUT", 90))


def _sse_event(event: str, payload: dict) -> bytes:
    return (f"event: {event}\n" f"data: {json.dumps(payload, ensure_ascii=False)}\n\n").encode("utf-8")


def _persist_stream_result(message_id: str, content: str) -> None:
    with get_connection() as conn:
        now = datetime.utcnow().isoformat()
        conn.execute(
            "UPDATE messages SET status=?, content=?, created_at=? WHERE id=?",
            ("ok", content.strip(), now, message_id),
        )
        conn.commit()


def _update_status(message_id: str, status: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE messages SET status=? WHERE id=?",
            (status, message_id),
        )
        conn.commit()


async def generate_stream(chat_id: str, message_id: str, content: str, params: dict, meta: dict):
    """
    Устойчивый SSE-стрим с защитой от невалидных чанков.
    """
    headers = {"Content-Type": "application/json"}
    payload = {
        "model": DEFAULT_MODEL,
        "stream": True,
        "prompt": content,
        "temperature": params.get("temperature", 0.7),
        "max_tokens": params.get("max_tokens", 256),
    }

    full_text = ""
    start_payload = {
        "message_id": message_id,
        "chat_id": chat_id,
        "request_id": meta.get("request_id"),
    }
    yield _sse_event("start", start_payload)

    timeout = aiohttp.ClientTimeout(total=None)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(LLM_API_URL, headers=headers, json=payload) as resp:
                if resp.status >= 400:
                    detail = await resp.text()
                    yield _sse_event("error", {"detail": detail})
                    _update_status(message_id, "error")
                    return

                buffer = ""
                done = False
                async for chunk in resp.content.iter_chunked(1024):
                    buffer += chunk.decode("utf-8", "ignore")
                    while True:
                        idx = buffer.find("\n")
                        if idx == -1:
                            break
                        line, buffer = buffer[:idx], buffer[idx + 1:]
                        line = line.strip()
                        if not line or not line.startswith("data: "):
                            continue
                        data = line[6:].strip()
                        if data in ("", "null", "None"):
                            continue
                        if data == "[DONE]":
                            yield _sse_event("done", {"message_id": message_id, "finish_reason": "stop"})
                            done = True
                            break
                        try:
                            obj = json.loads(data)
                        except json.JSONDecodeError:
                            yield _sse_event("error", {"detail": "bad_upstream_chunk"})
                            continue
                        delta = (obj.get("choices") or [{}])[0].get("text")
                        if not delta or not isinstance(delta, str):
                            continue
                        full_text += delta
                        yield _sse_event("chunk", {"delta": delta})
                    if done:
                        break
    except Exception as exc:
        yield _sse_event("error", {"detail": str(exc)})
        _update_status(message_id, "error")
        return

    _persist_stream_result(message_id, full_text)


async def async_generate(prompt: str, *, stream: bool = False, **kwargs: Any) -> AsyncIterator[str] | str:
    """Unified async call to the configured LLM backend."""

    if stream:
        return await llm_runner.async_generate(prompt, stream=True, **kwargs)

    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=NOMIS_LLM_TIMEOUT)
        ) as session:
            payload = {
                "model": DEFAULT_MODEL,
                "prompt": prompt,
                "max_tokens": 256,
            }
            async with session.post(NOMIS_LLM_API, json=payload) as resp:
                if resp.status != 200:
                    text = await resp.text()
                    return f"[error:llm_backend_{resp.status}:{text[:60]}]"
                data = await resp.json()
                choices = data.get("choices") or []
                if choices:
                    text = (choices[0].get("text") or "").strip()
                    return text or "[error:empty_llm_response]"
                return "[error:empty_llm_response]"
    except asyncio.TimeoutError:
        return "[error:timed out]"
    except Exception:
        return await llm_runner.async_generate(prompt, stream=False, **kwargs)


async def generate_sync(chat_id: str, message_id: str, content: str, params: dict, meta: dict):
    """Non-streaming variant for CLI/curl use."""
    headers = {"Content-Type": "application/json"}
    payload = {
        "model": DEFAULT_MODEL,
        "stream": False,
        "messages": [
            {"role": "user", "content": content},
        ],
        "temperature": params.get("temperature", 0.7),
    }

    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=90)
    ) as session:
        async with session.post(LLM_API_URL, json=payload) as resp:
            resp.raise_for_status()
            obj = await resp.json()
        text = obj["choices"][0]["message"]["content"]

    with get_connection() as conn:
        conn.execute(
            "UPDATE messages SET status=?, content=? WHERE id=?",
            ("ok", text, message_id),
        )
        conn.commit()
