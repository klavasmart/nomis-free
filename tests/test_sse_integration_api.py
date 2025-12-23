import pytest
from starlette.testclient import TestClient

from apps.api.app.services import llm as llm_service
from tests.helpers_sse import iter_sse_lines


@pytest.mark.integration
def test_api_stream_persists(monkeypatch, fastapi_app):
    monkeypatch.setenv("MODE", "embedded")

    async def stub_stream(chat_id, assistant_id, user_text, params, meta):
        request_id = meta.get('request_id') or assistant_id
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
                'delta': 'streaming answer',
            },
        )
        llm_service._save_assistant(assistant_id, 'streaming answer', None)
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
        llm_service._cleanup_request(request_id)  # type: ignore[attr-defined]

    monkeypatch.setattr(llm_service, 'stream_response', stub_stream)

    with TestClient(fastapi_app) as client:
        chat_id = client.post("/api/chats", json={"title": "integration"}).json()["id"]
        events = []
        with client.stream(
            "POST",
            f"/api/chats/{chat_id}/messages",
            json={"content": "привет"},
            headers={"Accept": "text/event-stream"},
        ) as response:
            assert response.status_code == 200
            for event, payload in iter_sse_lines(response.iter_lines()):
                events.append((event, payload))
                if event in {"done", "error", "cancelled"}:
                    break

        assert events and events[0][0] == 'start'
        assert events[-1][0] == 'done'
        detail = client.get(f"/api/chats/{chat_id}").json()
        assistant_messages = [m for m in detail['messages'] if m['role'] == 'assistant']
        assert assistant_messages
        assert assistant_messages[-1]['status'] == 'ok'
