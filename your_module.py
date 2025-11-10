import asyncio
from collections.abc import AsyncIterator

from fastapi import Request


async def your_async_generator(req: Request) -> AsyncIterator[str]:
    try:
        payload = await req.json()
    except Exception:
        payload = {}
    # можно отдавать dict/str/bytes — всё сериализуется
    yield {"phase": "start", "echo": payload}
    for i in range(5):
        await asyncio.sleep(0.4)
        yield f"tick-{i} "
    yield {"done": True}
