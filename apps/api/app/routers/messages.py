"""Message endpoints with regen/cancel/fork support and robust SSE."""

from __future__ import annotations

import json
from datetime import datetime
from typing import AsyncIterator
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from sse_starlette.sse import EventSourceResponse

from ..core.db import get_connection
from ..schemas import MessageCreate, MessageEdit, MessageRead, RegenRequest
from ..services import llm, messages as message_svc

router = APIRouter(prefix="/api/chats/{chat_id}/messages", tags=["messages"])


def _json_or(raw: str | None, fallback):
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


TRUTHY = {"1", "true", "yes", "on"}


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in TRUTHY


def _row_to_message(row) -> MessageRead:
    data = dict(row)
    return MessageRead(
        id=data["id"],
        parent_id=data.get("parent_id"),
        supersedes_id=data.get("supersedes_id"),
        superseded_by_id=data.get("superseded_by_id"),
        role=data["role"],
        status=data.get("status", "ok"),
        content=data["content"],
        created_at=data["created_at"],
        attachments=_json_or(data.get("attachments"), []),
        metadata=_json_or(data.get("metadata"), None),
        request_id=data.get("request_id"),
        params=_json_or(data.get("params"), None),
    )


def _message_to_dict(message: MessageRead) -> dict:
    dumper = getattr(message, 'model_dump', None)
    if callable(dumper):  # Pydantic v2
        return dumper()
    return message.dict()  # type: ignore[attr-defined]


def _ensure_chat(conn, chat_id: str) -> None:
    chat = conn.execute("SELECT 1 FROM chats WHERE id=?", (chat_id,)).fetchone()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")


def _message_by_request(conn, chat_id: str, request_id: str | None):
    if not request_id:
        return None
    row = conn.execute(
        "SELECT * FROM messages WHERE chat_id=? AND request_id=?",
        (chat_id, request_id),
    ).fetchone()
    return dict(row) if row else None


def _format_attachments(blob: list[dict] | None) -> str:
    return json.dumps(blob or [], ensure_ascii=False)


def _format_params(params: dict | None) -> str | None:
    if not params:
        return None
    return json.dumps(params, ensure_ascii=False)


def _eventstream(meta: dict, user_text: str, params: dict) -> EventSourceResponse:
    async def event_generator() -> AsyncIterator[bytes]:
        async for chunk in llm.stream_response(
            meta['chat_id'],
            meta['assistant_id'],
            user_text,
            params,
            meta,
        ):
            yield chunk

    return EventSourceResponse(event_generator(), media_type="text/event-stream")


def _replay_message(row) -> AsyncIterator[bytes]:
    message = _row_to_message(row)
    payload = {
        'message_id': str(message.id),
        'request_id': message.request_id,
        'status': message.status,
        'finish_reason': 'reused',
    }
    text = message.content or ""
    async def iterator() -> AsyncIterator[bytes]:
        yield llm.sse_event('start', payload)
        if text:
            yield llm.sse_event('chunk', {'delta': text})
        yield llm.sse_event('reused', payload)
        yield llm.sse_event('done', payload)

    return iterator()


def _message_payload(message_id: str) -> dict:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM messages WHERE id=?",
            (message_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Message not found")
    return _message_to_dict(_row_to_message(row))


def _existing_response(row: dict, sync: bool):
    status = row.get("status")
    data = row
    if status == 'pending':
        raise HTTPException(status_code=409, detail={"message_id": data["id"], "status": status})
    if sync:
        return _message_to_dict(_row_to_message(data))
    return EventSourceResponse(_replay_message(data), media_type="text/event-stream")


@router.get("", response_model=list[MessageRead])
def list_messages(chat_id: str) -> list[MessageRead]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE chat_id=? ORDER BY datetime(created_at)",
            (chat_id,),
        ).fetchall()
    return [_row_to_message(row) for row in rows]


@router.post("")
async def create_message(
    chat_id: str,
    payload: MessageCreate,
    request: Request,
    sync: int = 0,
):
    params = payload.params or {}
    attachments = payload.attachments or []
    message_request_id = payload.request_id or f"req_{uuid4().hex}"
    now = datetime.utcnow().isoformat()
    force_sync = _truthy(sync) or request.headers.get('x-force-sync', '') == '1'
    accept_header = (request.headers.get('accept') or '').lower()
    wants_stream = ('text/event-stream' in accept_header) and not force_sync
    with get_connection() as conn:
        _ensure_chat(conn, chat_id)
        existing = _message_by_request(conn, chat_id, message_request_id)
        if existing and existing.get("status") in {"pending", "ok"}:
            return _existing_response(existing, not wants_stream)
        user_id = str(uuid4())
        conn.execute(
            """
            INSERT INTO messages (id, chat_id, parent_id, role, status, content, created_at, attachments)
            VALUES (?, ?, NULL, 'user', 'ok', ?, ?, ?)
            """,
            (
                user_id,
                chat_id,
                payload.content,
                now,
                _format_attachments(attachments),
            ),
        )
        assistant_id = str(uuid4())
        conn.execute(
            """
            INSERT INTO messages (id, chat_id, parent_id, role, status, content, created_at, attachments, params, request_id)
            VALUES (?, ?, ?, 'assistant', 'pending', '', ?, ?, ?, ?)
            """,
            (
                assistant_id,
                chat_id,
                user_id,
                now,
                _format_attachments(attachments),
                _format_params(params),
                message_request_id,
            ),
        )
        conn.commit()

    meta = {
        'chat_id': chat_id,
        'assistant_id': assistant_id,
        'request_id': message_request_id,
        'http_request_id': getattr(request.state, 'request_id', message_request_id),
        'attachments': attachments,
        'parent_id': user_id,
    }

    if not wants_stream:
        await llm.generate_sync(chat_id, assistant_id, payload.content, params, meta)
        return _message_payload(assistant_id)

    return _eventstream(meta, payload.content, params)


@router.post("/{assistant_id}/regen")
async def regen_message(
    chat_id: str,
    assistant_id: str,
    payload: RegenRequest,
    request: Request,
    sync: int = 0,
):
    regen_request_id = payload.request_id or f"regen_{uuid4().hex}"
    force_sync = _truthy(sync) or request.headers.get('x-force-sync', '') == '1'
    accept_header = (request.headers.get('accept') or '').lower()
    wants_stream = ('text/event-stream' in accept_header) and not force_sync
    spec = {
        'request_id': regen_request_id,
        'params': payload.params,
        'use_last_user': payload.use_last_user,
        'user_message_id': str(payload.user_message_id) if payload.user_message_id else None,
    }
    with get_connection() as conn:
        try:
            regen_ctx = message_svc.prepare_regen(conn, chat_id=chat_id, assistant_id=assistant_id, spec=spec)
        except message_svc.MessageNotFound:
            raise HTTPException(status_code=404, detail="Message not found")
        except message_svc.RegenValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    if regen_ctx['idempotent']:
        return _existing_response(regen_ctx['pending'], not wants_stream)

    user_row = regen_ctx['user']
    if not user_row:
        raise HTTPException(status_code=400, detail="User message missing for regen")
    params_base = regen_ctx['params']
    attachments_snapshot = regen_ctx['attachments']
    new_id = regen_ctx['pending']['id']

    meta = {
        'chat_id': chat_id,
        'assistant_id': new_id,
        'request_id': regen_ctx['request_id'],
        'http_request_id': getattr(request.state, 'request_id', regen_request_id),
        'attachments': attachments_snapshot,
        'parent_id': user_row["id"],
        'supersedes_id': assistant_id,
        'regen_of': assistant_id,
    }

    if not wants_stream:
        await llm.generate_sync(chat_id, new_id, user_row["content"], params_base, meta)
        return _message_payload(new_id)

    return _eventstream(meta, user_row["content"], params_base)


@router.patch("/{message_id}", response_model=MessageRead)
def edit_message(chat_id: str, message_id: str, payload: MessageEdit) -> MessageRead:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM messages WHERE id=? AND chat_id=?",
            (message_id, chat_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Message not found")
        if row["role"] != "user":
            raise HTTPException(status_code=400, detail="Only user messages can be edited")
        metadata = _json_or(row["metadata"], {}) or {}
        metadata["edited_at"] = datetime.utcnow().isoformat()
        conn.execute(
            """
            UPDATE messages
            SET content=?, attachments=?, metadata=?, status='ok'
            WHERE id=? AND chat_id=?
            """,
            (
                payload.content,
                _format_attachments(payload.attachments or []),
                json.dumps(metadata, ensure_ascii=False),
                message_id,
                chat_id,
            ),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM messages WHERE id=?",
            (message_id,),
        ).fetchone()
    return _row_to_message(updated)


@router.post("/{message_id}/cancel")
async def cancel_generation(chat_id: str, message_id: str) -> dict:
    with get_connection() as conn:
        try:
            result = message_svc.cancel_pending_message(conn, chat_id=chat_id, message_id=message_id)
        except message_svc.MessageNotFound:
            raise HTTPException(status_code=404, detail="Message not found")
        except message_svc.CancelValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    if not result["updated"]:
        return {"ok": False, "status": result["status"], "message_id": message_id}
    await llm.cancel_request(result["request_id"])
    return {"ok": True, "message_id": message_id}
