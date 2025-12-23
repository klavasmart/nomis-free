import asyncio
import json
import uuid

import pytest

from apps.api.app.services import llm as llm_service
from tests.helpers_sse import iter_sse_lines


def _parse_sse_chunks(chunks):
    buffer = "".join(chunk.decode("utf-8") for chunk in chunks)
    # Preserve trailing blanks so iter_sse_lines flushes events
    lines = buffer.split("\n")
    return list(iter_sse_lines(lines))


def test_sse_stream_contract_sequence(monkeypatch):
    chat_id = str(uuid.uuid4())
    assistant_id = str(uuid.uuid4())
    request_id = f"req_{assistant_id}"

    async def stub_stream(chat_id, assistant_id, user_text, params, meta):
        yield llm_service.sse_event(
            'start',
            {
                'message_id': assistant_id,
                'request_id': request_id,
                'chat_id': chat_id,
            },
        )
        yield llm_service.sse_event(
            'chunk',
            {
                'request_id': request_id,
                'seq': 0,
                'delta': 'chunk-0',
            },
        )
        llm_service._set_status(assistant_id, 'ok')
        yield llm_service.sse_event(
            'done',
            {
                'request_id': request_id,
                'status': 'ok',
                'message_id': assistant_id,
                'finish_reason': 'stop',
                'chat_id': chat_id,
            },
        )

    async def run_stream():
        return [chunk async for chunk in stub_stream(chat_id, assistant_id, "привет", {}, {})]

    chunks = asyncio.run(run_stream())
    events = _parse_sse_chunks(chunks)
    assert events, "no SSE events parsed"
    assert events[0][0] == 'start'
    chunk_seqs = [payload.get('seq') for event, payload in events if event == 'chunk']
    assert chunk_seqs == sorted(chunk_seqs)
    terminal = events[-1][0]
    assert terminal == 'done'
    payload = events[-1][1]
    assert payload.get('status') == 'ok'
    assert payload.get('message_id') == assistant_id


def test_sse_stream_cancel_event():
    chat_id = str(uuid.uuid4())
    assistant_id = str(uuid.uuid4())
    request_id = f"req_{assistant_id}"

    async def cancellable_stream(chat_id, assistant_id, user_text, params, meta):
        flag = await llm_service._get_flag(request_id)  # type: ignore[attr-defined]
        yield llm_service.sse_event(
            'start',
            {
                'message_id': assistant_id,
                'request_id': request_id,
                'chat_id': chat_id,
            },
        )
        while True:
            if flag.is_set():
                llm_service._set_status(assistant_id, 'cancelled')
                yield llm_service.sse_event(
                    'cancelled',
                    {
                        'request_id': request_id,
                        'status': 'cancelled',
                        'message_id': assistant_id,
                        'chat_id': chat_id,
                    },
                )
                return
            yield llm_service.sse_event(
                'chunk',
                {
                    'request_id': request_id,
                    'seq': 0,
                    'delta': 'chunk',
                },
            )
            await asyncio.sleep(0.01)

    async def produce_events():
        chunks = []
        async for chunk in cancellable_stream(chat_id, assistant_id, "stop", {}, {}):
            chunks.append(chunk)
            events = _parse_sse_chunks(chunks)
            if events and events[-1][0] == 'cancelled':
                return events

    async def trigger_cancel():
        await asyncio.sleep(0.02)
        await llm_service.cancel_request(request_id)

    async def run_cancel_pair():
        return await asyncio.gather(produce_events(), trigger_cancel())

    stream_events, _ = asyncio.run(run_cancel_pair())
    assert stream_events[0][0] == 'start'
    assert stream_events[-1][0] == 'cancelled'
