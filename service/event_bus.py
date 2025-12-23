"""Async event bus for Nomis 2.0 subsystems."""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Dict

_EVENT_QUEUE: asyncio.Queue[Dict[str, Any]] = asyncio.Queue()


async def publish(event: Dict[str, Any]) -> None:
    """Publish an event to the shared queue."""

    await _EVENT_QUEUE.put(event)


async def consume() -> AsyncIterator[Dict[str, Any]]:
    """Yield events as they arrive."""

    while True:
        event = await _EVENT_QUEUE.get()
        yield event
        _EVENT_QUEUE.task_done()


__all__ = ["publish", "consume"]
