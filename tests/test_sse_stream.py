import pytest
from starlette.testclient import TestClient

from tests.helpers_sse import iter_sse_lines


@pytest.mark.integration
def test_sse_stream_returns_chunks_and_done(fastapi_app):
    client = TestClient(fastapi_app)
    with client.stream("POST", "/api/chat/stream", json={"text": "привет"}) as response:
        assert response.status_code == 200
        events = []
        for event, data in iter_sse_lines(response.iter_lines()):
            events.append(event)
            if event == "done":
                assert "text" in data
                break
    assert "chunk" in events
    assert "done" in events
