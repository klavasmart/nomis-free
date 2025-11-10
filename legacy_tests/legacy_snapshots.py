# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import json
from copy import deepcopy
from pathlib import Path

import pytest

httpx = pytest.importorskip("httpx")

pytestmark = pytest.mark.contract

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


def _scrub_ready(payload: dict) -> dict:
    data = deepcopy(payload)
    data.pop("took_ms", None)
    data.pop("degraded", None)
    data.pop("faiss_lag_entries", None)
    basics = data.get("basics", {})
    basics.pop("ts", None)
    basics.pop("message_count", None)
    checks = data.get("checks", {})
    for name, info in list(checks.items()):
        if name in {"llm_nomis", "llm_coder", "faiss_sync"}:
            checks.pop(name, None)
            continue
        if not isinstance(info, dict):
            continue
        cleaned = {k: info[k] for k in ("ok", "required") if k in info}
        if "in_sync" in info:
            cleaned["in_sync"] = info["in_sync"]
        checks[name] = cleaned
    return data


def _scrub_process(payload: dict) -> dict:
    data = deepcopy(payload)
    data.pop("session_id", None)
    return data


def _load_golden(name: str) -> dict:
    path = GOLDEN_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


def test_ready_matches_golden_snapshot(web):
    response = httpx.get(f"{web}/ready", timeout=10)
    response.raise_for_status()
    actual = _scrub_ready(response.json())
    golden = _scrub_ready(_load_golden("ready.json"))
    assert actual == golden


def test_process_ping_matches_golden_snapshot(web):
    response = httpx.post(f"{web}/process", json={"text": "ping"}, timeout=10)
    response.raise_for_status()
    actual = _scrub_process(response.json())
    golden = _scrub_process(_load_golden("process_ping.json"))
    assert actual == golden
