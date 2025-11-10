"""Full-text search endpoints."""

from __future__ import annotations

import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..core.db import get_db

router = APIRouter(tags=["search"])

class SearchHit(BaseModel):
    message_id: str
    highlight: str
    score: float

def _prepare_query(q: str) -> str:
    qs = q.strip()
    if not qs:
        return '""'
    if any(tok in qs for tok in ('"', '*', ':')):
        return qs
    parts = qs.split()
    if len(parts) == 1 and len(parts[0]) < 64:
        return parts[0] + '*'
    return qs

@router.get('/api/chats/{chat_id}/search', response_model=list[SearchHit])
def search_chat(
    chat_id: str,
    q: str = Query(..., min_length=1),
    k: int = Query(20, gt=0, le=100),
    offset: int = Query(0, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[SearchHit]:
    query = _prepare_query(q)
    rows = conn.execute(
        """
        SELECT m.id AS message_id,
               snippet(messages_fts, -1, '<mark>', '</mark>', '…', 10) AS highlight,
               bm25(messages_fts) AS score
        FROM messages_fts
        JOIN messages m ON m.id = messages_fts.message_id
        WHERE messages_fts MATCH :q AND messages_fts.chat_id = :chat_id
        ORDER BY score LIMIT :k OFFSET :offset
        """,
        {"q": query, "chat_id": chat_id, "k": k, "offset": offset},
    ).fetchall()
    return [SearchHit(**dict(row)) for row in rows]
