"""Utilities to export/import chats."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from ..core.db import get_connection

EXPORT_DIR = Path("storage/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def export_chat(chat_id: str) -> Path:
    filename = EXPORT_DIR / f"chat_{chat_id}.jsonl"
    with get_connection() as conn, filename.open("w", encoding="utf-8") as handle:
        chat = conn.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
        if not chat:
            raise ValueError("Chat not found")
        messages = conn.execute(
            "SELECT * FROM messages WHERE chat_id=? ORDER BY datetime(created_at)",
            (chat_id,),
        ).fetchall()
        handle.write(json.dumps(dict(chat)) + "\n")
        for msg in messages:
            handle.write(json.dumps(dict(msg)) + "\n")
    return filename


def import_chat(lines: list[str]) -> str:
    with get_connection() as conn:
        if not lines:
            raise ValueError("Empty import")
        chat_record = json.loads(lines[0])
        conn.execute(
            "INSERT INTO chats (id, title, archived, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (
                chat_record["id"],
                chat_record.get("title", "Импорт"),
                chat_record.get("archived", 0),
                chat_record.get("created_at", datetime.utcnow().isoformat()),
                chat_record.get("updated_at", datetime.utcnow().isoformat()),
            ),
        )
        for line in lines[1:]:
            msg = json.loads(line)
            conn.execute(
                """
                INSERT INTO messages (id, chat_id, role, content, created_at, attachments)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.get("id"),
                    chat_record["id"],
                    msg.get("role", "user"),
                    msg.get("content", ""),
                    msg.get("created_at", datetime.utcnow().isoformat()),
                    msg.get("attachments"),
                ),
            )
        conn.commit()
    return chat_record["id"]
