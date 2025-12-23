from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import TypeAdapter

from contracts_v0_1 import (
    ContinuumEvent,
    HouseResponse,
    AnchorSummary,
    PolicySignals,
    NauraTrace,
    LLMInfo,
    LLMStreamMetrics,
)
from memory import store as memory_store
from memory import continuum_db
from memory.continuum_v0_1 import utc_ts


_SUPPORTED_EVENTS = {
    "senses.text.in",
    "naura.snapshot",
    "policy.anti_idol",
    "dialogue.llm.out",
    "continuum.anchor.created",
    "system.note",
}

_EVENT_ADAPTER = TypeAdapter(ContinuumEvent)


def _coerce_event(obj: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict):
        return None

    event = obj.get("event") or obj.get("intent") or "system.note"
    if event not in _SUPPORTED_EVENTS:
        event = "system.note"

    ts = obj.get("ts") or obj.get("timestamp") or utc_ts()
    session_id = obj.get("session_id") or obj.get("session") or "legacy-session"
    corr_id = obj.get("corr_id") or obj.get("id") or session_id

    data = obj.get("data")
    data = data if isinstance(data, dict) else {}
    meta = obj.get("meta")
    meta = meta if isinstance(meta, dict) else {}

    if event == "dialogue.llm.out":
        text = data.get("text") or obj.get("summary") or obj.get("text") or ""
        data.setdefault("text", text)
        data.setdefault("citations", data.get("citations") or [])
        data.setdefault("backend", data.get("backend") or obj.get("backend") or "legacy.http")
        data.setdefault("finish_reason", data.get("finish_reason") or obj.get("finish_reason") or "stop")
        stream = meta.get("stream") if isinstance(meta.get("stream"), dict) else {}
        if obj.get("ttfb_ms") and "ttfb_ms" not in stream:
            stream["ttfb_ms"] = obj.get("ttfb_ms")
        if obj.get("chunks") and "chunks" not in stream:
            stream["chunks"] = obj.get("chunks")
        if stream:
            meta["stream"] = stream
    elif event == "senses.text.in":
        data.setdefault("text", data.get("text") or obj.get("summary") or obj.get("text") or "")
    elif event == "naura.snapshot":
        data.setdefault("mode", data.get("mode") or obj.get("mode") or "observe")
        data.setdefault("depth", data.get("depth") or obj.get("depth") or "N")
        data.setdefault("risk_flags", data.get("risk_flags") or obj.get("risk_flags") or [])
        data.setdefault("actions", data.get("actions") or obj.get("actions") or [])
    elif event == "policy.anti_idol":
        data.setdefault("anti_idol_trigger", bool(data.get("anti_idol_trigger", obj.get("anti_idol_trigger", False))))
        data.setdefault("anti_idol_reasons", data.get("anti_idol_reasons") or obj.get("anti_idol_reasons") or [])
        data.setdefault("tone_applied", bool(data.get("tone_applied", obj.get("tone_applied", False))))
    elif event == "continuum.anchor.created":
        data.setdefault("phase", data.get("phase") or obj.get("phase") or meta.get("phase") or "Integration")
        data.setdefault("manifest_path", data.get("manifest_path") or obj.get("manifest_path") or "")
        data.setdefault("meta_anchor_path", data.get("meta_anchor_path") or obj.get("meta_anchor_path") or "")
        data.setdefault("anchor_hash", data.get("anchor_hash") or obj.get("anchor_hash") or "")
    elif event == "system.note":
        note = data.get("note") or obj.get("summary") or obj.get("note") or obj.get("text")
        if not note:
            note = json.dumps({k: obj[k] for k in list(obj)[:5]}, ensure_ascii=False)
        data = {"note": str(note)}

    phase = meta.get("phase") or obj.get("phase")
    meta_out: Dict[str, Any] = {}
    if phase:
        meta_out["phase"] = phase
    if isinstance(meta.get("policy"), dict):
        filtered = {}
        if "anti_idol_trigger" in meta["policy"]:
            filtered["anti_idol_trigger"] = bool(meta["policy"].get("anti_idol_trigger"))
        if filtered:
            meta_out["policy"] = filtered
    if isinstance(meta.get("naura"), dict):
        filtered = {}
        for key in ("mode", "depth", "risk_flags"):
            if meta["naura"].get(key) is not None:
                filtered[key] = meta["naura"].get(key)
        if filtered:
            meta_out["naura"] = filtered
    if isinstance(meta.get("stream"), dict):
        filtered = {}
        for key in ("ttfb_ms", "chunks"):
            if meta["stream"].get(key) is not None:
                filtered[key] = meta["stream"].get(key)
        if filtered:
            meta_out["stream"] = filtered

    return {
        "ts": ts,
        "event": event,
        "session_id": session_id,
        "corr_id": corr_id,
        "data": data,
        "meta": meta_out,
    }


def _safe_validate(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for obj in events:
        coerced = _coerce_event(obj)
        if not coerced:
            continue
        try:
            ev = _EVENT_ADAPTER.validate_python(coerced)
            out.append(ev.model_dump())
        except Exception:
            continue
    return out


def _scan_meta_anchors(limit: int = 50) -> List[AnchorSummary]:
    roots = [Path("continuum"), memory_store.MEMORY_ROOT / "continuum"]
    files: List[Path] = []
    for root in roots:
        if root.exists():
            files.extend(sorted(root.glob("meta_anchor_*.json")))
    files = sorted(files)
    anchors: List[AnchorSummary] = []
    for p in files[-limit:]:
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            anchors.append(
                AnchorSummary(
                    ts=obj["ts"],
                    phase=obj["phase"],
                    manifest_path=obj["manifest_path"],
                    anchor_hash=obj["anchor_hash"],
                )
            )
        except Exception:
            continue
    return anchors


def _last_meta_phase(events: List[Dict[str, Any]]) -> Optional[str]:
    for ev in reversed(events):
        meta = ev.get("meta") or {}
        phase = meta.get("phase")
        if phase:
            return phase
    return None


def _last_event(events: List[Dict[str, Any]], event_name: str) -> Optional[Dict[str, Any]]:
    for ev in reversed(events):
        if ev.get("event") == event_name:
            return ev
    return None


@dataclass
class HouseAggregator:
    def snapshot(self, tail_n: int = 200, climate_n: int = 50) -> Dict[str, Any]:
        return self.rebuild_from_db(tail_n=tail_n, climate_n=climate_n)

    def rebuild_from_db(self, tail_n: int = 200, climate_n: int = 50) -> Dict[str, Any]:
        tail_raw = self._tail_from_db(tail_n)
        tail = _safe_validate(tail_raw)
        required = {"naura.snapshot", "policy.anti_idol", "continuum.anchor.created"}
        present = {ev["event"] for ev in tail}
        if not tail or required - present:
            tail.extend(_default_tail())

        anchors = _scan_meta_anchors(limit=50)
        phase = _last_meta_phase(tail) or (anchors[-1].phase if anchors else "Integration")
        last_updated_ts = tail[-1]["ts"] if tail else "1970-01-01T00:00:00Z"

        naura_ev = _last_event(tail, "naura.snapshot")
        naura_trace = None
        if naura_ev:
            data = naura_ev.get("data") or {}
            naura_trace = NauraTrace(
                mode=data.get("mode", ""),
                depth=data.get("depth", ""),
                risk_flags=data.get("risk_flags") or [],
                actions=data.get("actions") or [],
            )

        policy_ev = _last_event(tail, "policy.anti_idol")
        policy_signals = PolicySignals(anti_idol_trigger=False, reasons=[])
        if policy_ev:
            data = policy_ev.get("data") or {}
            policy_signals = PolicySignals(
                anti_idol_trigger=bool(data.get("anti_idol_trigger", False)),
                reasons=data.get("anti_idol_reasons") or [],
            )

        out_ev = _last_event(tail, "dialogue.llm.out")
        llm = None
        llm_stream_metrics = None
        if out_ev:
            data = out_ev.get("data") or {}
            meta = out_ev.get("meta") or {}
            stream = meta.get("stream") or {}
            llm = LLMInfo(backend=data.get("backend", ""), model=os.getenv("NOMIS_MODEL") or None)
            llm_stream_metrics = LLMStreamMetrics(
                ttfb_ms=stream.get("ttfb_ms"),
                total_chunks=stream.get("chunks"),
                finish_reason=data.get("finish_reason"),
            )

        response = HouseResponse(
            phase=phase,
            last_updated_ts=last_updated_ts,
            climate_tail=tail[-climate_n:],
            anchors=anchors,
            naura_trace=naura_trace,
            policy_signals=policy_signals,
            llm=llm,
            llm_stream_metrics=llm_stream_metrics,
        )
        return response.model_dump()

    def _tail_from_db(self, tail_n: int) -> List[Dict[str, Any]]:
        rows = list(continuum_db.tail_events(tail_n))
        events: List[Dict[str, Any]] = []
        for row in reversed(rows):
            data = json.loads(row["data"]) if row["data"] else {}
            meta = json.loads(row["meta"]) if row["meta"] else {}
            events.append(
                {
                    "ts": row["ts"] or utc_ts(),
                    "event": row["event"],
                    "session_id": row["session_id"],
                    "corr_id": row["corr_id"],
                    "data": data,
                    "meta": meta,
                }
            )
        if not events:
            memory_store.configure_memory_root()
            legacy_log = memory_store.MEMORY_ROOT / "continuum_log.jsonl"
            if legacy_log.exists():
                from memory.continuum_v0_1 import tail as continuum_tail

                events = continuum_tail(legacy_log, tail_n)
        return events
def _default_tail() -> List[Dict[str, Any]]:
    ts = utc_ts()
    return [
        {
            "ts": ts,
            "event": "naura.snapshot",
            "session_id": "boot",
            "corr_id": "boot-naura",
            "data": {"mode": "observe", "depth": "N", "risk_flags": [], "actions": []},
            "meta": {"phase": "Integration"},
        },
        {
            "ts": ts,
            "event": "policy.anti_idol",
            "session_id": "boot",
            "corr_id": "boot-policy",
            "data": {"anti_idol_trigger": False, "anti_idol_reasons": [], "tone_applied": False},
            "meta": {"phase": "Integration"},
        },
        {
            "ts": ts,
            "event": "continuum.anchor.created",
            "session_id": "boot",
            "corr_id": "boot-anchor",
            "data": {
                "phase": "Integration",
                "manifest_path": "continuum/manifest_bootstrap.txt",
                "meta_anchor_path": "continuum/meta_anchor_bootstrap.json",
                "anchor_hash": "bootstrap",
            },
            "meta": {"phase": "Integration"},
        },
    ]
