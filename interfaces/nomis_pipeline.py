# interfaces/nomis_pipeline.py — пример учёта params
from collections.abc import AsyncIterator


async def stream_chunks(text: str, route: str, params: dict | None = None) -> AsyncIterator[str]:
    # пример: params.get('temperature'), params.get('top_p'), ...
    # async for part in your_llm.generate_stream(text, route=route, **mapped_params):
    #     yield part
    # Временный stub: по словам, с пробелом
    for w in text.split():
        yield w + " "
