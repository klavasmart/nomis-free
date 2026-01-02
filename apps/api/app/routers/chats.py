"""Chat CRUD endpoints (SQLite)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import json

from fastapi import APIRouter, HTTPException, Query

from ..core.db import get_connection
from ..schemas import ChatCreate, ChatDetail, ChatRead, ChatUpdate, MessageRead

router = APIRouter(prefix="/api/chats", tags=["chats"])


def _row_to_chat(row) -> ChatRead:
    keys = row.keys()
    system_prompt = row['system_prompt'] if 'system_prompt' in keys else None
    return ChatRead(
        id=row["id"],
        title=row["title"],
        archived=bool(row["archived"]),
        system_prompt=system_prompt,
        updated_at=row["updated_at"],
        preview=None,
    )


@router.get("", response_model=list[ChatRead])
def list_chats(archived: bool | None = Query(default=None)) -> list[ChatRead]:
    query = "SELECT * FROM chats"
    params: list = []
    if archived is not None:
        query += " WHERE archived = ?"
        params.append(int(archived))
    query += " ORDER BY datetime(updated_at) DESC"
    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_chat(row) for row in rows]


@router.post("", response_model=ChatRead)
def create_chat(payload: ChatCreate) -> ChatRead:
    chat_id = str(uuid4())
    title = (payload.title or "Новый диалог").strip() or "Новый диалог"
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO chats (id, title, archived, created_at, updated_at) VALUES (?, ?, 0, ?, ?)",
            (chat_id, title, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
    return _row_to_chat(row)


@router.get("/{chat_id}", response_model=ChatDetail)
def read_chat(chat_id: str) -> ChatDetail:
    with get_connection() as conn:
        chat_row = conn.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
        if not chat_row:
            raise HTTPException(status_code=404, detail="Chat not found")
        chat_data = dict(chat_row)
        messages = conn.execute(
            "SELECT * FROM messages WHERE chat_id=? ORDER BY datetime(created_at) ASC",
            (chat_id,),
        ).fetchall()
        message_rows = [dict(m) for m in messages]
        return ChatDetail(
            id=chat_data["id"],
            title=chat_data["title"],
            archived=bool(chat_data["archived"]),
            created_at=chat_data["created_at"],
            updated_at=chat_data["updated_at"],
            system_prompt=chat_data.get("system_prompt"),
            messages=[
                MessageRead(
                    id=m["id"],
                    parent_id=m.get("parent_id"),
                    role=m["role"],
                    status=m.get("status", "ok"),
                    content=m["content"],
                    created_at=m["created_at"],
                    attachments=json.loads(m["attachments"]) if m.get("attachments") else [],
                    metadata=json.loads(m["metadata"]) if m.get("metadata") else None,
                )
                for m in message_rows
            ],
        )


@router.patch("/{chat_id}", response_model=ChatRead)
def update_chat(chat_id: str, payload: ChatUpdate) -> ChatRead:
    with get_connection() as conn:
        chat_row = conn.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
        if not chat_row:
            raise HTTPException(status_code=404, detail="Chat not found")
        chat = dict(chat_row)
        title = chat["title"]
        archived = chat["archived"]
        if payload.title is not None:
            title = payload.title.strip() or title
        if payload.archived is not None:
            archived = int(payload.archived)
        system_prompt = chat.get("system_prompt")
        if payload.system_prompt is not None:
            system_prompt = payload.system_prompt.strip() or None
        now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        conn.execute(
            "UPDATE chats SET title=?, archived=?, system_prompt=?, updated_at=? WHERE id=?",
            (title, archived, system_prompt, now, chat_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
    return _row_to_chat(row)


@router.delete("/{chat_id}")
def delete_chat(chat_id: str) -> dict:
    with get_connection() as conn:
        conn.execute("DELETE FROM chats WHERE id=?", (chat_id,))
        conn.commit()
    return {"ok": True}


@router.post("/{chat_id}/fork")
def fork_chat(chat_id: str, from_message_id: str | None = None) -> dict:
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    with get_connection() as conn:
        chat = conn.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
        if not chat:
            raise HTTPException(status_code=404, detail="Chat not found")
        rows = conn.execute(
            "SELECT * FROM messages WHERE chat_id=? ORDER BY datetime(created_at) ASC",
            (chat_id,),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=400, detail="Nothing to fork")
        collected: list[dict] = []
        if from_message_id:
            for row in rows:
                collected.append(dict(row))
                if row["id"] == from_message_id:
                    break
            else:
                raise HTTPException(status_code=404, detail="from_message_id not found")
        else:
            collected = [dict(row) for row in rows]
        new_chat_id = str(uuid4())
        conn.execute(
            "INSERT INTO chats (id, title, archived, created_at, updated_at, meta) VALUES (?, ?, ?, ?, ?, ?)",
            (
                new_chat_id,
                chat["title"],
                chat["archived"],
                now,
                now,
                chat.get("meta"),
            ),
        )
        if chat.get("system_prompt"):
            conn.execute(
                "UPDATE chats SET system_prompt=? WHERE id=?",
                (chat.get("system_prompt"), new_chat_id),
            )
        id_map: dict[str, str] = {}
        for row in collected:
            new_id = str(uuid4())
            id_map[row["id"]] = new_id
            parent_id = row.get("parent_id")
            new_parent = id_map.get(parent_id) if parent_id else None
            conn.execute(
                """
                INSERT INTO messages (
                    id, chat_id, parent_id, role, status, content, created_at,
                    attachments, tool_calls, token_usage, metadata,
                    supersedes_id, superseded_by_id, request_id, params
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)
                """,
                (
                    new_id,
                    new_chat_id,
                    new_parent,
                    row["role"],
                    row.get("status", "ok"),
                    row["content"],
                    row["created_at"],
                    row.get("attachments"),
                    row.get("tool_calls"),
                    row.get("token_usage"),
                    row.get("metadata"),
                    row.get("request_id"),
                    row.get("params"),
                ),
            )
        conn.commit()
    return {"ok": True, "chat_id": new_chat_id}
