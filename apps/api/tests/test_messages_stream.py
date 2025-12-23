import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'apps/api'))

from apps.api.app.main import app

client = TestClient(app)


def test_sync_message_create(monkeypatch):
    resp = client.post('/api/chats', json={'title': 'Test chat'})
    print('create chat', resp.status_code, resp.text)
    data = resp.json()
    assert resp.status_code == 200, data
    chat_id = data['id']
    resp = client.post(f'/api/chats/{chat_id}/messages?sync=1', json={'content': 'ping'})
    assert resp.status_code == 200
    data = resp.json()
    assert data['role'] == 'assistant'
