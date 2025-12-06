"""Helpers for deriving metacognitive signals from the continuum."""

from __future__ import annotations

from statistics import mean
from typing import Any

from memory import store as memory_store

STATE_STABLE = "stable"
STATE_DRIFT = "drift"
STATE_OVERCONFIDENT = "overconfident"
STATE_UNCERTAIN = "uncertain"


def _safe_mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(mean(values), 3)


def analyze_state(window: int = 40) -> dict[str, Any]:
    """Compute confidence/error aggregates and derive a qualitative state."""

    entries = memory_store.load_continuum(limit=window)
    dialogues = [entry for entry in entries if entry.get("intent") == "dialogue"]
    confidences = [
        float(entry["confidence"])
        for entry in dialogues
        if isinstance(entry.get("confidence"), (int, float))
    ]
    avg_conf = _safe_mean(confidences)
    last_conf = confidences[-1] if confidences else None

    errors = [
        float(entry["prediction_error"])
        for entry in entries
        if isinstance(entry.get("prediction_error"), (int, float))
    ]
    avg_error = _safe_mean(errors)
    last_error = errors[-1] if errors else None

    drop = None
    if avg_conf is not None and last_conf is not None:
        drop = round(avg_conf - last_conf, 3)

    state = STATE_STABLE
    if avg_error is not None and avg_error >= 0.5:
        state = STATE_DRIFT
    elif (
        avg_error is not None
        and avg_error >= 0.35
        and last_conf is not None
        and last_conf >= 0.8
    ):
        state = STATE_OVERCONFIDENT
    elif last_conf is not None and last_conf <= 0.4:
        state = STATE_UNCERTAIN
    elif drop is not None and drop >= 0.25 and last_conf is not None and last_conf <= 0.55:
        state = STATE_DRIFT
    elif avg_conf is not None and avg_conf <= 0.45:
        state = STATE_UNCERTAIN

    return {
        "avg_confidence": avg_conf,
        "last_confidence": last_conf,
        "avg_prediction_error": avg_error,
        "last_prediction_error": last_error,
        "state": state,
    }


def build_timeline(points: int = 20, scan_limit: int = 60) -> list[dict[str, Any]]:
    """Return up to ``points`` continuum samples highlighting confidence/error."""

    entries = memory_store.load_continuum(limit=scan_limit)
    timeline: list[dict[str, Any]] = []
    for entry in entries:
        if entry.get("intent") not in {"dialogue", "intent-prediction"}:
            continue
        timeline.append(
            {
                "at": entry.get("timestamp"),
                "intent": entry.get("intent"),
                "confidence": entry.get("confidence"),
                "prediction_error": entry.get("prediction_error"),
            }
        )
    return timeline[-points:]


__all__ = ["analyze_state", "build_timeline", "STATE_STABLE", "STATE_DRIFT", "STATE_OVERCONFIDENT", "STATE_UNCERTAIN"]
