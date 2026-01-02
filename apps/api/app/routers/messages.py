"""Message endpoints with regen/cancel/fork support and robust SSE."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import AsyncIterator
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from sse_starlette.sse import EventSourceResponse

from ..core.db import get_connection
from ..db.session import get_session
from ..db.repos.continuum_repo import safe_add_dialogue_event
from ..schemas import MessageCreate, MessageEdit, MessageRead, RegenRequest
from ..services import messages as message_svc
from apps.api.app.services import conversation_bridge, llm
from service import conversation_engine
from service import event_bus
from memory.continuum_v0_1 import utc_ts

router = APIRouter(prefix="/api/chats/{chat_id}/messages", tags=["messages"])

logger = logging.getLogger(__name__)


def _json_or(raw: str | None, fallback):
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


TRUTHY = {"1", "true", "yes", "on"}


def _normalize_input_text(content: str) -> tuple[str, str]:
    raw = content or ""
    stripped = raw.lstrip()
    lowered = stripped.lower()
    for prefix, role in (("system:", "system"), ("assistant:", "assistant")):
        if lowered.startswith(prefix):
            normalized = stripped[len(prefix) :].strip()
            return role, normalized
    return "user", raw


def _store_mode_message(
    *,
    chat_id: str,
    role: str,
    content: str,
    attachments: list[dict] | None,
) -> str:
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    message_id = str(uuid4())
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO messages (id, chat_id, parent_id, role, status, content, created_at, attachments, params, request_id)
            VALUES (?, ?, NULL, ?, 'ok', ?, ?, ?, NULL, NULL)
            """,
            (
                message_id,
                chat_id,
                role,
                content,
                now,
                _format_attachments(attachments or []),
            ),
        )
        if role == "system":
            conn.execute(
                "UPDATE chats SET system_prompt=?, updated_at=? WHERE id=?",
                (content, now, chat_id),
            )
        else:
            conn.execute(
                "UPDATE chats SET updated_at=? WHERE id=?",
                (now, chat_id),
            )
        conn.commit()
    return message_id


def _persist_assistant_message(message_id: str, content: str, metadata: dict | None = None) -> None:
    stored = (content or "").strip()
    metadata_blob = json.dumps(metadata, ensure_ascii=False) if metadata else None
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE messages
            SET status='ok', content=?, metadata=?, created_at=?
            WHERE id=?
            """,
            (
                stored,
                metadata_blob,
                datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
                message_id,
            ),
        )
        conn.commit()


async def _publish_event(*, event: str, session_id: str, corr_id: str, data: dict, meta: dict) -> None:
    await event_bus.publish(
        {
            "id": str(uuid4()),
            "ts": utc_ts(),
            "event": event,
            "session_id": session_id,
            "corr_id": corr_id,
            "data": data,
            "meta": meta,
        }
    )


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
        'request_id': message.request_id or f"reused_{message.id}",
        'status': message.status or 'ok',
        'finish_reason': 'reused',
        'chat_id': row.get('chat_id'),
    }
    text = message.content or ""
    async def iterator() -> AsyncIterator[bytes]:
        yield llm.sse_event('start', payload)
        if text:
            yield llm.sse_event(
                'chunk',
                {
                    'request_id': payload['request_id'],
                    'seq': 0,
                    'delta': text,
                },
            )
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


async def _llm_event_stream(
    *,
    prompt: str,
    chat_id: str,
    assistant_id: str,
    request_id: str,
    phase: str,
    meta: dict,
    params: dict,
) -> AsyncIterator[bytes]:
    queue: asyncio.Queue[bytes | None] = asyncio.Queue()
    start_payload = {
        "message_id": assistant_id,
        "chat_id": chat_id,
        "request_id": request_id,
        "status": "ok",
    }
    done_payload = {
        "message_id": assistant_id,
        "finish_reason": "stop",
        "request_id": request_id,
        "status": "ok",
        "chat_id": chat_id,
    }

    async def produce() -> None:
        try:
            await queue.put(llm.sse_event('start', start_payload))
            assistant_text = await conversation_engine.speak(
                chat_id,
                assistant_id,
                prompt,
                params,
                meta,
            )
            _persist_assistant_message(assistant_id, assistant_text)
            if assistant_text:
                await queue.put(llm.sse_event('chunk', {'delta': assistant_text}))
            await queue.put(llm.sse_event('done', done_payload))
        except Exception as exc:  # pragma: no cover - surfaced to client
            await queue.put(
                llm.sse_event(
                    'error',
                    llm._error_payload(  # type: ignore[attr-defined]
                        request_id=request_id,
                        code='STREAM_ERROR',
                        message=str(exc),
                    ),
                )
            )
        finally:
            await queue.put(None)

    async def heartbeat() -> None:
        try:
            while True:
                await asyncio.sleep(10)
                await queue.put(b"event: ping\ndata: {\"status\": \"ok\"}\n\n")
        except asyncio.CancelledError:  # pragma: no cover
            pass

    producer = asyncio.create_task(produce())
    pinger = asyncio.create_task(heartbeat())
    try:
        while True:
            payload = await queue.get()
            if payload is None:
                break
            yield payload
    finally:
        producer.cancel()
        pinger.cancel()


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
    incoming_role, normalized_text = _normalize_input_text(payload.content or "")
    user_text = normalized_text
    message_request_id = payload.request_id or f"req_{uuid4().hex}"
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    force_sync = _truthy(sync) or request.headers.get('x-force-sync', '') == '1'
    accept_header = (request.headers.get('accept') or '').lower()
    wants_stream = ('text/event-stream' in accept_header) and not force_sync
    phase = "Integration"
    if incoming_role in {"system", "assistant"}:
        message_id = _store_mode_message(
            chat_id=chat_id,
            role=incoming_role,
            content=user_text,
            attachments=attachments,
        )
        return _message_payload(message_id)

    await _publish_event(
        event="senses.text.in",
        session_id=str(chat_id),
        corr_id=str(message_request_id),
        data={"text": user_text},
        meta={"phase": phase},
    )
    await _publish_event(
        event="naura.snapshot",
        session_id=str(chat_id),
        corr_id=str(message_request_id),
        data={"mode": "fast", "depth": "G", "risk_flags": [], "actions": []},
        meta={"phase": phase},
    )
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
                user_text,
                now,
                _format_attachments(attachments),
            ),
        )
        provided_assistant_id = getattr(payload, "id", None)
        assistant_id = str(provided_assistant_id) if provided_assistant_id else str(uuid4())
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

    try:
        with get_session() as session:
            safe_add_dialogue_event(
                session,
                conversation_id=str(chat_id),
                speaker="human",
                content=user_text,
                meta={
                    "message_id": user_id,
                    "request_id": message_request_id,
                    "source": {"router": "messages", "stream": wants_stream},
                    "attachments": attachments,
                },
            )
    except Exception:  # pragma: no cover - best-effort logging
        logger.exception("continuum: failed to write dialogue_event for user")

    payload_meta = getattr(payload, "meta", None) or {}

    meta = {
        'chat_id': chat_id,
        'assistant_id': assistant_id,
        'request_id': message_request_id,
        'http_request_id': getattr(request.state, 'request_id', message_request_id),
        'attachments': attachments,
        'parent_id': user_id,
    }

    engine_hint = params.get("engine") if isinstance(params, dict) else None

    if not wants_stream:
        metadata_blob: dict | None = None
        use_bridge = engine_hint in {None, "", "nomis"} or bool(payload_meta)
        if engine_hint == "stub":
            assistant_text = f"(stub) {user_text}"
            metadata_blob = payload_meta or {}
        elif use_bridge:
            reply = conversation_bridge.process_sync_message(
                {"id": chat_id, "system_prompt": params.get("system") if params else None},
                user_text,
                params=params,
                meta=payload_meta,
            )
            assistant_text = (
                reply.get("text_for_architect")
                or reply.get("text")
                or reply.get("reply", "")
            )
            metadata_blob = reply.get("meta") or reply.get("extras") or {}
        else:
            assistant_text = await conversation_engine.speak(
                chat_id, assistant_id, user_text, params, meta
            )
        metadata_blob = metadata_blob or {}
        llm.safe_attach_mind_loop_to_metadata(metadata_blob, assistant_text)
        if isinstance(metadata_blob, dict):
            patch = (
                metadata_blob.get("nomis_extras", {})
                .get("mind_loop", {})
                .get("patch")
            )
            micro = patch.get("micro_action") if isinstance(patch, dict) else None
            if not micro:
                try:
                    patch_record = llm._select_active_pattern_patch()  # type: ignore[attr-defined]
                except Exception:  # pragma: no cover - safety net
                    patch_record = None
                if patch_record and patch_record.get("micro_action"):
                    metadata_blob.setdefault("patch_micro_action", patch_record["micro_action"])
                    target = metadata_blob.setdefault("nomis_extras", {}).setdefault(
                        "mind_loop", {}
                    )
                    patch_target = target.setdefault("patch", {}) if isinstance(target, dict) else {}
                    patch_target.setdefault("patch_id", patch_record.get("patch_id"))
                    patch_target.setdefault("micro_action", patch_record.get("micro_action"))
                    patch_target.setdefault("patch_thought", patch_record.get("patch_thought"))
                    patch_target.setdefault("auto_thought", patch_record.get("auto_thought"))
        _persist_assistant_message(assistant_id, assistant_text, metadata_blob)
        try:
            with get_session() as session:
                safe_add_dialogue_event(
                    session,
                    conversation_id=str(chat_id),
                    speaker="assistant",
                    content=assistant_text,
                    meta={
                        "message_id": assistant_id,
                        "request_id": message_request_id,
                        "model": meta.get('_model_meta'),
                        "source": {"service": "conversation_engine", "stream": False},
                    },
                )
        except Exception:  # pragma: no cover - best-effort logging
            logger.exception("continuum: failed to write dialogue_event for assistant (sync)")
        result = _message_payload(assistant_id)
        await _publish_event(
            event="policy.anti_idol",
            session_id=str(chat_id),
            corr_id=str(message_request_id),
            data={"anti_idol_trigger": False, "anti_idol_reasons": []},
            meta={"phase": phase, "policy": {"anti_idol_trigger": False}},
        )
        await _publish_event(
            event="dialogue.llm.out",
            session_id=str(chat_id),
            corr_id=str(message_request_id),
            data={
                "text": assistant_text,
                "citations": [],
                "backend": "http",
                "finish_reason": "stop",
            },
            meta={"phase": phase},
        )
        return result
    else:
        return _eventstream(meta, user_text, params or {})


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
    engine_hint = (params_base or {}).get("engine")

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
        if engine_hint == "stub":
            response = f"(regen stub) {user_row['content']}"
        else:
            response = await conversation_engine.speak(
                chat_id, new_id, user_row["content"], params_base, meta
            )
        _persist_assistant_message(new_id, response)
        return _message_payload(new_id)
    else:
        return _eventstream(meta, user_row["content"], params_base or {})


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
        metadata["edited_at"] = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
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
