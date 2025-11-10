"""Endpoints for retrieving file chunks (RAG)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from ..core.db import get_db
from ..services import retrieve as rag_retrieve

router = APIRouter(prefix="/api/chats", tags=["retrieve"])


class RetrieveHit(BaseModel):
    chunk_id: str
    file_id: str
    filename: str | None = None
    highlight: str
    score: float
    start: int | None = None
    end: int | None = None


@router.get("/{chat_id}/retrieve", response_model=list[RetrieveHit])
def retrieve_chunks(
    chat_id: str,
    q: str = Query(..., min_length=1, description="Full-text query"),
    k: int = Query(rag_retrieve.DEFAULT_LIMIT, ge=1, le=20),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[RetrieveHit]:
    hits = rag_retrieve.search_chunks(conn, chat_id, q, limit=k)
    return [RetrieveHit(**hit) for hit in hits]
