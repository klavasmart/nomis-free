# -*- coding: utf-8 -*-
"""
interfaces/sessions_router.py — REST-роутер для управления сессиями Nomis.

Подключение в interfaces/nomis_service.py:
    from interfaces.sessions_router import router as sessions_router
    app.include_router(sessions_router)

Схема БД и backfill обеспечиваются core/session.py (SessionStore.ensure_schema/backfill).
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, Dict, Any
from pathlib import Path

from core.session import SessionStore

router = APIRouter(prefix="/sessions", tags=["sessions"])

# Храним единый инстанс стора на процесс
_STORE = SessionStore(Path("memory/retrieval.sqlite"))
_STORE.ensure_schema()

class OpenBody(BaseModel):
    title: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None
    id: Optional[str] = None  # явный session_id по желанию

class CloseBody(BaseModel):
    id: str

class TitleBody(BaseModel):
    id: str
    title: str

@router.get("/recent")
async def sessions_recent(n: int = Query(default=20, ge=1, le=200)):
    """Последние n сессий."""
    return [s.__dict__ for s in _STORE.recent(n)]

@router.get("/stats")
async def sessions_stats():
    return _STORE.stats()

@router.post("/open")
async def sessions_open(body: OpenBody):
    s = _STORE.open(title=body.title, meta=body.meta, sid=body.id)
    return s.__dict__

@router.post("/close")
async def sessions_close(body: CloseBody):
    if not _STORE.get(body.id):
        raise HTTPException(status_code=404, detail="session not found")
    _STORE.close(body.id)
    return {"ok": True}

@router.post("/title")
async def sessions_set_title(body: TitleBody):
    if not _STORE.get(body.id):
        raise HTTPException(status_code=404, detail="session not found")
    _STORE.set_title(body.id, body.title)
    return {"ok": True}

@router.get("/{sid}/entries")
async def sessions_entries(sid: str, limit: int = Query(default=100, ge=1, le=2000)):
    if not _STORE.get(sid):
        raise HTTPException(status_code=404, detail="session not found")
    return _STORE.entries_by_session(sid, limit=limit)
