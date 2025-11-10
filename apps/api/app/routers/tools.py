"""Tools endpoints (files.read, browse stub)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..core.db import get_db
from ..services import files as file_service
from ..services import browse as browse_service

router = APIRouter(prefix="/api/tools", tags=["tools"])


class FilesReadIn(BaseModel):
    chat_id: str
    file_ids: list[str]
    max_chars: int | None = 80000
    chunk: int | None = 1200
    overlap: int | None = 120


class Chunk(BaseModel):
    file_id: str
    filename: str
    mimetype: str | None
    start: int
    end: int
    text: str


class FilesReadOut(BaseModel):
    chunks: list[Chunk]
    note: str | None = None


class BrowseRequest(BaseModel):
    url: str
    mode: str | None = 'html'
    max_bytes: int | None = None
    timeout_ms: int | None = None


class BrowseResponse(BaseModel):
    url: str
    mode: str
    status: int
    content_type: str | None = None
    bytes: int
    truncated: bool
    preview: str
    fetched_at: str
    cached: bool
    ms_total: float


@router.post('/files.read', response_model=FilesReadOut)
def files_read(payload: FilesReadIn, conn: sqlite3.Connection = Depends(get_db)) -> FilesReadOut:
    max_chars = min(payload.max_chars or 80000, 100_000)
    chunk = min(payload.chunk or 1200, 2000)
    overlap = min(payload.overlap or 120, chunk)
    if chunk <= 0:
        raise HTTPException(status_code=400, detail="chunk must be positive")
    try:
        ingested = file_service.ingest_files(
            conn,
            payload.chat_id,
            payload.file_ids,
            max_chars=max_chars,
            chunk=chunk,
            overlap=overlap,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    chunks = [Chunk(**chunk) for chunk in ingested]
    return FilesReadOut(chunks=chunks, note=None if chunks else "empty")


@router.post('/browse', response_model=BrowseResponse)
def browse(payload: BrowseRequest) -> BrowseResponse:
    try:
        result = browse_service.fetch(
            payload.url,
            mode=payload.mode,
            max_bytes=payload.max_bytes,
            timeout_ms=payload.timeout_ms,
        )
    except browse_service.BrowseValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except browse_service.BrowseTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except browse_service.BrowseUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except browse_service.BrowseError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return BrowseResponse(**result)
