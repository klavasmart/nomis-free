# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import os
import time

import requests

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8090")
AGENT = f"{BASE_URL}/agent"


def _post(op):
    r = requests.post(AGENT, json={"ops": [op]}, timeout=30)
    r.raise_for_status()
    return r.json()


def test_add_and_find_marker():
    ts = str(int(time.time()))
    marker = f"pytest_marker_{ts} alpha beta gamma"
    _post({"tool": "mem_code_add", "scope": "pytest",
          "text": marker, "meta": {"source": "pytest"}})
    j = _post({"tool": "mem_code_search", "q": "alpha OR gamma", "k": 10})
    hits = []
    for step in j.get("steps", []):
        res = step.get("result", {})
        hits.extend(res.get("hits", []))
    assert any(marker in h.get("text", "")
               for h in hits), "Marker not found via FTS5 search"


def test_phrase_search_architecture():
    j = _post({"tool": "mem_code_search", "q": '"ARCHITECTURE"', "k": 5})
    hits = []
    for step in j.get("steps", []):
        res = step.get("result", {})
        hits.extend(res.get("hits", []))
    assert len(hits) >= 1
