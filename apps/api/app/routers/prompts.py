"""Prompt CRUD endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..core.db import get_db
from ..schemas import PromptCreate, PromptOut, PromptUpdate
from ..services import prompts as prompt_svc

router = APIRouter(prefix="/api/prompts", tags=["prompts"])


@router.get("", response_model=list[PromptOut])
def list_prompts(q: str | None = None, db=Depends(get_db)) -> list[PromptOut]:
    rows = prompt_svc.list_prompts(db, q=q)
    return [PromptOut(**row) for row in rows]


@router.post("", response_model=PromptOut)
def create_prompt(payload: PromptCreate, db=Depends(get_db)) -> PromptOut:
    title = payload.title.strip()
    text = payload.text.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title is required")
    if not text:
        raise HTTPException(status_code=400, detail="Text is required")
    row = prompt_svc.create_prompt(
        db,
        title=title,
        text=text,
        tags=payload.tags,
        hotkey=(payload.hotkey or '').strip() or None,
    )
    return PromptOut(**row)


@router.patch("/{prompt_id}", response_model=PromptOut)
def update_prompt(prompt_id: str, payload: PromptUpdate, db=Depends(get_db)) -> PromptOut:
    dumper = getattr(payload, 'model_dump', None)
    if callable(dumper):
        patch = dumper(exclude_unset=True)
    else:
        patch = payload.dict(exclude_unset=True)  # type: ignore[attr-defined]
    if 'title' in patch:
        patch['title'] = patch['title'].strip()
        if not patch['title']:
            raise HTTPException(status_code=400, detail="Title is required")
    if 'text' in patch:
        patch['text'] = patch['text'].strip()
        if not patch['text']:
            raise HTTPException(status_code=400, detail="Text is required")
    if 'hotkey' in patch:
        patch['hotkey'] = (patch['hotkey'] or '').strip() or None
    try:
        row = prompt_svc.update_prompt(db, prompt_id=prompt_id, patch=patch)
    except KeyError:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return PromptOut(**row)


@router.delete("/{prompt_id}")
def delete_prompt(prompt_id: str, db=Depends(get_db)) -> dict:
    try:
        prompt_svc.delete_prompt(db, prompt_id=prompt_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return {"ok": True}
