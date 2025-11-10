"""Available model metadata."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api/models", tags=["models"])

MODELS = [
    {"id": "nomis-stub", "name": "Nomis Stub", "max_tokens": 2048},
    {"id": "nomis-heavy", "name": "Nomis Heavy (GGUF)", "max_tokens": 4096},
]


@router.get("")
def list_models() -> list[dict]:
    return MODELS
