"""Shared helpers for reading, storing, and chunking uploaded files."""

from __future__ import annotations

import hashlib
import mimetypes
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, List
from uuid import uuid4

import chardet
from pypdf import PdfReader

from ..core.config import settings
from ..core.db import get_connection

try:  # optional dependency for mime detection
    import magic  # type: ignore
except ImportError:  # pragma: no cover
    magic = None

FILES_ROOT = settings.storage_dir.parent


class UploadError(ValueError):
    """Base exception for ingest validation errors."""


class EmptyUploadError(UploadError):
    pass


class FileTooLargeError(UploadError):
    pass


class UnsupportedMimeError(UploadError):
    pass


@dataclass
class IngestResult:
    file_id: str
    chunks: int
    bytes: int
    meta: dict[str, Any]


def load_file_meta(conn: sqlite3.Connection, file_ids: list[str]):
    placeholders = ",".join("?" for _ in file_ids)
    rows = conn.execute(
        f"SELECT id, filename, mimetype, path FROM files WHERE id IN ({placeholders})",
        file_ids,
    ).fetchall()
    if len(rows) != len(file_ids):
        found = {row["id"] for row in rows}
        missing = [fid for fid in file_ids if fid not in found]
        raise FileNotFoundError(f"Files not found: {missing}")
    return rows


def extract_text(filepath: Path) -> tuple[str, str | None]:
    data = filepath.read_bytes()
    if data[:4] == b"%PDF":
        reader = PdfReader(filepath)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        return text, "application/pdf"
    encoding = chardet.detect(data).get("encoding") or "utf-8"
    return data.decode(encoding, errors="ignore"), "text/plain"


def clean_text(text: str) -> str:
    return "\n".join(line.strip() for line in text.replace("\r", "\n").splitlines())


def iter_chunks(text: str, size: int, overlap: int) -> Iterator[tuple[int, int, str]]:
    n = len(text)
    i = 0
    while i < n:
        j = min(n, i + size)
        yield i, j, text[i:j]
        if j == n:
            break
        i = max(j - overlap, 0)


def ingest_files(
    conn: sqlite3.Connection,
    chat_id: str | None,
    file_ids: list[str],
    *,
    max_chars: int | None = 80000,
    chunk: int | None = 1200,
    overlap: int | None = 120,
) -> List[dict]:
    if not file_ids or not chunk or chunk <= 0:
        return []
    chunk = int(chunk)
    overlap = int(overlap or 0)
    overlap = min(overlap, chunk)
    rows = load_file_meta(conn, file_ids)
    chunks: list[dict] = []
    for row in rows:
        path = FILES_ROOT / row["path"]
        if not path.exists():
            raise FileNotFoundError(f"File missing on disk: {row['filename']}")
        text, mimetype = extract_text(path)
        text = clean_text(text)
        if max_chars:
            text = text[:max_chars]
        for start, end, fragment in iter_chunks(text, chunk, overlap):
            chunk_id = f"{row['id']}:{start}:{end}:{chat_id or 'global'}"
            chunks.append(
                {
                    "file_id": row["id"],
                    "filename": row["filename"],
                    "mimetype": mimetype,
                    "start": start,
                    "end": end,
                    "text": fragment,
                }
            )
            conn.execute(
                """
                INSERT INTO file_chunks (id, file_id, chat_id, start, end, text, created_at)
                VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(id) DO UPDATE SET
                    file_id=excluded.file_id,
                    chat_id=excluded.chat_id,
                    start=excluded.start,
                    "end"=excluded.end,
                    text=excluded.text,
                    created_at=excluded.created_at
                """,
                (
                    chunk_id,
                    row["id"],
                    chat_id,
                    start,
                    end,
                    fragment,
                ),
            )
    conn.commit()
    return chunks


def _detect_mime(data: bytes, filename: str | None, declared: str | None) -> str:
    if declared:
        return declared
    if magic is not None:
        try:
            detected = magic.from_buffer(data[:4096], mime=True)
            if detected:
                return detected
        except Exception:  # pragma: no cover - libmagic quirks
            pass
    guessed, _ = mimetypes.guess_type(filename or "")
    return guessed or "application/octet-stream"


def _ensure_allowed_mime(mime: str) -> None:
    allow = settings.upload_allowlist or []
    if allow and not any(mime.startswith(prefix) for prefix in allow):
        raise UnsupportedMimeError(f"Unsupported file type: {mime}")


def _ensure_size(length: int) -> None:
    if length == 0:
        raise EmptyUploadError("Empty file")
    if length > settings.max_upload_bytes:
        raise FileTooLargeError("File is too large")


def _persist_file(
    conn: sqlite3.Connection,
    data: bytes,
    *,
    filename: str,
    mime: str,
) -> tuple[str, str, int, str]:
    sha256 = hashlib.sha256(data).hexdigest()
    safe_name = filename or "file.bin"
    existing = conn.execute(
        "SELECT id, path, size, mimetype FROM files WHERE sha256=? LIMIT 1",
        (sha256,),
    ).fetchone()
    if existing:
        relative_path = Path(existing["path"])
        absolute_path = FILES_ROOT / relative_path
        if not absolute_path.exists():
            absolute_path.parent.mkdir(parents=True, exist_ok=True)
            absolute_path.write_bytes(data)
        return existing["id"], str(relative_path), existing["size"], sha256

    target_dir = settings.storage_dir / sha256[:2]
    target_dir.mkdir(parents=True, exist_ok=True)
    absolute_path = target_dir / f"{sha256}_{safe_name}"
    absolute_path.write_bytes(data)
    relative_path = absolute_path.relative_to(FILES_ROOT)

    file_id = str(uuid4())
    conn.execute(
        """
        INSERT INTO files (id, filename, mimetype, size, sha256, path, created_at)
        VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            file_id,
            safe_name,
            mime,
            len(data),
            sha256,
            str(relative_path),
        ),
    )
    return file_id, str(relative_path), len(data), sha256


def ingest_bytes(
    data: bytes,
    *,
    filename: str,
    mime: str | None,
    chat_id: str | None,
    chunk: int | None = 800,
    overlap: int | None = 64,
) -> IngestResult:
    _ensure_size(len(data))
    final_mime = _detect_mime(data, filename, mime)
    _ensure_allowed_mime(final_mime)
    with get_connection() as conn:
        file_id, _, size, sha256 = _persist_file(
            conn,
            data,
            filename=filename,
            mime=final_mime,
        )
        chunks = ingest_files(
            conn,
            chat_id,
            [file_id],
            max_chars=None,
            chunk=chunk,
            overlap=overlap,
        )
    return IngestResult(
        file_id=file_id,
        chunks=len(chunks),
        bytes=size,
        meta={'mime': final_mime, 'filename': filename or 'file.bin', 'sha256': sha256},
    )


def ingest_path(
    path: str,
    *,
    chat_id: str | None,
    chunk: int | None = 800,
    overlap: int | None = 64,
    mime: str | None = None,
) -> IngestResult:
    p = Path(path)
    data = p.read_bytes()
    guess = mime or mimetypes.guess_type(p.name)[0]
    return ingest_bytes(
        data,
        filename=p.name,
        mime=guess,
        chat_id=chat_id,
        chunk=chunk,
        overlap=overlap,
    )
