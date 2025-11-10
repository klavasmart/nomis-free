from __future__ import annotations

import requests

SYNC_HEADERS = {'Accept': 'application/json', 'X-Force-Sync': '1'}


def _create_chat(base: str) -> str:
    resp = requests.post(base + '/api/chats', json={'title': 'tmp'}, timeout=2)
    resp.raise_for_status()
    return resp.json()['id']


def test_messages_sync_stub_ok(live_api):
    base = live_api['base']
    chat_id = _create_chat(base)

    payload = {'content': 'hello world', 'params': {'engine': 'stub'}}
    resp = requests.post(
        f"{base}/api/chats/{chat_id}/messages?sync=1",
        headers=SYNC_HEADERS,
        json=payload,
        timeout=3,
    )
    resp.raise_for_status()
    data = resp.json()
    assert data['role'] == 'assistant'
    assert data['status'] == 'ok'
    assert isinstance(data['content'], str)
    assert data['content']
    assert data['request_id']

    history = requests.get(f"{base}/api/chats/{chat_id}/messages", timeout=2)
    history.raise_for_status()
    messages = history.json()
    assert len(messages) == 2
    assert messages[-1]['id'] == data['id']
    assert messages[-1]['status'] == 'ok'


def test_retrieve_minimal(live_api):
    base = live_api['base']
    chat_id = _create_chat(base)

    resp = requests.get(
        f"{base}/api/chats/{chat_id}/retrieve",
        params={'q': 'test', 'k': 3},
        timeout=2,
    )
    resp.raise_for_status()
    assert isinstance(resp.json(), list)
