"""Prompt service helpers."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List
from uuid import uuid4

ISO = lambda: datetime.utcnow().replace(microsecond=0).isoformat() + 'Z'


def _row_to_prompt(row) -> Dict[str, Any]:
    data = dict(row)
    tags = data.get('tags')
    if isinstance(tags, str):
        try:
            data['tags'] = json.loads(tags) if tags else None
        except json.JSONDecodeError:
            data['tags'] = None
    return data


def list_prompts(conn, q: str | None = None) -> List[Dict[str, Any]]:
    query = "SELECT id, title, text, tags, hotkey, created_at, updated_at FROM prompts"
    params: tuple[Any, ...] = ()
    if q and q.strip():
        term = f"%{q.strip()}%"
        query += " WHERE title LIKE ? OR text LIKE ?"
        params = (term, term)
    query += " ORDER BY datetime(updated_at) DESC"
    cursor = conn.execute(query, params)
    return [_row_to_prompt(row) for row in cursor.fetchall()]


def create_prompt(conn, *, title: str, text: str, tags: list[str] | None, hotkey: str | None) -> Dict[str, Any]:
    prompt_id = str(uuid4())
    now = ISO()
    conn.execute(
        """INSERT INTO prompts (id, title, text, tags, hotkey, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            prompt_id,
            title,
            text,
            json.dumps(tags, ensure_ascii=False) if tags is not None else None,
            hotkey,
            now,
            now,
        ),
    )
    conn.commit()
    cursor = conn.execute(
        "SELECT id, title, text, tags, hotkey, created_at, updated_at FROM prompts WHERE id=?",
        (prompt_id,),
    )
    return _row_to_prompt(cursor.fetchone())


def update_prompt(conn, *, prompt_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
    cursor = conn.execute(
        "SELECT id, title, text, tags, hotkey, created_at, updated_at FROM prompts WHERE id=?",
        (prompt_id,),
    )
    row = cursor.fetchone()
    if not row:
        raise KeyError('prompt_not_found')
    data = _row_to_prompt(row)
    for key, value in patch.items():
        if key in {'tags', 'hotkey'}:
            data[key] = value
        elif value is not None:
            data[key] = value
    data['updated_at'] = ISO()
    conn.execute(
        """UPDATE prompts SET title=?, text=?, tags=?, hotkey=?, updated_at=? WHERE id=?""",
        (
            data['title'],
            data['text'],
            json.dumps(data.get('tags'), ensure_ascii=False)
            if data.get('tags') is not None
            else None,
            data.get('hotkey'),
            data['updated_at'],
            prompt_id,
        ),
    )
    conn.commit()
    return data


def delete_prompt(conn, *, prompt_id: str) -> None:
    cursor = conn.execute("DELETE FROM prompts WHERE id=?", (prompt_id,))
    if cursor.rowcount == 0:
        raise KeyError('prompt_not_found')
    conn.commit()
