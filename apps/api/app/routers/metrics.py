"""Metrics endpoint for Nomis Web."""

from __future__ import annotations

from fastapi import APIRouter, Query

from ..services.metrics import snapshot

router = APIRouter(tags=["metrics"])


@router.get('/api/metrics')
def get_metrics(limit: int = Query(50, ge=1, le=200)) -> list[dict]:
    return snapshot(limit)
