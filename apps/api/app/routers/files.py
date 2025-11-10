"""File upload and download endpoints."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ..core.config import settings
from ..core.db import get_connection
from ..schemas import FileUploadResult
from ..services import files as file_service
from ..services.files import EmptyUploadError, FileTooLargeError, UnsupportedMimeError

router = APIRouter(prefix="/api/files", tags=["files"])
logger = logging.getLogger('nomis.web')


@router.post("", response_model=FileUploadResult)
async def upload_file(
    file: Annotated[UploadFile, File(...)],
    chat_id: str | None = Form(default=None),
    chunk: int | None = Form(default=800),
    overlap: int | None = Form(default=64),
) -> FileUploadResult:
    data = await file.read()
    filename = file.filename or "file.bin"
    chunk_val = int(chunk) if chunk is not None else None
    overlap_val = int(overlap) if overlap is not None else None
    try:
        result = file_service.ingest_bytes(
            data,
            filename=filename,
            mime=file.content_type,
            chat_id=chat_id,
            chunk=chunk_val,
            overlap=overlap_val,
        )
    except FileTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except UnsupportedMimeError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except EmptyUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info(
        "ingest",
        extra={
            'file_id': result.file_id,
            'bytes': result.bytes,
            'chunks': result.chunks,
            'mime': result.meta.get('mime'),
            'filename': result.meta.get('filename'),
        },
    )

    meta = result.meta
    return FileUploadResult(
        id=result.file_id,
        filename=meta.get('filename', filename),
        mimetype=meta.get('mime', file.content_type or 'application/octet-stream'),
        size=result.bytes,
    )


@router.get("/{file_id}")
def download_file(file_id: str) -> FileResponse:
    with get_connection() as conn:
        asset = conn.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
    if not asset:
        raise HTTPException(status_code=404, detail="File not found")
    absolute_path = Path(settings.storage_dir.parent / asset["path"])
    if not absolute_path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(
        absolute_path,
        media_type=asset["mimetype"],
        filename=asset["filename"],
    )
