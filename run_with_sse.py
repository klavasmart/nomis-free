try:
    from agent_server import app
except Exception:
    # запасной вариант, если agent_server недоступен
    from fastapi import FastAPI

    app = FastAPI()

import asyncio
import json
import time

from fastapi import Request
from starlette.responses import StreamingResponse


def with_sse_controls(
    source, heartbeat_sec: float = 5.0, flush_chars: int = 200, hard_timeout: float = 8.0
):
    async def _gen():
        last = time.monotonic()
        buf = ""
        try:
            async with asyncio.timeout(hard_timeout):
                async for chunk in source:
                    if isinstance(chunk, (dict, list)):
                        chunk = json.dumps(chunk, ensure_ascii=False)
                    else:
                        chunk = str(chunk)

                    buf += chunk
                    now = time.monotonic()

                    # авто-flush при накоплении ≥ flush_chars
                    if len(buf) >= flush_chars:
                        yield f"data: {buf}\n\n"
                        buf = ""
                        last = now
                    # heartbeat каждые ~heartbeat_sec
                    elif now - last >= heartbeat_sec:
                        yield ":\n\n"
                        last = now

                if buf:
                    yield f"data: {buf}\n\n"
                yield "event: end\ndata: ok\n\n"
        except TimeoutError:
            yield "event: error\ndata: timeout\n\n"

    return _gen()


@app.post("/process/sse")
async def process_sse(req: Request):
    # демо-источник — замени на свой генератор при интеграции
    async def src():
        for i in range(100):
            await asyncio.sleep(0.05)
            yield f"chunk-{i} "

    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    }
    return StreamingResponse(
        with_sse_controls(src(), heartbeat_sec=5.0,
                          flush_chars=200, hard_timeout=8.0),
        media_type="text/event-stream",
        headers=headers,
    )
