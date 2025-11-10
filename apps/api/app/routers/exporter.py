"""Endpoints for exporting/importing chats."""

from __future__ import annotations

import json
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse

from ..services import exporter

router = APIRouter(prefix="/api/chats", tags=["export"])


@router.get("/{chat_id}/export")
def export_chat(chat_id: str):
    try:
        path = exporter.export_chat(chat_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, media_type='application/jsonl', filename=path.name)


@router.post("/import")
def import_chat(file: UploadFile = File(...)):
    lines = [line.decode('utf-8') for line in file.file.readlines()]
    chat_id = exporter.import_chat(lines)
    return {"chat_id": chat_id}
