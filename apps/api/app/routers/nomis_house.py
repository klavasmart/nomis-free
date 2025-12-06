"""Aggregate Nomis house state for UI (climate, focus, continuum, metrics)."""

from __future__ import annotations

from datetime import datetime

from ..schemas import (
    ClimateState,
    ContinuumEvent,
    ContinuumState,
    FocusState,
    MetacognitionSample,
    MetricsState,
    NomisHouseState,
    PersonaInfo,
    SelfAuditState,
    WorkspaceEvents,
)

from fastapi import APIRouter

from memory import store as memory_store

from ..services import metrics as metrics_service
from core import metacognition

router = APIRouter(prefix="/api/nomis", tags=["nomis-house"])


def _load_persona_focus() -> tuple[PersonaInfo, FocusState]:
    focus = memory_store.load_focus() or {}
    persona = memory_store.load_identity() or {}
    self_block = persona.get("self", {}) if isinstance(persona, dict) else {}
    actor = self_block.get("identity", "Nomis")
    persona_info = PersonaInfo(
        name=str(actor),
        role=self_block.get("role"),
        mission=self_block.get("mission"),
    )
    tags = focus.get("tags") or []
    if not isinstance(tags, list):
        tags = []
    focus_state = FocusState(
        actor=str(actor),
        text=str(focus.get("focus") or ""),
        tags=[str(tag) for tag in tags if tag],
        source="memory/working_context.json",
    )
    return persona_info, focus_state


def _load_climate() -> ClimateState:
    history = memory_store.load_condensed_history(limit=1)
    climate = ClimateState(status="unknown", tone="unknown", comment="", last_update=None)
    if history:
        entry = history[-1]
        tone = entry.get("emotional_tone") or "unknown"
        comment = entry.get("summary")
        key_events = entry.get("key_events", [])
        if not comment and isinstance(key_events, list):
            comment = "; ".join(str(item) for item in key_events[:2])
        climate.tone = str(tone)
        climate.comment = comment or ""
        climate.last_update = entry.get("timestamp") or entry.get("time_range")
        if isinstance(tone, str) and tone.lower().startswith("спокой"):
            climate.status = "stable"
    return climate


def _load_self_audit() -> SelfAuditState:
    path = memory_store.SELFAUDIT_LAST_PATH
    if not path.exists():
        return SelfAuditState(status="unknown", last_run_at=None, summary="", flags=[])
    summary = path.read_text(encoding="utf-8")
    last_run_at = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    status = "ok" if "Соответствие" in summary else "warning"
    summary_line = summary.splitlines()[0] if summary else ""
    return SelfAuditState(status=status, last_run_at=last_run_at, summary=summary_line, flags=[])


def _load_continuum(limit: int = 5) -> ContinuumState:
    entries = memory_store.load_continuum(limit=limit)
    formatted: list[ContinuumEvent] = []
    for entry in entries:
        formatted.append(
            ContinuumEvent(
                id=entry.get("id") or entry.get("timestamp"),
                at=entry.get("timestamp"),
                intent=entry.get("intent"),
                source=entry.get("source"),
                summary=entry.get("summary"),
            )
        )
    return ContinuumState(recent_events=formatted)


def _load_workspace_events(limit: int = 5, scan_limit: int = 40) -> WorkspaceEvents:
    entries = memory_store.load_continuum(limit=scan_limit)
    highlights: list[ContinuumEvent] = []
    for entry in entries:
        if not entry.get("workspace_event"):
            continue
        highlights.append(
            ContinuumEvent(
                id=entry.get("id") or entry.get("timestamp"),
                at=entry.get("timestamp"),
                intent=entry.get("intent"),
                source=entry.get("source"),
                summary=entry.get("summary"),
            )
        )
    return WorkspaceEvents(highlights=highlights[-limit:])


def _load_metrics() -> MetricsState | None:
    snapshot = metrics_service.snapshot(limit=1)
    if not snapshot:
        return None
    entry = snapshot[-1]
    return MetricsState(**entry)


def _log_house_event() -> None:
    try:
        if hasattr(memory_store, "append_continuum_event"):
            memory_store.append_continuum_event(
                source="api/nomis/house",
                intent="house-view",
                summary="Архитектор просмотрел панель Дом Номиса",
            )
    except Exception:
        pass


@router.get("/house", response_model=NomisHouseState)
def nomis_house() -> NomisHouseState:
    persona_info, focus_state = _load_persona_focus()
    meta_snapshot = metacognition.analyze_state()
    timeline_points = [MetacognitionSample(**point) for point in metacognition.build_timeline()]

    state = NomisHouseState(
        persona=persona_info,
        focus=focus_state,
        climate=_load_climate(),
        self_audit=_load_self_audit(),
        continuum=_load_continuum(),
        workspace_events=_load_workspace_events(),
        metacognition_state=meta_snapshot.get("state"),
        metacognition_timeline=timeline_points,
        metrics=_load_metrics(),
        confidence_avg=meta_snapshot.get("avg_confidence"),
        confidence_last=meta_snapshot.get("last_confidence"),
        prediction_error_avg=meta_snapshot.get("avg_prediction_error"),
    )
    _log_house_event()
    return state
