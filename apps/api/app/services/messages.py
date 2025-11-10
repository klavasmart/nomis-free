"""Database helpers for message regeneration and cancellation."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict
from uuid import uuid4

REGEN_REQUIRE_SAME_USER = os.getenv("REGEN_REQUIRE_SAME_USER", "1") not in {"0", "false", "False"}
REGEN_COPY_PARAMS = os.getenv("REGEN_COPY_PARAMS", "1") not in {"0", "false", "False"}
REGEN_INCLUDE_ATTACHMENTS = os.getenv("REGEN_INCLUDE_ATTACHMENTS", "1") not in {"0", "false", "False"}


class MessageNotFound(LookupError):
    """Raised when a message cannot be found in the target chat."""


class RegenValidationError(ValueError):
    """Raised when regen preconditions are not satisfied."""


class CancelValidationError(ValueError):
    """Raised when cancel preconditions are not satisfied."""


def _json_or(raw, fallback):
    if not raw:
        return fallback
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def _format_json(payload: Any) -> str | None:
    if payload is None:
        return None
    return json.dumps(payload, ensure_ascii=False)


def _message_by_request(conn, chat_id: str, request_id: str | None) -> dict | None:
    if not request_id:
        return None
    row = conn.execute(
        "SELECT * FROM messages WHERE chat_id=? AND request_id=?",
        (chat_id, request_id),
    ).fetchone()
    return dict(row) if row else None


def _fetch_message(conn, chat_id: str, message_id: str) -> dict:
    row = conn.execute(
        "SELECT * FROM messages WHERE id=? AND chat_id=?",
        (message_id, chat_id),
    ).fetchone()
    if not row:
        raise MessageNotFound(message_id)
    return dict(row)


def _resolve_user_anchor(
    conn,
    chat_id: str,
    assistant_row: dict,
    *,
    user_message_id: str | None,
    use_last_user: bool,
    require_same_user: bool,
) -> dict:
    cutoff = datetime.fromisoformat(assistant_row["created_at"])
    if user_message_id:
        user_row = conn.execute(
            "SELECT * FROM messages WHERE id=? AND chat_id=?",
            (user_message_id, chat_id),
        ).fetchone()
        if not user_row:
            raise RegenValidationError("user_message_id not found")
        user_dict = dict(user_row)
        if user_dict.get("role") != "user":
            raise RegenValidationError("user_message_id must target a user message")
        created = datetime.fromisoformat(user_dict["created_at"])
        if created > cutoff:
            raise RegenValidationError("User message must precede assistant response")
        return user_dict

    parent_id = assistant_row.get("parent_id")
    if parent_id:
        parent_row = conn.execute(
            "SELECT * FROM messages WHERE id=? AND chat_id=?",
            (parent_id, chat_id),
        ).fetchone()
        if parent_row and parent_row["role"] == "user":
            return dict(parent_row)

    if require_same_user:
        raise RegenValidationError("Regen limited to original user message")
    if not use_last_user:
        raise RegenValidationError("user_message_id is required when use_last_user=false")
    user_row = conn.execute(
        """
        SELECT * FROM messages
        WHERE chat_id=? AND role='user' AND datetime(created_at) <= datetime(?)
        ORDER BY datetime(created_at) DESC
        LIMIT 1
        """,
        (chat_id, assistant_row["created_at"]),
    ).fetchone()
    if not user_row:
        raise RegenValidationError("No preceding user message found")
    return dict(user_row)


def prepare_regen(conn, chat_id: str, assistant_id: str, spec: dict | None) -> Dict[str, Any]:
    spec = spec or {}
    request_id = spec.get("request_id")
    if not request_id:
        raise RegenValidationError("request_id is required")

    assistant_row = _fetch_message(conn, chat_id, assistant_id)
    if assistant_row.get("role") != "assistant":
        raise RegenValidationError("Only assistant messages support regen")

    existing = _message_by_request(conn, chat_id, request_id)
    if existing:
        user_row = None
        parent_id = existing.get("parent_id")
        if parent_id:
            try:
                user_row = _fetch_message(conn, chat_id, parent_id)
            except MessageNotFound:
                user_row = None
        return {
            "previous": assistant_row,
            "pending": existing,
            "user": user_row,
            "attachments": _json_or(existing.get("attachments"), []) or [],
            "params": _json_or(existing.get("params"), {}) or {},
            "request_id": request_id,
            "idempotent": True,
        }

    require_same_user = spec.get("require_same_user")
    if require_same_user is None:
        require_same_user = REGEN_REQUIRE_SAME_USER
    copy_params = spec.get("copy_params")
    if copy_params is None:
        copy_params = REGEN_COPY_PARAMS
    include_attachments = spec.get("include_attachments")
    if include_attachments is None:
        include_attachments = REGEN_INCLUDE_ATTACHMENTS

    user_row = _resolve_user_anchor(
        conn,
        chat_id,
        assistant_row,
        user_message_id=spec.get("user_message_id"),
        use_last_user=spec.get("use_last_user", True),
        require_same_user=require_same_user,
    )

    params_base: Dict[str, Any] = {}
    if copy_params:
        base_candidate = _json_or(assistant_row.get("params"), {}) or {}
        if isinstance(base_candidate, dict):
            params_base = dict(base_candidate)
    override_params = spec.get("params") or {}
    if override_params:
        if not isinstance(override_params, dict):
            raise RegenValidationError("params must be an object")
        params_base.update(override_params)

    attachments_snapshot = (
        list(_json_or(user_row.get("attachments"), []) or []) if include_attachments else []
    )
    new_id = str(uuid4())
    now = datetime.utcnow().isoformat()
    conn.execute(
        "UPDATE messages SET status='superseded', superseded_by_id=? WHERE id=?",
        (new_id, assistant_id),
    )
    params_blob = _format_json(params_base) if params_base else None
    conn.execute(
        """
        INSERT INTO messages (
            id, chat_id, parent_id, role, status, content, created_at,
            attachments, params, request_id, supersedes_id
        ) VALUES (?, ?, ?, 'assistant', 'pending', '', ?, ?, ?, ?, ?)
        """,
        (
            new_id,
            chat_id,
            user_row["id"],
            now,
            _format_json(attachments_snapshot) or "[]",
            params_blob,
            request_id,
            assistant_id,
        ),
    )
    conn.commit()
    pending = _fetch_message(conn, chat_id, new_id)
    return {
        "previous": assistant_row,
        "pending": pending,
        "user": user_row,
        "attachments": attachments_snapshot,
        "params": params_base,
        "request_id": request_id,
        "idempotent": False,
    }


def cancel_pending_message(conn, chat_id: str, message_id: str) -> Dict[str, Any]:
    row = _fetch_message(conn, chat_id, message_id)
    if row.get("role") != "assistant":
        raise CancelValidationError("Only assistant messages can be cancelled")
    request_id = row.get("request_id")
    if not request_id:
        raise CancelValidationError("Message missing request_id")
    if row.get("status") != "pending":
        return {"updated": False, "status": row.get("status"), "request_id": request_id}
    conn.execute(
        "UPDATE messages SET status='cancelled' WHERE id=?",
        (message_id,),
    )
    conn.commit()
    return {"updated": True, "status": "cancelled", "request_id": request_id}
