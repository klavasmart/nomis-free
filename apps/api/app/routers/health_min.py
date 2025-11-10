"""Temporary lightweight health router to avoid readiness hangs."""

from __future__ import annotations

import os
import time

import httpx
from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get('/api/health/live')
def health_live() -> dict:
    return {"ok": True}


@router.get('/api/health/ready')
def health_ready() -> dict:
    started = time.perf_counter()
    return {
        "ok": True,
        "mode": os.getenv('READINESS_MODE', 'light'),
        "ms": round((time.perf_counter() - started) * 1000, 2),
    }


@router.get('/api/health/upstream')
def health_upstream() -> dict:
    llm_url = (os.getenv('LLM_URL', 'http://127.0.0.1:8010/v1') or '').rstrip('/')
    model = os.getenv('NOMIS_MODEL', 'nomis')
    target = f"{llm_url}/models"
    try:
        with httpx.Client(timeout=2.0) as client:
            resp = client.get(target)
            resp.raise_for_status()
            payload = resp.json() or {}
            data = payload.get('data')
            if isinstance(data, list) and data:
                entry = data[0] or {}
                model = entry.get('id', model)
        return {"ok": True, "model": model}
    except Exception as exc:  # pragma: no cover - network
        return {"ok": False, "note": str(exc)}
