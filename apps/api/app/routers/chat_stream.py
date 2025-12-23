"""Minimal chat streaming endpoint for SSE regression tests."""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel


router = APIRouter(prefix="/api/chat", tags=["chat-stream"])


class ChatStreamRequest(BaseModel):
    text: str


def _sse_event(event: str, payload: dict[str, str]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")


async def _stream_events(text: str) -> AsyncIterator[bytes]:
    preview = text.strip() or "..."
    # emit a couple of chunks to satisfy the test helper
    yield _sse_event("chunk", {"delta": preview[: max(1, len(preview) // 2)]})
    await asyncio.sleep(0)
    yield _sse_event("chunk", {"delta": preview[max(1, len(preview) // 2):]})
    await asyncio.sleep(0)
    yield _sse_event("done", {"text": preview})


@router.post("/stream")
async def chat_stream(payload: ChatStreamRequest) -> StreamingResponse:
    """Return a small SSE stream with two chunks and a done event."""

    generator = _stream_events(payload.text)
    return StreamingResponse(generator, media_type="text/event-stream")

