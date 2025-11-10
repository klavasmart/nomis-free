"""Chunk retrieval helpers for Nomis RAG."""

from __future__ import annotations

import os
import sqlite3
from typing import List, Sequence

DEFAULT_LIMIT = int(os.getenv("RAG_MAX_CHUNKS", "5"))
HIGHLIGHT_TAG = os.getenv("RAG_HIGHLIGHT_TAG", "mark")
TAG_OPEN = f"<{HIGHLIGHT_TAG}>"
TAG_CLOSE = f"</{HIGHLIGHT_TAG}>"


def search_chunks(conn: sqlite3.Connection, chat_id: str, query: str, limit: int = DEFAULT_LIMIT) -> List[dict]:
    sql = (
        """
        SELECT c.id AS chunk_id,
               c.file_id,
               f.filename,
               snippet(file_chunks_fts, -1, :open_tag, :close_tag, '…', 12) AS highlight,
               bm25(file_chunks_fts) AS score,
               c.start,
               c.end
        FROM file_chunks_fts
        JOIN file_chunks c ON c.id = file_chunks_fts.chunk_id
        LEFT JOIN files f ON f.id = c.file_id
        WHERE file_chunks_fts MATCH :q
          AND (c.chat_id IS NULL OR c.chat_id = :chat_id)
        ORDER BY score
        LIMIT :limit
        """
    )
    params = {
        "q": query,
        "chat_id": chat_id,
        "limit": limit,
        "open_tag": TAG_OPEN,
        "close_tag": TAG_CLOSE,
    }
    rows = conn.execute(sql, params).fetchall()
    return [
        {
            "chunk_id": row["chunk_id"],
            "file_id": row["file_id"],
            "filename": row["filename"],
            "highlight": row["highlight"] or '',
            "score": float(row["score"]),
            "start": row["start"],
            "end": row["end"],
        }
        for row in rows
    ]


def chunks_for_files(
    conn: sqlite3.Connection,
    chat_id: str,
    file_ids: Sequence[str],
    limit: int = DEFAULT_LIMIT,
) -> List[dict]:
    if not file_ids:
        return []
    placeholders = ",".join("?" for _ in file_ids)
    sql = (
        f"""
        SELECT c.id AS chunk_id,
               c.file_id,
               f.filename,
               c.text AS highlight,
               0.0 AS score,
               c.start,
               c.end
        FROM file_chunks c
        LEFT JOIN files f ON f.id = c.file_id
        WHERE c.file_id IN ({placeholders})
          AND (c.chat_id IS NULL OR c.chat_id = ?)
        ORDER BY datetime(c.created_at) DESC
        LIMIT ?
        """
    )
    rows = conn.execute(sql, (*file_ids, chat_id, limit)).fetchall()
    return [
        {
            "chunk_id": row["chunk_id"],
            "file_id": row["file_id"],
            "filename": row["filename"],
            "highlight": row["highlight"],
            "score": float(row["score"]),
            "start": row["start"],
            "end": row["end"],
        }
        for row in rows
    ]
