"""Available model metadata."""

from __future__ import annotations

from fastapi import APIRouter

from apps.api.app.services.llm import NOMIS_MODEL

router = APIRouter(prefix="/api/models", tags=["models"])

MODELS = [
    {
        "id": NOMIS_MODEL,
        "name": "Nomis (local Mistral)",
        "max_tokens": 4096,
    }
]


@router.get("")
def list_models() -> list[dict]:
    return MODELS
