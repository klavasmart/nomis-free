from __future__ import annotations

import requests

from apps.api.app.services.files import ingest_bytes

SYNC_HEADERS = {'Accept': 'application/json', 'X-Force-Sync': '1'}


def _create_chat(base: str) -> str:
    resp = requests.post(base + '/api/chats', json={'title': 'search'}, timeout=2)
    resp.raise_for_status()
    return resp.json()['id']


def test_search_and_tools_flow(live_api):
    base = live_api['base']
    chat_id = _create_chat(base)

    resp = requests.post(
        f"{base}/api/chats/{chat_id}/messages?sync=1",
        headers=SYNC_HEADERS,
        json={'content': 'Файл про котов', 'attachments': [], 'params': {'engine': 'stub'}},
        timeout=3,
    )
    resp.raise_for_status()

    search = requests.get(
        f"{base}/api/chats/{chat_id}/search",
        params={'q': 'котов'},
        timeout=2,
    )
    search.raise_for_status()

    text_data = b"Nomis test"
    chunk_size = 100
    ingest = ingest_bytes(
        text_data,
        filename='note.txt',
        mime='text/plain',
        chat_id=chat_id,
        chunk=chunk_size,
        overlap=20,
    )
    file_id = ingest.file_id

    read = requests.post(
        base + '/api/tools/files.read',
        json={'chat_id': chat_id, 'file_ids': [file_id], 'chunk': chunk_size, 'overlap': 20},
        timeout=3,
    )
    read.raise_for_status()
    chunks = read.json().get('chunks') or []
    assert chunks and 'Nomis' in chunks[0]['text']

    browse = requests.post(
        base + '/api/tools/browse',
        json={'query': 'docs', 'url': 'https://example.com'},
        timeout=2,
    )
    browse.raise_for_status()

    metrics = requests.get(base + '/api/metrics', timeout=2)
    metrics.raise_for_status()

    assert requests.get(base + '/api/health/live', timeout=2).json()['ok']
    assert requests.get(base + '/api/health/ready', timeout=2).json()['ok']
