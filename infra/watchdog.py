#!/usr/bin/env python3
"""Simple watchdog that probes core HTTP endpoints.

Exits with code 0 when both checks succeed, otherwise 1.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from typing import Tuple

BASE_URL = os.getenv("WATCHDOG_BASE_URL", "http://127.0.0.1:8090")
TIMEOUT = float(os.getenv("WATCHDOG_TIMEOUT", "5"))


def _request(path: str, *, method: str = "GET", data: bytes | None = None) -> Tuple[int, bytes]:
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # nosec B310 (local call)
        return resp.status, resp.read()


def check_models_health() -> None:
    status, payload = _request("/models/health")
    if status != 200:
        raise RuntimeError(f"/models/health returned HTTP {status}")
    body = json.loads(payload.decode("utf-8"))
    if not body.get("ok"):
        raise RuntimeError(f"/models/health responded with payload={body}")
    print("[watchdog] /models/health ok")


def check_memory_reindex() -> None:
    status, payload = _request("/memory/reindex", method="POST", data=b"{}")
    if status != 200:
        raise RuntimeError(f"/memory/reindex returned HTTP {status}")
    body = json.loads(payload.decode("utf-8"))
    if not body.get("ok", True):
        raise RuntimeError(f"/memory/reindex responded with payload={body}")
    print("[watchdog] /memory/reindex ok")


def main() -> int:
    try:
        check_models_health()
        check_memory_reindex()
    except Exception as exc:
        print(f"[watchdog] FAILURE: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
