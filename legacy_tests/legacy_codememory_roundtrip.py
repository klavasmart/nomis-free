# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import time

import requests


def _agent(web, op, timeout=30):
    r = requests.post(f"{web}/agent", json={"ops": [op]}, timeout=timeout)
    r.raise_for_status()
    return r.json()


def test_add_and_phrase_search(web):
    ts = str(int(time.time()))
    marker = f"pytest_marker_{ts} alpha beta gamma"
    add = _agent(
        web,
        {"tool": "mem_code_add", "scope": "pytest",
            "text": marker, "meta": {"source": "pytest"}},
    )
    assert add.get("ok") is True

    search_or = _agent(web, {"tool": "mem_code_search",
                       "q": "alpha OR gamma", "k": 5})
    search_ph = _agent(web, {"tool": "mem_code_search",
                       "q": '"ARCHITECTURE"', "k": 5})

    def _hits(j):
        hits = []
        for s in j.get("steps", []):
            hits.extend(s.get("result", {}).get("hits", []))
        return hits

    hits_or = _hits(search_or)
    hits_ph = _hits(search_ph)

    assert any("alpha" in (h.get("text") or "") for h in hits_or)
    assert len(hits_ph) >= 1
