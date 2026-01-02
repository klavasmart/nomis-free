"""Bridge between FastAPI routers and the core conversation engine."""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Dict, Iterable, Mapping

from service import conversation_engine

_Handle = conversation_engine.ConversationHandle

_REGISTRY: dict[str, _Handle] = {}


def _resolve_chat_id(chat: Any) -> str:
    if isinstance(chat, Mapping):
        for key in ("id", "chat_id", "uuid"):
            value = chat.get(key)
            if value:
                return str(value)
    return str(chat)


def _resolve_channel(meta: Mapping[str, Any] | None) -> str:
    if isinstance(meta, Mapping):
        value = meta.get("channel")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "http_sync"


def _bootstrap_handle(
    chat: Any,
    *,
    channel: str,
    meta: Mapping[str, Any] | None,
) -> _Handle:
    chat_meta: Dict[str, Any] = {"channel": channel}
    if isinstance(meta, Mapping):
        chat_meta.update({k: v for k, v in meta.items() if k not in {"attachments"}})
    if isinstance(chat, Mapping):
        system_prompt = chat.get("system_prompt")
        if system_prompt:
            chat_meta.setdefault("system_prompt", system_prompt)
        chat_meta.setdefault("chat_id", _resolve_chat_id(chat))
    handle, _ = conversation_engine.start_conversation(
        architect_id=None,
        channel=channel,
        meta=chat_meta,
    )
    handle.meta.setdefault("chat_id", _resolve_chat_id(chat))
    return handle


def _ensure_handle(chat: Any, *, meta: Mapping[str, Any] | None) -> _Handle:
    chat_id = _resolve_chat_id(chat)
    handle = _REGISTRY.get(chat_id)
    channel = _resolve_channel(meta)
    if handle is None:
        handle = _bootstrap_handle(chat, channel=channel, meta=meta)
        _REGISTRY[chat_id] = handle
    else:
        handle.meta.setdefault("chat_id", chat_id)
        handle.meta.setdefault("channel", channel)
    return handle


def reset_registry() -> None:
    _REGISTRY.clear()


def process_sync_message(
    chat: Any,
    text: str,
    *,
    params: Mapping[str, Any] | None = None,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    handle = _ensure_handle(chat, meta=meta)
    merged_meta: Dict[str, Any] = {}
    if isinstance(meta, Mapping):
        merged_meta.update(meta)
    if isinstance(params, Mapping):
        merged_meta.setdefault("params", dict(params))
        if params.get("naura_mode"):
            merged_meta.setdefault("naura_mode", params.get("naura_mode"))
        if params.get("naura_force_deep"):
            merged_meta.setdefault("naura_force_deep", params.get("naura_force_deep"))
    channel = merged_meta.get("channel") or handle.meta.get("channel") or "http_sync"
    reply = conversation_engine.handle_message(
        handle,
        text,
        channel=channel,
        meta=merged_meta,
    )
    if isinstance(reply, dict):
        fallback = reply.get("text") or reply.get("reply") or ""
        reply.setdefault("text_for_architect", fallback)
    return reply


def _chunk_text(text: str, chunk_size: int = 256) -> Iterable[str]:
    stripped = text.strip()
    if not stripped:
        return []
    return [stripped[i : i + chunk_size] for i in range(0, len(stripped), chunk_size)]


async def stream_message(
    chat: Any,
    text: str,
    *,
    params: Mapping[str, Any] | None = None,
    meta: Mapping[str, Any] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    loop = asyncio.get_running_loop()
    reply = await loop.run_in_executor(
        None,
        lambda: process_sync_message(chat, text, params=params, meta=meta),
    )
    content = (
        reply.get("text_for_architect")
        or reply.get("text")
        or reply.get("reply")
        or ""
    )
    for chunk in _chunk_text(content):
        yield {"delta": chunk}


__all__ = ["process_sync_message", "stream_message", "reset_registry"]
