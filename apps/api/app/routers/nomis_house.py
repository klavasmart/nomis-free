"""Nomis House endpoint exposing contracts_v0_1.HouseResponse."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from service.conversation_engine import get_house_snapshot

router = APIRouter(prefix="/api/nomis", tags=["nomis-house"])


def _compute_organs_state(climate_tail: list[Dict[str, Any]]) -> Dict[str, str]:
    if not climate_tail:
        return {
            "Resonance": "weak",
            "Coherence": "weak",
            "Observation": "weak",
            "Mnemosphere": "weak",
            "Policy": "weak",
        }
    return {
        "Resonance": "ok",
        "Coherence": "ok",
        "Observation": "ok",
        "Mnemosphere": "ok",
        "Policy": "ok",
    }


@router.get("/house")
def nomis_house() -> JSONResponse:
    snapshot = get_house_snapshot()
    climate_tail = snapshot.get("climate_tail", [])
    climate = {
        "phase": snapshot.get("phase"),
        "last_updated_ts": snapshot.get("last_updated_ts"),
        "tail": climate_tail,
    }

    payload: Dict[str, Any] = dict(snapshot)
    payload["climate_tail"] = climate_tail
    payload["climate"] = climate
    payload["status"] = "ok" if climate_tail else "degraded"
    payload["organs"] = _compute_organs_state(climate_tail)
    return JSONResponse(payload)
