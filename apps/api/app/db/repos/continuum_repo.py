"""Continuum persistence helpers (facets, scrolls, events)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from apps.api.app.db.models.continuum import DialogueEvent, Scroll, ScrollTag, StateSnapshot


def safe_add_dialogue_event(
    db: Session,
    *,
    conversation_id: Optional[str],
    speaker: str,
    content: str,
    meta: Optional[dict[str, Any]] = None,
    occurred_at: Optional[datetime] = None,
) -> None:
    """Persist a dialogue event without raising on commit in callers."""
    db.add(
        DialogueEvent(
            conversation_id=conversation_id,
            speaker=speaker,
            content=content,
            occurred_at=occurred_at,
            meta=meta or {},
        )
    )


def safe_add_snapshot(
    db: Session,
    *,
    conversation_id: Optional[str],
    state: dict[str, Any],
    invariants: Optional[dict[str, Any]] = None,
    note: Optional[str] = None,
) -> None:
    db.add(
        StateSnapshot(
            conversation_id=conversation_id,
            state=state,
            invariants=invariants,
            note=note,
        )
    )


def create_scroll(
    db: Session,
    *,
    title: str,
    body: str,
    author: str,
    facet_id: Optional[int] = None,
    tags: Optional[list[str]] = None,
) -> Scroll:
    scroll = Scroll(title=title, body=body, author=author, facet_id=facet_id)
    db.add(scroll)
    db.flush()
    for tag in tags or []:
        db.add(ScrollTag(scroll_id=scroll.scroll_id, tag=tag))
    return scroll
