"""Health endpoints for Nomis Web."""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Iterable

import httpx
from fastapi import APIRouter

router = APIRouter(tags=["health"])


def _read_env() -> dict:
    db_path = os.getenv("SQLITE_DB")
    if not db_path:
        db_url = os.getenv("DATABASE_URL") or os.getenv("NOMIS_WEB_DATABASE_URL")
        if db_url and db_url.startswith("sqlite:///"):
            db_path = db_url.replace("sqlite:///", "", 1)
        else:
            db_path = str(Path("storage/nomis_web.db").resolve())
    return {
        "mode": (os.getenv("READINESS_MODE", "light") or "light").lower(),
        "db_path": db_path,
        "db_timeout_ms": int(os.getenv("READINESS_DB_TIMEOUT_MS", "100")),
        "check_fs": os.getenv("READINESS_CHECK_FS", "1") not in {"0", "false", "False"},
        "fs_paths": [
            os.getenv("STORAGE_DIR", "storage"),
            os.getenv("FILES_DIR", "storage/files"),
            os.getenv("LOGS_DIR", "logs"),
        ],
        "llm_url": (os.getenv("LLM_URL", "http://127.0.0.1:8010/v1") or "").rstrip("/"),
        "llm_model": os.getenv("NOMIS_MODEL", "nomis"),
    }


def _check_db_fast(path: str, timeout_ms: int) -> tuple[bool, str | None]:
    if not path:
        return False, "db path missing"
    try:
        conn = sqlite3.connect(path, timeout=timeout_ms / 1000.0, check_same_thread=False)
        try:
            conn.execute("SELECT 1;").fetchone()
        finally:
            conn.close()
        return True, None
    except Exception as exc:  # pragma: no cover - defensive
        return False, str(exc)


def _ensure_paths(paths: Iterable[str]) -> tuple[bool, list[str]]:
    missing: list[str] = []
    for raw in paths:
        path = Path(raw)
        path.mkdir(parents=True, exist_ok=True)
        if not os.access(path, os.R_OK | os.W_OK):
            missing.append(str(path))
    return len(missing) == 0, missing


@router.get('/api/health/live')
def health_live() -> dict:
    return {"ok": True, "ts": int(time.time())}


@router.get('/api/health/ready')
def health_ready() -> dict:
    started = time.perf_counter()
    env = _read_env()
    mode = env["mode"]
    db_ok, db_note = True, None
    if mode == "strict":
        db_ok, db_note = _check_db_fast(env["db_path"], env["db_timeout_ms"])
    fs_ok, fs_bad = (True, [])
    if env["check_fs"]:
        fs_ok, fs_bad = _ensure_paths(env["fs_paths"])
    elapsed = round((time.perf_counter() - started) * 1000, 2)
    return {
        "ok": db_ok and fs_ok,
        "mode": mode,
        "db": {"ok": db_ok, "note": db_note},
        "fs": {"ok": fs_ok, "bad": fs_bad},
        "ms": elapsed,
    }


@router.get('/api/health/upstream')
def health_upstream() -> dict:
    env = _read_env()
    url = f"{env['llm_url']}/models"
    try:
        with httpx.Client(timeout=2.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()
        data = payload.get("data")
        model = env["llm_model"]
        if isinstance(data, list) and data:
            entry = data[0] or {}
            model = entry.get("id", model)
        return {"ok": True, "model": model}
    except Exception as exc:  # pragma: no cover - network
        return {"ok": False, "note": str(exc)}
