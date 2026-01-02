"""Conversation engine shared between CLI (chat_api) and future HTTP adapters."""

from __future__ import annotations

import io
import json
import logging
import os
import tarfile
import uuid
from collections import deque
from collections.abc import Callable, Mapping, MutableMapping
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from boot.health import get_health_snapshot
from core import policy, subject_adapter
from core.facets import loki_linguist
from core.brain import NomisBrain
from core.memory import Memory
from core.state import get_internal_state as read_internal_state
from interfaces import chat_loop
from llm_engine import runner as llm_runner
from memory import condense as memory_condense
from memory import store as memory_store
from memory import tasks as memory_tasks
from memory import continuum_db
from memory.continuum_v0_1 import append_event as append_continuum_event_v0_1, utc_ts
from service.house import HouseAggregator
from naura.integration import apply_naura_layer, evaluate_naura
from naura.modes import (
    DEFAULT_SESSION_MODE,
    SESSION_MODES,
    normalize_naura_mode as _normalize_naura_mode,
)
from naura.rituals import (
    annotate_checkin_status as naura_annotate_checkin_status,
    consume_entry_ritual,
    entry_questions_payload,
    generate_exit_actions,
)
from naura.session import NauraSession
from naura.state import UserState, initial_user_state
from self_audit import check_identity as self_audit
from service import backend_policy, context_provider

try:  # pragma: no cover - voice layer may be optional in tests
    from voice.speech_out import speak_text
except Exception:  # pragma: no cover - graceful fallback when voice absent

    # type: ignore[redef]
    def speak_text(text: str, privacy_mode: bool = False) -> None:
        mode_tag = "PRIV" if privacy_mode else "VOICE"
        print(f"[{mode_tag}] {text}")


TZ = ZoneInfo("Europe/Chisinau")
STRESS_THRESHOLD = 2
NAURA_RITUALS_ENABLED = os.getenv("NAURA_RITUALS", "1") not in {"0", "false", "False"}
NAURA_TECH_SESSION = os.getenv("NOMIS_TECH_SESSION", "0") not in {"", "0", "false", "False"}
NAURA_DEFAULT_MODE = DEFAULT_SESSION_MODE
NAURA_ALLOWED_MODES = SESSION_MODES
normalize_naura_mode = _normalize_naura_mode
DEFAULT_CHANNEL = "cli"
DEFAULT_ARCHETYPE_BIAS = {"nomis": 0.6, "loki": 0.2, "coder": 0.2}

BACKEND_PROFILE_FAST = "fast"
BACKEND_PROFILE_DEEP = "deep"
BACKEND_PROFILE_SAFE = "safe"
DEFAULT_BACKEND_PROFILE = BACKEND_PROFILE_FAST
_HARD_STOP_FLAGS = {"crisis", "overheat", "dissociation_risk", "escape_mode"}
_CONTRACTS_STRICT = os.getenv("NOMIS_STRICT_CONTRACTS", "0") not in {"0", "false", "False", ""}
_HOUSE_AGGREGATOR = HouseAggregator()


def _normalize_channel(value: Any | None) -> str:
    if value is None:
        return DEFAULT_CHANNEL
    text = str(value).strip()
    return text or DEFAULT_CHANNEL


def _as_bool(value: Any | None) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "on"}


def _ensure_archetype_bias(meta: MutableMapping[str, Any]) -> dict[str, float]:
    bias = meta.get("archetype_bias")
    normalized = dict(DEFAULT_ARCHETYPE_BIAS)
    if isinstance(bias, Mapping):
        for key in normalized:
            raw = bias.get(key)
            try:
                normalized[key] = float(raw)
            except (TypeError, ValueError):
                pass
    meta["archetype_bias"] = normalized
    return normalized


def _continuum_v0_path() -> Path:
    memory_store.configure_memory_root()
    return memory_store.MEMORY_ROOT / "continuum_log.jsonl"


def _emit_v0_event(event: str, session_id: str, corr_id: str, data: dict[str, Any], meta: dict[str, Any]) -> None:
    payload = {
        "ts": utc_ts(),
        "event": event,
        "session_id": session_id,
        "corr_id": corr_id,
        "data": data,
        "meta": meta or {},
    }
    try:
        append_continuum_event_v0_1(_continuum_v0_path(), payload)
    except Exception:
        logger.debug("Failed to append v0.1 continuum event", exc_info=True)


def _resolve_phase(meta: Mapping[str, Any] | None) -> str:
    if not meta:
        return "Integration"
    phase = meta.get("phase")
    if isinstance(phase, str) and phase.strip():
        return phase.strip()
    ctx = meta.get("context") if isinstance(meta, Mapping) else None
    if isinstance(ctx, Mapping):
        value = ctx.get("phase")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "Integration"


def _normalize_citations(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    citations: list[dict[str, Any]] = []
    for idx, item in enumerate(raw, start=1):
        if isinstance(item, Mapping):
            path_value = item.get("path") or item.get("filename") or "source"
            citations.append(
                {
                    "idx": int(item.get("idx", idx)),
                    "title": str(item.get("title") or Path(str(path_value)).name),
                    "path": str(path_value),
                    "snippet": str(item.get("snippet") or item.get("highlight") or ""),
                    "chunk_id": item.get("chunk_id"),
                    "score": item.get("score"),
                }
            )
        else:
            citations.append(
                {
                    "idx": idx,
                    "title": "source",
                    "path": "",
                    "snippet": str(item),
                }
            )
    return citations


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    )


def _continuum_jsonl_path() -> Path:
    memory_store.configure_memory_root()
    return memory_store.MEMORY_ROOT / "continuum_log.jsonl"


def _append_v0_1_safe(event_obj: dict[str, Any]) -> None:
    try:
        append_continuum_event_v0_1(_continuum_jsonl_path(), event_obj)
    except Exception:
        if _CONTRACTS_STRICT:
            raise
        logger.debug("continuum v0.1 append failed", exc_info=True)


def _phase_from_meta(meta: Mapping[str, Any] | None) -> str:
    if not meta:
        return "Integration"
    phase = meta.get("phase")
    if isinstance(phase, str) and phase.strip():
        return phase.strip()
    ctx = meta.get("context") if isinstance(meta, Mapping) else None
    if isinstance(ctx, Mapping):
        value = ctx.get("phase")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "Integration"


def _to_v0_1_citations(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    citations: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        path_value = item.get("path") or item.get("filename") or "source"
        citations.append(
            {
                "idx": int(item.get("idx", len(citations) + 1)),
                "title": str(item.get("title") or Path(str(path_value)).name),
                "path": str(path_value),
                "snippet": str(item.get("snippet") or item.get("highlight") or ""),
                "chunk_id": item.get("chunk_id"),
                "score": item.get("score"),
            }
        )
    return citations


def select_backend_profile(
    naura_depth: str | None,
    naura_mode: str | None,
    risk_flags: Iterable[str] | None,
) -> str:
    """Return backend profile name based on Naura signals."""

    flags = {str(flag) for flag in risk_flags or [] if flag}
    if flags & _HARD_STOP_FLAGS:
        return BACKEND_PROFILE_SAFE
    if naura_depth in {"F", "M", "E"}:
        return BACKEND_PROFILE_DEEP
    return BACKEND_PROFILE_FAST

memory_store.configure_memory_root()
brain = NomisBrain()
memory = Memory()
logger = logging.getLogger(__name__)

subject_adapter.set_context_provider(context_provider.fetch_context_chunks)


def _refresh_memory_root() -> Path:
    """Apply environment overrides and return current memory root."""

    root = memory_store.configure_memory_root()
    try:
        brain.reload_memory()
    except Exception:
        pass
    return root


def _session_log_path() -> Path:
    return memory_store.MEMORY_ROOT / "session_active.txt"


POLICY_COMMAND_MAP: dict[str, str] = {
    ":edit_architect_profile": "architect_profile",
    ":delete_backups": "delete_backups",
    ":clear_continuum": "clear_continuum",
    ":reset_condensed_history": "reset_condensed_history",
    ":disable_self_audit": "disable_self_audit",
    ":alter_status_logic": "alter_status_logic",
}


def _emit_naura_exit_actions(session: "SessionState") -> list[dict[str, str]]:
    state = session.naura_meta.get("naura_state")
    mapping = state if isinstance(state, Mapping) else None
    actions = generate_exit_actions(mapping)
    if not actions:
        return []
    try:
        memory_store.append_continuum_event(
            source="Naura",
            intent="naura-exit",
            summary="Наура завершает сессию и предлагает ритуал выхода",
            extra={"session_id": session.session_id, "actions": actions},
        )
    except Exception:
        pass
    return actions


def _persist_naura_session_summary(
    session: "SessionState",
    exit_actions: list[dict[str, str]],
) -> None:
    if not getattr(session, "naura_session", None):
        return

    try:
        summary = session.naura_session.close(exit_actions=exit_actions)
    except Exception:
        return

    summary_text = (
        f"Наура закрыла сессию {session.session_id} в режиме {summary['mode']}"
        f" на глубине {summary['depth']}"
    )
    try:
        memory_store.append_continuum_event(
            source="Naura",
            intent="naura-session",
            summary=summary_text,
            extra={
                "session_id": session.session_id,
                "naura": summary,
                "naura_mode": summary["mode"],
            },
            confidence=0.82,
        )
    except Exception:
        pass


def _default_naura_meta() -> dict[str, Any]:
    state = initial_user_state()
    return {
        "naura_state": asdict(state),
        "naura_last_depth": "G",
        "naura_last_mode": "CHAT_LIGHT",
        "naura_mode": NAURA_DEFAULT_MODE,
        "entry_check_pending": False,
    }


_USER_STATE_FIELDS = {field.name for field in fields(UserState)}


def _deserialize_user_state(snapshot: Mapping[str, Any] | None) -> UserState:
    """Convert stored mapping into ``UserState`` with safe defaults."""

    if not isinstance(snapshot, Mapping):
        return initial_user_state()
    payload = {k: snapshot[k] for k in _USER_STATE_FIELDS if k in snapshot}
    flags = payload.get("flags")
    if isinstance(flags, (list, tuple, set)):
        payload["flags"] = set(flags)
    return UserState(**payload)


def _current_naura_mode(session: "SessionState") -> str:
    stored = session.naura_meta.get("naura_mode")
    normalized = normalize_naura_mode(stored)
    session.naura_meta["naura_mode"] = normalized
    return normalized


def _set_naura_mode(session: "SessionState", handle: "ConversationHandle", mode: Any) -> str:
    normalized = normalize_naura_mode(mode)
    session.naura_meta["naura_mode"] = normalized
    handle.meta["naura_mode"] = normalized
    return normalized


def _clean_naura_state(state: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(state, Mapping):
        return None
    cleaned = dict(state)
    flags = cleaned.get("flags")
    if isinstance(flags, set):
        cleaned["flags"] = sorted(str(flag) for flag in flags)
    return cleaned


def _build_naura_snapshot(
    session: "SessionState",
    *,
    mode: str | None = None,
) -> dict[str, Any]:
    """Return canonical Naura surface signals for response payloads."""

    resolved_mode = mode or _current_naura_mode(session)
    depth = str(session.naura_meta.get("naura_last_depth") or "G")
    state = session.naura_meta.get("naura_state")
    flags: list[str] = []
    if isinstance(state, Mapping):
        raw_flags = state.get("flags") or []
        if isinstance(raw_flags, Mapping):
            raw_flags = raw_flags.values()
        if isinstance(raw_flags, (list, tuple, set)):
            flags = [str(flag) for flag in raw_flags if flag]
    return {"mode": resolved_mode, "depth": depth, "flags": flags}


def _ensure_naura_extra(
    session: "SessionState",
    payload: dict[str, Any],
    *,
    mode: str | None = None,
) -> None:
    snapshot = _build_naura_snapshot(session, mode=mode)
    block = payload.get("naura")
    if isinstance(block, Mapping):
        block = dict(block)
    else:
        block = {}

    block.setdefault("mode", snapshot["mode"])
    block.setdefault("depth", snapshot["depth"])
    block.setdefault("flags", snapshot["flags"])

    enriched_payload = session.naura_meta.get("pending_payload") or session.naura_meta.get(
        "naura_last_payload"
    )
    if isinstance(enriched_payload, Mapping):
        decision_block = enriched_payload.get("decision")
        state_block = _clean_naura_state(enriched_payload.get("state"))
        if decision_block:
            block["decision"] = decision_block
        if state_block and "state" not in block:
            block["state"] = state_block

    payload["naura"] = block


def _record_naura_turn(session: "SessionState", payload: Mapping[str, Any] | None) -> None:
    """Mirror Naura decisions into structured session log."""

    if not payload or not getattr(session, "naura_session", None):
        return

    state_obj = _deserialize_user_state(payload.get("state"))
    decision = payload.get("decision") or {}
    depth = decision.get("depth", "G")
    mode = decision.get("mode", "CHAT_LIGHT")
    topics = payload.get("topics") or []
    messages = payload.get("messages")
    summary = None
    if isinstance(messages, list) and messages:
        summary = messages[-1]
    session.naura_session.record_turn(
        state=state_obj,
        depth=depth,
        mode=mode,
        topics=topics,
        summary=summary,
    )


def _naura_flags(session: "SessionState") -> set[str]:
    state = session.naura_meta.get("naura_state")
    if isinstance(state, Mapping):
        flags = state.get("flags")
        if isinstance(flags, (list, tuple, set)):
            return {str(flag) for flag in flags if flag}
    return set()


def _meta_layer_allows_deep(session: "SessionState") -> bool:
    flags = _naura_flags(session)
    return not any(flag in {"crisis", "overheat"} for flag in flags)



def _summarize_working_context() -> tuple[str, str]:
    ctx = brain.focus if isinstance(
        brain.focus, dict) else memory_store.load_working_context() or {}
    focus = ctx.get("focus") or "не задан"
    next_step = ctx.get("next_step") or "не задан"
    notes = [note for note in ctx.get("notes", []) if isinstance(note, str)]
    notes_snippet = "; ".join(notes[:3]) if notes else "заметок нет"
    text = f"Фокус: {focus}. Следующий шаг: {next_step}. Заметки: {notes_snippet}."
    voice = f"Фокус {focus}. Следующий шаг {next_step}."
    return text, voice


def _summarize_persona() -> tuple[str, str]:
    identity_block = (
        brain.persona if isinstance(
            brain.persona, dict) else memory_store.load_identity()
    )
    identity = identity_block.get("self", {}) if isinstance(
        identity_block, dict) else {}
    name = identity.get("identity", "Nomis")
    role = identity.get("role", "постоянный интеллект")
    values = identity.get("values")
    values_line = ""
    if isinstance(values, list) and values:
        values_line = f"Ценности: {', '.join(values[:3])}."
    elif isinstance(values, str) and values:
        values_line = f"Ценности: {values}."
    text = f"Я {name}, моя роль — {role}. {values_line}".strip()
    voice = f"Я {name}, твой {role}."
    return text, voice


def _summarize_architect_profile() -> tuple[str, str]:
    profile = brain.architect_profile or memory_store.load_architect_profile() or {}
    designation = profile.get("designation", "Архитектор")
    name_public = profile.get("name_public")
    expectations = profile.get("core_expectations") or []
    address = profile.get("protocol_of_address") or []
    display = f"{designation} {name_public}".strip(
    ) if name_public else designation
    expectations_line = f"Ожидания: {', '.join(expectations[:3])}." if expectations else ""
    address_line = f"Допустимые обращения: {', '.join(address)}." if address else ""
    text = f"Для меня ты — {display}. {address_line} {expectations_line}".strip(
    )
    voice = f"Ты для меня {display}."
    return text, voice


def _summarize_todos() -> tuple[str, str]:
    tasks_payload = memory_tasks.load_tasks()
    tasks = tasks_payload.get("tasks") if isinstance(
        tasks_payload, dict) else []
    open_tasks = [task for task in tasks if isinstance(
        task, dict) and task.get("status") != "done"]
    if not open_tasks:
        text = "Открытых задач нет."
        voice = "Открытых задач нет."
        return text, voice
    snippets = []
    for task in open_tasks[:3]:
        title = task.get("title") or "без названия"
        status = task.get("status", "pending")
        snippets.append(f"{title} ({status})")
    text = "Открытые задачи: " + "; ".join(snippets) + "."
    voice = "Открытые задачи: " + "; ".join(snippets)
    return text, voice


MEMORY_INSPECTORS: dict[str, Callable[[], tuple[str, str]]] = {
    "memory/working_context.json": _summarize_working_context,
    "memory/persona_memory.json": _summarize_persona,
    "memory/architect_profile.json": _summarize_architect_profile,
    "memory/todos.json": _summarize_todos,
}

EXPECTED_INTENT_VALUES = {"dialogue", "command"}


def _load_expected_intent() -> str:
    """Return stored expected intent (dialogue/command) with dialogue default."""

    try:
        focus = memory_store.load_working_context() or {}
    except Exception:
        focus = {}
    if not isinstance(focus, dict):
        focus = {}
    value = focus.get("expected_intent")
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in EXPECTED_INTENT_VALUES:
            return lowered
    return "dialogue"


def _store_expected_intent(value: str) -> None:
    normalized = value if value in EXPECTED_INTENT_VALUES else "dialogue"
    try:
        focus = memory_store.load_working_context() or {}
    except Exception:
        focus = {}
    if not isinstance(focus, dict):
        focus = {}
    if focus.get("expected_intent") == normalized:
        return
    updated = dict(focus)
    updated["expected_intent"] = normalized
    try:
        memory_store.save_working_context(updated)
    except Exception:
        pass


def _classify_architect_intent(text: str) -> str:
    normalized = (text or "").strip().lower()
    if not normalized:
        return "dialogue"
    if normalized.startswith("memory/"):
        return "command"
    if normalized.startswith("memory "):
        return "command"
    if normalized.startswith(":"):
        return "command"
    return "dialogue"


def _log_intent_prediction(session: SessionState, expected: str, actual: str) -> dict[str, Any]:
    error = 0.0 if expected == actual else 1.0
    summary = (
        f"Ожидал {expected}, получил {actual}"
        if error
        else f"Прогноз совпал: {expected}"
    )
    confidence = 0.9 if error == 0.0 else 0.55
    payload = {
        "expected_intent": expected,
        "actual_intent": actual,
        "prediction_error": error,
        "session_id": session.session_id,
    }
    try:
        memory_store.append_continuum_event(
            source="Nomis",
            intent="intent-prediction",
            summary=summary,
            extra=payload,
            confidence=confidence,
        )
    except Exception:
        pass
    return payload


def _resolve_memory_inspector(query: str) -> tuple[str, Callable[[], tuple[str, str]]] | None:
    normalized = query.strip()
    inspector = MEMORY_INSPECTORS.get(normalized)
    if inspector:
        return normalized, inspector

    lowered = normalized.lower()
    for canonical, handler in MEMORY_INSPECTORS.items():
        prefix = canonical.lower()
        if prefix.endswith(".json"):
            prefix = prefix[:-5]
        if lowered.startswith(prefix):
            return canonical, handler
    return None


def _architect_display(brain: NomisBrain) -> str:
    profile = brain.architect_profile or {}
    designation = profile.get("designation", "Архитектор")
    public_name = profile.get("name_public")
    if public_name:
        return f"{designation} {public_name}".strip()
    return designation


def _shorten_text(text: str, limit: int = 240) -> str:
    normalized = (text or "").strip()
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 1].rstrip() + "…"


NEGATIVE_CONFIDENCE_TOKENS = [
    "не уверен",
    "не уверена",
    "не могу",
    "не знаю",
    "не могу знать",
    "возможно",
    "могу только",
]


def _estimate_confidence(
    kind: str,
    response_text: str,
    extras: dict[str, Any] | None = None,
    bundle: dict[str, Any] | None = None,
) -> float:
    score = 0.7
    text_lower = (response_text or "").lower()
    extras = extras or {}
    bundle = bundle or {}
    context_used = False

    if kind == "command":
        score = 0.9
        context_used = True
    elif kind == "memory-report" or extras.get("requested_memory"):
        score = max(score, 0.85)
        context_used = True

    for token in NEGATIVE_CONFIDENCE_TOKENS:
        if token in text_lower:
            score -= 0.2

    route = bundle.get("route") or {}
    if isinstance(route, dict) and route.get("memory_snippets"):
        score += 0.05
        context_used = True

    ensembles = bundle.get("ensembles") or {}
    if isinstance(ensembles, dict) and ensembles.get("memory_snippets"):
        score += 0.05
        context_used = True

    tools_meta = bundle.get("tools") or bundle.get("commands")
    if isinstance(tools_meta, dict) and tools_meta.get("executed"):
        score += 0.05
        context_used = True

    if not context_used:
        score -= 0.15

    score = max(0.05, min(score, 0.99))
    return round(score, 2)


def _log_event(
    source: str,
    intent: str,
    summary: str,
    *,
    decision: str | None = None,
    extra: dict[str, Any] | None = None,
    confidence: float | None = None,
    workspace_event: bool = False,
) -> None:
    try:
        if hasattr(memory_store, "append_continuum_event"):
            memory_store.append_continuum_event(
                source=source,
                intent=intent,
                summary=summary,
                decision=decision,
                extra=extra,
                confidence=confidence,
                workspace_event=workspace_event,
            )
        else:  # pragma: no cover - compatibility branch
            payload = {
                "source": source,
                "summary": summary,
                "intent": intent,
            }
            if decision:
                payload["decision"] = decision
            if extra:
                payload.update(extra)
            if confidence is not None:
                payload["confidence"] = confidence
            if workspace_event:
                payload["workspace_event"] = True
            memory_store.append_continuum(payload)
    except Exception:  # pragma: no cover - continuum logging must never break flow
        pass


def _log_naura_checkin(session: "SessionState", signals: Mapping[str, Any]) -> None:
    """Write a continuum entry describing resolved Naura check-in signals."""

    if not signals:
        return
    normalized = {key: signals[key] for key in signals}
    summary_bits: list[str] = []
    sleep_hours = signals.get("last_sleep_hours")
    meal_hours = signals.get("last_meal_hours")
    energy_score = signals.get("self_energy_0_10")
    if sleep_hours is not None:
        summary_bits.append(f"сон {sleep_hours}ч назад")
    if meal_hours is not None:
        summary_bits.append(f"еда {meal_hours}ч назад")
    if energy_score is not None:
        summary_bits.append(f"энергия {energy_score}/10")
    summary = "; ".join(summary_bits) if summary_bits else "сигналы получены"
    _log_event(
        "Naura",
        "naura-checkin",
        f"Наура зафиксировала check-in: {summary}.",
        extra={
            "session_id": session.session_id,
            "naura_checkin": {"pending": False, "signals": normalized},
        },
        confidence=0.78,
    )


def _log_memory_request(path: str, summary: str, brain: NomisBrain) -> None:
    architect = _architect_display(brain)
    _log_event(
        architect,
        "memory-request",
        f"Архитектор запросил просмотр {path}",
        decision="изучить состояние памяти",
        confidence=0.9,
    )
    _log_event(
        "Nomis",
        "memory-report",
        f"Сводка по {path}: {_shorten_text(summary)}",
        decision="сводка предоставлена",
        confidence=0.9,
    )


def _log_architect_input(session: SessionState, intent: str, text: str) -> None:
    channel = getattr(session, "channel", DEFAULT_CHANNEL)
    _log_event(
        session.architect_display,
        intent,
        _shorten_text(text),
        extra={"meta": {"channel": channel}},
    )


def _read_condensed_tail(limit: int = 2) -> str:
    path = memory_store.MEMORY_ROOT / "condensed_history.jsonl"
    if not path.exists():
        return ""

    tail = deque(maxlen=limit)
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            normalized = line.rstrip("\n")
            if normalized:
                tail.append(normalized)
    return "\n".join(tail)


def _run_manual_backup() -> tuple[Path, list[str]]:
    memory_tasks.load_tasks()  # ensure todos file exists before archiving

    timestamp = datetime.now(TZ).strftime("%Y%m%dT%H%M%S")
    archive_path = memory_store.MEMORY_ROOT / f"backup_manual_{timestamp}.tar"

    files_to_pack = [
        ("memory/persona_memory.json", memory_store.PERSONA_PATH, "persona_memory"),
        ("memory/architect_profile.json",
         memory_store.ARCHITECT_PROFILE_PATH, "architect_profile"),
        ("memory/working_context.json",
         memory_store.WORKING_CONTEXT_PATH, "working_context"),
        ("memory/self_audit_last.txt",
         memory_store.SELFAUDIT_LAST_PATH, "self_audit_last"),
        ("memory/todos.json", memory_tasks.todos_path(), "todos"),
    ]

    condensed_tail = _read_condensed_tail()
    included_components: list[str] = []

    with tarfile.open(archive_path, "w") as archive:
        for arcname, path, label in files_to_pack:
            if path.exists():
                archive.add(path, arcname=arcname)
                included_components.append(label)

        if condensed_tail:
            data = condensed_tail.encode("utf-8")
            info = tarfile.TarInfo("memory/condensed_history_tail.jsonl")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
            included_components.append("condensed_history_tail")

    return archive_path, included_components


def _append_session_log(lines: list[str]) -> None:
    log_path = _session_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        for line in lines:
            handle.write(line + "\n")


def _session_stamp() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _log_session_start(session: SessionState, audit_summary: str, audit_ok: bool) -> None:
    stamp = _session_stamp()
    _append_session_log(
        [
            f"[{stamp}] session_start = true",
            f"[{stamp}] session_open = true",
            f"session_id = {session.session_id}",
            f"architect = {session.architect_display}",
            f"audit_summary = {audit_summary}",
            f"audit_status = {'ok' if audit_ok else 'failed'}",
        ]
    )


def _log_session_end(session: SessionState, reason: str) -> None:
    stamp = _session_stamp()
    _append_session_log(
        [
            f"[{stamp}] session_end = true",
            f"[{stamp}] session_open = false",
            f"session_id = {session.session_id}",
            f"exit_reason = {reason}",
            "",
        ]
    )


def _format_reply(bundle: dict[str, Any], debug_mode: bool) -> str:
    raw_reply = bundle.get("response") or ""
    normal_reply = bundle.get("normal_response") or ""

    if debug_mode:
        return raw_reply or normal_reply

    formatted = chat_loop.format_reply_for_architect(raw_reply)
    if formatted:
        return formatted
    if normal_reply:
        return normal_reply
    return raw_reply


def _format_status_snapshot(snapshot: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    internal_state = snapshot.get("internal_state") or {}
    mood = internal_state.get("mood", "неизвестно")
    connection = internal_state.get("connection_quality", "unknown")
    stress = internal_state.get("stress_level")
    policy_ok = bool(snapshot.get("policy_ok"))
    last_backup = snapshot.get("backup_last_written") or "—"
    last_backup_name = Path(last_backup).name if last_backup not in {
                            "", "—"} else last_backup
    silence = bool(snapshot.get("silence_flagged"))

    status_line = (
        f"состояние — {mood}; связь — {connection}; policy_ok — {str(policy_ok).lower()}; "
        f"последний бэкап — {last_backup}; тишина — {str(silence).lower()}"
    )
    if stress is not None:
        status_line += f"; стресс — {stress}"

    tasks_text, tasks_voice = _summarize_todos()
    report_text = f"Диагностика: {status_line}. {tasks_text}"
    voice_text = f"Диагностика: состояние {mood}, связь {connection}, бэкап {last_backup_name}."

    extras = {
        "mood": mood,
        "stress_level": stress,
        "connection_quality": connection,
        "policy_ok": policy_ok,
        "silence_flagged": silence,
        "last_backup_path": last_backup,
        "last_backup_name": last_backup_name,
        "tasks": tasks_text,
    }
    return report_text, voice_text, extras


def _safe_speak(text: str, privacy: bool) -> None:
    try:
        if text:
            speak_text(text, privacy_mode=privacy)
    except Exception:  # pragma: no cover - voice failures should not break core flow
        pass


def _make_response(
    session: SessionState,
    *,
    rtype: str,
    text: str,
    voice_text: str,
    voice_privacy: bool,
    continuum_logged: bool,
    extras: dict[str, Any] | None = None,
    play_voice: bool = True,
    confidence: float | None = None,
) -> dict[str, Any]:
    payload_extras = {"session_id": session.session_id}
    if extras:
        payload_extras.update(extras)
    _ensure_naura_extra(session, payload_extras)
    if play_voice:
        _safe_speak(voice_text, voice_privacy)
        payload_extras.setdefault("voice_emitted", True)
    else:
        payload_extras.setdefault("voice_emitted", False)

    return {
        "type": rtype,
        "text_for_architect": text,
        "voice_text": voice_text,
        "voice_privacy": voice_privacy,
        "continuum_logged": continuum_logged,
        "debug_mode": session.debug_mode,
        "extras": payload_extras,
        "confidence": confidence,
    }


def _respond(
    session: SessionState,
    play_voice_default: bool,
    *,
    force_play_voice: bool | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Wrap `_make_response` injecting adapter-specific voice preference."""

    play_voice = play_voice_default if force_play_voice is None else force_play_voice
    return _make_response(session, play_voice=play_voice, **kwargs)


@dataclass
class SessionState:
    session_id: str
    brain: NomisBrain
    debug_mode: bool = False
    stress_warning_given: bool = False
    exit_reason: str = "manual-exit"
    started_at: datetime = field(default_factory=lambda: datetime.now(TZ))
    session_open: bool = True
    architect_display: str = field(init=False)
    address_options: list[str] = field(init=False)
    naura_meta: dict[str, Any] = field(default_factory=_default_naura_meta)
    technical_session: bool = field(default_factory=lambda: NAURA_TECH_SESSION)
    channel: str = DEFAULT_CHANNEL
    naura_session: NauraSession = field(init=False)

    def __post_init__(self) -> None:
        profile = self.brain.architect_profile or {}
        designation = profile.get("designation", "Архитектор")
        public_name = profile.get("name_public")
        if public_name:
            self.architect_display = f"{designation} {public_name}".strip()
        else:
            self.architect_display = designation
        address = profile.get("protocol_of_address")
        if isinstance(address, list):
            self.address_options = [str(option) for option in address]
        else:
            self.address_options = []
        self.technical_session = bool(self.technical_session)
        initial_state = _deserialize_user_state(self.naura_meta.get("naura_state"))
        self.naura_session = NauraSession(
            id=self.session_id,
            start_time=self.started_at,
            mode="CHAT_LIGHT",
            depth="G",
            state_snapshot=initial_state,
        )

@dataclass(init=False)
class ConversationHandle:
    """Handle that ties a conversation id to its live SessionState."""

    conversation_id: str
    architect_id: str
    session: SessionState | None
    meta: dict[str, Any]
    corr: str
    chat_id: str

    def __init__(
        self,
        conversation_id: str | None = None,
        architect_id: str | None = None,
        *,
        session: SessionState | None = None,
        meta: Mapping[str, Any] | None = None,
        chat_id: str | None = None,
        corr: str | None = None,
    ) -> None:
        resolved_id = conversation_id or chat_id or str(uuid.uuid4())
        self.conversation_id = resolved_id
        self.architect_id = architect_id or "Architect"
        self.session = session
        self.meta = dict(meta or {})
        self.chat_id = chat_id or resolved_id
        self.corr = corr or str(uuid.uuid4())


_CONVERSATIONS: dict[str, ConversationHandle] = {}


class _NervousBuffer:
    """In-memory recorder for recent continuum events (test helper)."""

    def __init__(self, capacity: int = 2048) -> None:
        self._events: deque[dict[str, Any]] = deque(maxlen=capacity)

    def push(self, event: dict[str, Any]) -> None:
        self._events.append(dict(event))

    def tail(self, limit: int) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        items = list(self._events)
        return items[-limit:]


class _SimpleRAG:
    """Lightweight RAG indexer for deterministic tests."""

    def __init__(self) -> None:
        self._docs: list[tuple[str, list[str]]] = []

    def add_file_with_chunks(self, path: str, chunks: Iterable[str]) -> None:
        normalized = [str(chunk) for chunk in chunks if str(chunk).strip()]
        if normalized:
            self._docs.append((path, normalized))

    def retrieve(self, query: str | None, limit: int = 3) -> list[dict[str, Any]]:
        normalized = (query or "").strip().lower()
        if not normalized:
            return []
        scored: list[tuple[int, str, str]] = []
        for path, chunks in self._docs:
            for chunk in chunks:
                text = chunk.lower()
                if normalized not in text:
                    continue
                score = text.count(normalized)
                scored.append((score, path, chunk))
        scored.sort(key=lambda item: (-item[0], item[1]))
        results: list[dict[str, Any]] = []
        for idx, (score, path, chunk) in enumerate(scored[:limit], start=1):
            results.append({
                "idx": idx,
                "path": path,
                "highlight": chunk,
                "score": score,
            })
        return results


class ConversationEngine:
    """Deterministic harness exposing streaming turns for tests and CLIs."""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        root = Path(base_dir or Path.cwd())
        root.mkdir(parents=True, exist_ok=True)
        memory_root = root / "memory"
        memory_root.mkdir(parents=True, exist_ok=True)
        os.environ["NOMIC_MEMORY_DIR"] = str(memory_root)
        memory_store.configure_memory_root(memory_root)
        continuum_db.DB_PATH = memory_root / "continuum.db"
        continuum_db.init_db(force=True)
        self.base_dir = root
        self.nervous = _NervousBuffer()
        self.rag = _SimpleRAG()

    def _record_event(
        self,
        event_name: str,
        session_id: str,
        corr_id: str,
        *,
        data: dict[str, Any] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "id": str(uuid.uuid4()),
            "ts": utc_ts(),
            "event": event_name,
            "session_id": session_id,
            "corr_id": corr_id,
            "data": data or {},
            "meta": meta or {"phase": "Integration"},
        }
        try:
            continuum_db.append_event(payload)
        except Exception:
            logger.debug("continuum_db append failed", exc_info=True)
        self.nervous.push(payload)
        return payload

    def _citations(self, rag_query: str | None) -> list[dict[str, Any]]:
        if not rag_query:
            return []
        return self.rag.retrieve(rag_query, limit=3)

    def _chunk_response(self, reply: str) -> Iterable[str]:
        normalized = reply.strip()
        if not normalized:
            yield "..."
            return
        parts = normalized.split()
        if not parts:
            yield normalized
            return
        for part in parts:
            yield part + " "

    def _compose_reply(self, text: str, citations: list[dict[str, Any]]) -> str:
        base = f"Принято: {text.strip() or '...'}"
        if citations:
            sources = ", ".join(citation["path"] for citation in citations)
            base += f" | Источники: {sources}"
        return base

    def stream_turn(
        self,
        handle: ConversationHandle,
        text: str,
        *,
        rag_query: str | None = None,
    ) -> Iterable[dict[str, Any]]:
        session_id = getattr(handle, "chat_id", None) or handle.conversation_id or str(uuid.uuid4())
        corr_id = getattr(handle, "corr", None) or str(uuid.uuid4())
        normalized_text = (text or "").strip() or "..."
        yield {"event": "start", "data": {"chat_id": session_id, "corr_id": corr_id}}
        self._record_event(
            "senses.text.in",
            session_id,
            corr_id,
            data={"text": normalized_text},
            meta={"phase": "Integration"},
        )
        self._record_event(
            "naura.snapshot",
            session_id,
            corr_id,
            data={"mode": "observe", "depth": "G", "risk_flags": []},
            meta={"phase": "Integration"},
        )
        citations = self._citations(rag_query)
        reply = self._compose_reply(normalized_text, citations)
        chunk_count = 0
        for chunk in self._chunk_response(reply):
            chunk_count += 1
            yield {"event": "chunk", "data": {"corr_id": corr_id, "delta": chunk}}
        self._record_event(
            "dialogue.llm.out",
            session_id,
            corr_id,
            data={
                "text": reply,
                "citations": citations,
                "backend": "mock.llm",
                "finish_reason": "stop",
            },
            meta={
                "phase": "Integration",
                "naura": {"mode": "observe", "depth": "G", "risk_flags": []},
                "stream": {"ttfb_ms": 5, "chunks": chunk_count},
            },
        )
        yield {
            "event": "done",
            "data": {
                "corr_id": corr_id,
                "text": reply,
                "citations": citations,
            },
        }


def get_conversation_handle(conversation_id: str) -> ConversationHandle:
    """Return the live handle for a conversation id or raise ValueError."""

    handle = _CONVERSATIONS.get(conversation_id)
    if handle is None:
        raise ValueError(f"Unknown conversation: {conversation_id}")
    return handle


def start_conversation(
    architect_id: str | None = None,
    *,
    channel: str = DEFAULT_CHANNEL,
    meta: Mapping[str, Any] | None = None,
) -> tuple[ConversationHandle, dict[str, Any]]:
    """Create a new conversation and return ``(handle, payload)``."""

    _refresh_memory_root()
    session_id = datetime.now(TZ).isoformat(timespec="seconds")
    normalized_channel = _normalize_channel(channel)
    session = SessionState(session_id=session_id, brain=brain)
    session.channel = normalized_channel
    handle_meta = dict(meta or {})
    handle_meta.setdefault("channel", normalized_channel)
    _ensure_archetype_bias(handle_meta)
    resolved_architect = architect_id or session.architect_display
    handle = ConversationHandle(
        conversation_id=session_id,
        architect_id=resolved_architect,
        session=session,
        meta=handle_meta,
    )
    _CONVERSATIONS[session_id] = handle
    handle.meta.setdefault("naura_mode", session.naura_meta.get("naura_mode", NAURA_DEFAULT_MODE))

    greeting = chat_loop.start_session(brain)

    audit_ok = True
    audit_summary = "Самопроверка отсутствует"
    extras: dict[str, Any] = {"channel": normalized_channel}
    pending_log_lines: list[str] = []

    try:
        audit_result = self_audit.run()
    except Exception as exc:  # pragma: no cover - resilience path
        audit_ok = False
        guard_statuses = policy.collect_guard_status()
        policy_line = "; ".join(
            f"{name} {'✅' if ok else '❌'}" for name, ok in guard_statuses)
        audit_report = f"Self-audit failed: {exc}\nPolicy: {policy_line}"
        memory_store.save_self_audit_last(audit_report)
        extras["audit_error"] = str(exc)
        pending_log_lines.append(f"[{_session_stamp()}] audit_error = {exc}")
    else:
        if audit_result.summary:
            audit_summary = audit_result.summary
        extras["audit_summary"] = audit_summary
        if getattr(audit_result, "metacognition_state", None):
            extras["metacognition_state"] = audit_result.metacognition_state

    try:
        condense_summary = memory_condense.maybe_condense()
    except Exception as exc:  # pragma: no cover - resilience path
        extras["condense_error"] = str(exc)
        pending_log_lines.append(
            f"[{_session_stamp()}] condense_error = {exc}")
    else:
        if condense_summary:
            extras["condensed_time_range"] = condense_summary.get("time_range")
            pending_log_lines.append(
                f"[{_session_stamp()}] condense = {condense_summary.get('time_range')}"
            )

    if NAURA_RITUALS_ENABLED and not session.technical_session:
        session.naura_meta["entry_check_pending"] = True
        extras["naura_checkin"] = entry_questions_payload()

    _log_session_start(session, audit_summary, audit_ok)
    _log_event(
        "Nomis",
        "session-start",
        f"Сессия {session.session_id} открыта. Аудит: {'ok' if audit_ok else 'failed'}.",
        extra={"session_id": session.session_id, "audit_ok": audit_ok},
        confidence=0.85,
        workspace_event=True,
    )
    _store_expected_intent("dialogue")
    for line in pending_log_lines:
        _append_session_log([line])

    internal_state = read_internal_state()
    extras.setdefault("mood", internal_state.get("mood"))
    extras.setdefault("stress_level", internal_state.get("stress_level"))
    extras.setdefault("connection_quality",
                      internal_state.get("connection_quality"))

    play_voice = bool(handle.meta.get("play_voice", True))
    reply = _respond(
        session,
        play_voice,
        rtype="reply",
        text=greeting,
        voice_text=greeting,
        voice_privacy=False,
        continuum_logged=True,
        extras=extras,
        confidence=0.85,
    )

    return handle, {"session_id": session_id, "reply": reply}


def _active_backend_meta() -> dict[str, str] | None:
    try:
        label = llm_runner.current_backend_label()
        path = llm_runner.current_backend_path()
    except Exception:
        return None
    return {"label": label, "path": path}


def handle_message(
    handle: ConversationHandle,
    text: str,
    *,
    channel: str | None = None,
    meta: Mapping[str, Any] | None = None,
    response_override: str | None = None,
    skip_apply_naura_layer: bool = False,
) -> dict[str, Any]:
    """Route architect input through Nomis and return structured output."""

    _refresh_memory_root()
    session = handle.session
    if session is None or not session.session_open:
        raise ValueError(f"Unknown or closed conversation: {handle.conversation_id}")

    incoming_meta = meta
    normalized_channel = _normalize_channel(channel or handle.meta.get("channel"))
    handle.meta["channel"] = normalized_channel
    session.channel = normalized_channel
    bias = _ensure_archetype_bias(handle.meta)
    merged_meta: dict[str, Any] = {}
    if incoming_meta:
        merged_meta.update(incoming_meta)
    merged_meta.setdefault("channel", normalized_channel)
    if merged_meta:
        handle.meta.update(merged_meta)
    if response_override is not None:
        handle.meta["response_override"] = response_override
    current_naura_mode = _current_naura_mode(session)
    if incoming_meta and incoming_meta.get("naura_mode") is not None:
        current_naura_mode = _set_naura_mode(session, handle, incoming_meta.get("naura_mode"))
    else:
        handle.meta["naura_mode"] = current_naura_mode
    play_voice = bool(handle.meta.get("play_voice", True))

    session_id = session.session_id
    corr_id = handle.meta.get("corr_id")
    if not isinstance(corr_id, str) or not corr_id.strip():
        corr_id = f"turn_{uuid.uuid4().hex}"
    handle.meta["corr_id"] = corr_id
    phase = _phase_from_meta(handle.meta)

    stripped = text.strip()
    if stripped:
        _append_v0_1_safe(
            {
                "ts": _utc_now_iso(),
                "event": "senses.text.in",
                "session_id": session_id,
                "corr_id": corr_id,
                "data": {"text": stripped},
                "meta": {"phase": phase},
            }
        )
    expected_intent = _load_expected_intent()
    actual_intent = _classify_architect_intent(stripped)
    intent_prediction = _log_intent_prediction(session, expected_intent, actual_intent)
    _store_expected_intent(actual_intent)

    naura_payload = None
    backend_profile = DEFAULT_BACKEND_PROFILE
    backend_label_hint: str | None = None
    naura_extras: dict[str, Any] = {"intent_prediction": intent_prediction}
    force_mode_meta = handle.meta.get("naura_force_mode")
    force_deep = _as_bool(handle.meta.get("naura_force_deep"))
    if isinstance(force_mode_meta, str) and force_mode_meta.strip().lower() == "deep":
        force_deep = True
        naura_extras["naura_force_mode"] = force_mode_meta
    if force_deep:
        naura_extras["naura_force_deep"] = True
    entry_signals = consume_entry_ritual(session.naura_meta, stripped)
    if entry_signals:
        _log_naura_checkin(session, entry_signals)
        naura_extras.setdefault("naura_signals", {}).update(entry_signals)
    naura_force_signal = False
    naura_decision_block: Mapping[str, Any] | None = None
    try:
        naura_payload = evaluate_naura(
            session=session.naura_meta,
            user_message=stripped,
            extras=naura_extras,
        )
        session.naura_meta["pending_payload"] = naura_payload
        session.brain.naura_context = naura_payload
        decision_block = naura_payload.get("decision") if isinstance(naura_payload, Mapping) else {}
        if isinstance(decision_block, Mapping):
            naura_decision_block = decision_block
            forced_by_meta = bool(decision_block.get("forced_by_meta"))
            force_requested = bool(decision_block.get("force_requested"))
            naura_force_signal = forced_by_meta or force_requested
        backend_profile = select_backend_profile(
            (decision_block or {}).get("depth"),
            (decision_block or {}).get("mode"),
            naura_payload.get("flags") if isinstance(naura_payload, Mapping) else None,
        )
        backend_label_hint = backend_policy.select_backend_for_naura(
            current_naura_mode,
            (decision_block or {}).get("depth"),
        )
        _record_naura_turn(session, naura_payload)
    except Exception:  # pragma: no cover - diagnostics only
        logger.exception("Naura evaluation failed; continuing without Naura context")

    naura_snapshot_for_log = _build_naura_snapshot(session, mode=current_naura_mode)
    _append_v0_1_safe(
        {
            "ts": _utc_now_iso(),
            "event": "naura.snapshot",
            "session_id": session_id,
            "corr_id": corr_id,
            "data": {
                "mode": naura_snapshot_for_log.get("mode", ""),
                "depth": naura_snapshot_for_log.get("depth", ""),
                "risk_flags": list(naura_snapshot_for_log.get("flags") or []),
                "actions": [],
            },
            "meta": {"phase": phase},
        }
    )

    setattr(session.brain, "backend_profile_hint", backend_profile)
    setattr(session.brain, "backend_label_override", backend_label_hint)

    if not stripped:
        _log_architect_input(session, "dialogue-empty", text)
        return _respond(
            session,
            play_voice,
            rtype="error",
            text="Пустой запрос. Сформулируй, пожалуйста, мысль или команду.",
            voice_text="Запрос не распознан.",
            voice_privacy=False,
            continuum_logged=False,
            extras={"error": "empty_input"},
            confidence=0.4,
        )

    lowered = stripped.lower()

    if lowered.startswith(":mode"):
        parts = stripped.split()
        if len(parts) != 2:
            return _respond(
                session,
                play_voice,
                rtype="reply",
                text="Режимы: fast, deep, observe. Пример: :mode deep.",
                voice_text="Режимы: fast, deep, observe.",
                voice_privacy=True,
                continuum_logged=False,
                extras={"command": ":mode", "error": "invalid_mode"},
                confidence=0.9,
            )
        requested = parts[1].strip().lower()
        if requested not in NAURA_ALLOWED_MODES:
            return _respond(
                session,
                play_voice,
                rtype="reply",
                text="Режимы: fast, deep, observe. Пример: :mode deep.",
                voice_text="Режимы: fast, deep, observe.",
                voice_privacy=True,
                continuum_logged=False,
                extras={"command": ":mode", "error": "invalid_mode"},
                confidence=0.9,
            )
        if requested == "deep" and not _meta_layer_allows_deep(session):
            phrase = (
                "Фиксирую перегрев, глубину держу ближе к поверхности. "
                "Вернём deep после паузы и заземления."
            )
            return _respond(
                session,
                play_voice,
                rtype="reply",
                text=phrase,
                voice_text=phrase,
                voice_privacy=True,
                continuum_logged=False,
                extras={
                    "command": ":mode",
                    "error": "mode_blocked",
                    "requested": requested,
                },
                confidence=0.9,
            )
        new_mode = _set_naura_mode(session, handle, requested)
        phrase = f"Наура переключается в режим {new_mode}."
        snapshot = _build_naura_snapshot(session, mode=new_mode)
        channel = handle.meta.get("channel", "cli")
        _log_event(
            "Nomis",
            "naura-mode",
            phrase,
            confidence=0.9,
            extra={
                "naura": dict(snapshot),
                "meta": {"channel": channel, "naura": dict(snapshot)},
            },
        )
        return _respond(
            session,
            play_voice,
            rtype="reply",
            text=phrase,
            voice_text=phrase,
            voice_privacy=True,
            continuum_logged=False,
            extras={"command": ":mode", "naura_mode": new_mode},
            confidence=0.9,
        )

    if lowered in {":debug on", ":debug off"}:
        _log_architect_input(session, "debug-toggle", stripped)
        session.debug_mode = lowered.endswith("on")
        phrase = (
            "Режим подробного отчёта включён."
            if session.debug_mode
            else "Режим подробного отчёта выключен."
        )
        _log_event("Nomis", "debug-toggle", phrase, confidence=0.9)
        return _respond(
            session,
            play_voice,
            rtype="reply",
            text=phrase,
            voice_text=phrase,
            voice_privacy=True,
            continuum_logged=False,
            extras={"debug_mode": session.debug_mode, "command": lowered},
            confidence=0.9,
        )

    if lowered == ":status":
        _log_architect_input(session, "status-request", stripped)
        snapshot = get_health_snapshot()
        text_summary, voice_summary, status_extras = _format_status_snapshot(snapshot)
        naura_snapshot = _build_naura_snapshot(session)
        flags_line = (
            ", ".join(str(flag) for flag in naura_snapshot["flags"])
            if naura_snapshot["flags"]
            else "нет"
        )
        text_summary = (
            f"{text_summary} Наура: режим {naura_snapshot['mode']}, глубина {naura_snapshot['depth']}, "
            f"флаги: {flags_line}."
        )
        voice_summary = f"{voice_summary} Наура держит режим {naura_snapshot['mode']}."
        status_extras.update({"command": ":status", "naura": dict(naura_snapshot)})
        _log_event("Nomis", "status-response", _shorten_text(text_summary), confidence=0.9)
        return _respond(
            session,
            play_voice,
            rtype="status",
            text=text_summary,
            voice_text=voice_summary,
            voice_privacy=True,
            continuum_logged=False,
            extras=status_extras,
            confidence=0.9,
        )

    if lowered == ":backup":
        _log_architect_input(session, "backup-request", stripped)
        try:
            archive_path, included_components = _run_manual_backup()
        except Exception as exc:  # pragma: no cover - resilience path
            _log_event(
                "Nomis",
                "backup-result",
                f"Не удалось создать бэкап: {exc}",
                extra={"session_id": session.session_id},
                confidence=0.4,
                workspace_event=True,
            )
            return _respond(
                session,
                play_voice,
                rtype="error",
                text=f"Не удалось создать ручной бэкап: {exc}",
                voice_text="ручной бэкап не удался",
                voice_privacy=True,
                continuum_logged=False,
                extras={"error": str(exc), "command": ":backup"},
            )

        guard_statuses = policy.collect_guard_status()
        manifest_entry = {
            "timestamp": datetime.now(TZ).isoformat(timespec="seconds"),
            "archive_name": archive_path.name,
            "included": included_components,
            "policy_ok": policy.policy_ok(guard_statuses),
        }
        memory_store.append_backup_manifest(manifest_entry)
        extras = {
            "command": ":backup",
            "backup_file_name": archive_path.name,
            "backup_full_path": str(archive_path),
            "included": included_components,
            "policy_ok": manifest_entry["policy_ok"],
        }
        _log_event(
            "Nomis",
            "backup-result",
            f"Ручной бэкап сохранён: {archive_path.name}",
            extra={"session_id": session.session_id},
            confidence=0.95,
            workspace_event=True,
        )
        return _respond(
            session,
            play_voice,
            rtype="backup",
            text=f"Ручной бэкап сохранён: {archive_path}",
            voice_text=f"ручной бэкап готов: {archive_path.name}",
            voice_privacy=True,
            continuum_logged=False,
            extras=extras,
            confidence=0.95,
        )

    if lowered == ":exit":
        _log_architect_input(session, "session-exit-request", stripped)
        session.exit_reason = "command-exit"
        _log_event("Nomis", "session-exit-ack", "Принято, завершаю сессию.", confidence=0.9)
        return _respond(
            session,
            play_voice,
            rtype="exit",
            text="Принято. Завершаю сессию.",
            voice_text="Принято, завершаю сессию.",
            voice_privacy=True,
            continuum_logged=False,
            extras={"command": ":exit"},
            confidence=0.9,
        )

    if lowered in POLICY_COMMAND_MAP:
        _log_architect_input(session, "policy-command", stripped)
        action_name = POLICY_COMMAND_MAP[lowered]
        escalation_payload = policy.raise_escalation(action_name)
        protection_reason = policy.explain_protection(action_name)
        text_reply = (
            f"Это действие охраняется: {protection_reason} "
            "Требуется явное подтверждение Архитектора."
        )
        voice_reply = "Нужно твоё явное подтверждение."
        _log_event("Nomis", "policy-escalation", _shorten_text(text_reply), confidence=0.6)
        extras = {
            "escalation_action": action_name,
            "policy_reason": protection_reason,
            "command": lowered,
        }
        extras.update(escalation_payload)
        return _respond(
            session,
            play_voice,
            rtype="escalation",
            text=text_reply,
            voice_text=voice_reply,
            voice_privacy=True,
            continuum_logged=True,
            extras=extras,
            confidence=0.6,
        )

    inspector = _resolve_memory_inspector(stripped)
    if inspector:
        canonical_path, handler = inspector
        text_summary, voice_summary = handler()
        _log_memory_request(canonical_path, text_summary, session.brain)
        return _respond(
            session,
            play_voice,
            rtype="memory_view",
            text=text_summary,
            voice_text=voice_summary,
            voice_privacy=False,
            continuum_logged=True,
            extras={"requested_memory": canonical_path},
            confidence=0.9,
        )

    _log_architect_input(session, "dialogue", stripped)
    context_meta = handle.meta.get("context")
    try:
        if response_override is not None:
            bundle = {
                "response": response_override,
                "normal_response": response_override,
            }
            bundle.setdefault("continuum_entry", {})
        else:
            bundle = chat_loop.user_input(session.brain, stripped, context=context_meta)
    finally:
        if not session.naura_meta.get("pending_payload"):
            session.brain.naura_context = None
    backend_meta = _active_backend_meta()
    if backend_meta:
        bundle["backend"] = backend_meta
        entry = bundle.get("continuum_entry")
        if isinstance(entry, dict):
            entry_meta = entry.setdefault("meta", {})
            if isinstance(entry_meta, dict):
                entry_meta["backend"] = backend_meta
    formatted = _format_reply(bundle, session.debug_mode)
    anti_idol_decision = policy.make_anti_idol_decision(stripped)
    reply_text = formatted
    if anti_idol_decision.triggered:
        reply_text = loki_linguist.apply_anti_idol_tone(
            base_reply=reply_text,
            user_text=stripped,
            reasons=anti_idol_decision.reasons,
        )
        _append_v0_1_safe(
            {
                "ts": _utc_now_iso(),
                "event": "policy.anti_idol",
                "session_id": session_id,
                "corr_id": corr_id,
                "data": {
                    "anti_idol_trigger": True,
                    "anti_idol_reasons": list(anti_idol_decision.reasons),
                    "tone_applied": True,
                },
                "meta": {"phase": phase, "policy": {"anti_idol_trigger": True}},
            }
        )

    route_block = bundle.get("route")
    if not isinstance(route_block, dict):
        route_block = {}
        bundle["route"] = route_block
    route_block.setdefault("layer", "base")
    route_block.setdefault("tags", [])
    route_block.setdefault("archetype_bias", bias)
    route_block.setdefault("backend_profile", backend_profile)

    internal_state = read_internal_state()
    extras: dict[str, Any] = {
        "mood": internal_state.get("mood"),
        "stress_level": internal_state.get("stress_level"),
        "connection_quality": internal_state.get("connection_quality"),
        "continuum_entry": bundle.get("continuum_entry"),
    }
    extras["route"] = route_block
    if "reflection" in bundle:
        extras["reflection"] = bundle["reflection"]
    if intent_prediction:
        extras["intent_prediction"] = intent_prediction
    if context_block := bundle.get("context"):
        extras["context"] = context_block
        citations = context_block.get("citations")
        if citations:
            extras["citations"] = citations
    backend_info = bundle.get("backend")
    if isinstance(backend_info, dict):
        backend_label = backend_info.get("label") or backend_info.get("path")
        extras["backend"] = backend_label
        extras.setdefault("llm_backend", backend_info)
        if backend_label:
            route_block.setdefault("backend_label", backend_label)
            route_block.setdefault("backend", backend_label)

    anti_idol_meta = {
        "triggered": anti_idol_decision.triggered,
        "reasons": list(anti_idol_decision.reasons),
    }
    policy_block = extras.setdefault("policy", {})
    policy_block["anti_idol"] = anti_idol_meta
    policy_block["naura_force_deep"] = naura_force_signal

    naura_annotate_checkin_status(session.naura_meta, extras)

    final_text = reply_text
    response_type = "reply"
    if (
        not session.debug_mode
        and not session.stress_warning_given
        and isinstance(internal_state.get("stress_level"), int)
        and internal_state["stress_level"] >= STRESS_THRESHOLD
    ):
        connection = internal_state.get("connection_quality", "drifting")
        if connection == "disconnected":
            warning_line = "Фиксирую разрыв связи, но я на месте и держу курс."
        else:
            warning_line = "Фиксирую лёгкий дрейф связи, но я на месте и держу курс."
        final_text = f"{warning_line} {formatted}".strip()
        session.stress_warning_given = True

    confidence = _estimate_confidence("dialogue", final_text, extras, bundle)
    continuum_entry = bundle.get("continuum_entry")
    naura_snapshot = _build_naura_snapshot(session, mode=current_naura_mode)
    policy_signals = {
        "intent": actual_intent,
        "naura_depth": naura_snapshot["depth"],
        "naura_flags": list(naura_snapshot["flags"]),
        "stress_level": internal_state.get("stress_level"),
        "confidence": confidence,
        "prediction_error": None,
        "channel": handle.meta.get("channel"),
        "naura_mode": naura_snapshot["mode"],
    }
    policy_signals["naura_force_deep"] = naura_force_signal
    policy_signals["anti_idol_trigger"] = anti_idol_decision.triggered
    channel = handle.meta.get("channel")
    if isinstance(continuum_entry, dict):
        meta_block = continuum_entry.setdefault("meta", {})
        meta_naura = dict(naura_snapshot)
        if naura_decision_block:
            meta_naura["decision"] = dict(naura_decision_block)
        meta_block["naura"] = meta_naura
        if channel:
            meta_block.setdefault("channel", channel)
        meta_block.setdefault("route", route_block)
    intent_error = None
    if intent_prediction and isinstance(intent_prediction, dict):
        intent_error = intent_prediction.get("prediction_error")
        policy_signals["prediction_error"] = intent_error

    policy_decision = policy.evaluate_policy(policy_signals)
    policy_meta = policy_decision.as_dict()
    policy_meta["naura_force_deep"] = naura_force_signal
    policy_meta["anti_idol_trigger"] = anti_idol_decision.triggered
    policy_meta["anti_idol_reasons"] = list(anti_idol_decision.reasons)
    extras["policy_guard"] = policy_meta
    if isinstance(continuum_entry, dict):
        continuum_entry.setdefault("meta", {})["policy"] = policy_meta

    guard_text = policy_decision.reason or "Nomis удерживает безопасную границу."
    if policy_decision.level == "soft_guard":
        final_text = f"{final_text}\n\n[Граница] {guard_text}".strip()
    elif policy_decision.level == "boundary":
        final_text = guard_text
        response_type = "boundary"
    elif policy_decision.level == "escalate":
        final_text = guard_text
        response_type = "escalation"

    summary = _shorten_text(final_text)
    decision = None
    if isinstance(continuum_entry, dict):
        summary = continuum_entry.get("summary") or summary
        decision = continuum_entry.get("decision")
    naura_payload = session.naura_meta.get("pending_payload")
    backend_label = None
    backend_info = bundle.get("backend")
    if isinstance(backend_info, dict):
        backend_label = backend_info.get("label") or backend_info.get("path")
    route_meta = {
        "layer": route_block.get("layer"),
        "tags": list(route_block.get("tags", [])),
        "archetype_bias": dict(route_block.get("archetype_bias", {})),
        "backend_profile": route_block.get("backend_profile", backend_profile),
    }
    if not route_meta["archetype_bias"]:
        route_meta["archetype_bias"] = dict(DEFAULT_ARCHETYPE_BIAS)
    if backend_label:
        route_meta["backend_label"] = backend_label
    route_meta["backend"] = route_block.get("backend") or backend_label
    channel_value = channel or session.channel
    naura_extra: dict[str, Any] | None = {
        "naura": dict(naura_snapshot),
        "meta": {
            "naura": dict(naura_snapshot),
            "channel": channel_value,
            "route": route_meta,
        },
    }
    naura_extra["meta"]["policy"] = dict(policy_meta)
    if naura_payload:
        naura_payload["mode"] = naura_snapshot["mode"]
        naura_block = naura_extra["naura"]
        naura_block["state"] = _clean_naura_state(naura_payload.get("state"))
        final_decision_block = naura_decision_block or naura_payload.get("decision")
        if final_decision_block:
            naura_block["decision"] = dict(final_decision_block)
    citations_v0_1 = _to_v0_1_citations(extras.get("citations"))
    backend_for_log = route_meta.get("backend") or extras.get("backend") or ""
    _append_v0_1_safe(
        {
            "ts": _utc_now_iso(),
            "event": "dialogue.llm.out",
            "session_id": session_id,
            "corr_id": corr_id,
            "data": {
                "text": final_text,
                "citations": citations_v0_1,
                "backend": str(backend_for_log),
                "finish_reason": "stop",
            },
            "meta": {
                "phase": phase,
                "naura": {
                    "mode": naura_snapshot.get("mode"),
                    "depth": naura_snapshot.get("depth"),
                    "risk_flags": list(naura_snapshot.get("flags") or []),
                },
                "policy": {"anti_idol_trigger": bool(anti_idol_decision.triggered)},
            },
        }
    )
    _log_event(
        "Nomis",
        "dialogue",
        summary,
        decision=decision,
        extra=naura_extra,
        confidence=confidence,
    )
    setattr(session.brain, "backend_profile_hint", None)
    setattr(session.brain, "backend_label_override", None)

    if confidence is not None and confidence < 0.5:
        extras["metacognition_hint"] = "low_confidence"
    elif (
        confidence is not None
        and confidence >= 0.75
        and isinstance(intent_error, (int, float))
        and intent_error >= 0.5
    ):
        extras["metacognition_hint"] = "overconfidence_warning"

    reply = _respond(
        session,
        play_voice,
        rtype=response_type,
        text=final_text,
        voice_text=final_text,
        voice_privacy=False,
        continuum_logged=True,
        extras=extras,
        confidence=confidence,
    )

    payload_to_apply = session.naura_meta.pop("pending_payload", None)
    if not skip_apply_naura_layer and payload_to_apply:
        try:
            reply = apply_naura_layer(
                session=session.naura_meta,
                user_message=stripped,
                reply=reply,
                payload=payload_to_apply,
            )
        except Exception:  # pragma: no cover - diagnostics only
            logger.exception("Naura integration failed; continuing without Naura layer")
    session.brain.naura_context = None

    return reply


def end_conversation(
    handle: ConversationHandle,
    reason: str | None = None,
    *,
    channel: str | None = None,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Close the session lifecycle and return a final acknowledgement."""

    _refresh_memory_root()
    session = handle.session
    if session is None:
        raise ValueError(f"Unknown session: {handle.conversation_id}")

    normalized_channel = _normalize_channel(channel or handle.meta.get("channel"))
    handle.meta["channel"] = normalized_channel
    _ensure_archetype_bias(handle.meta)
    if meta:
        merged_meta = dict(meta)
        merged_meta.setdefault("channel", normalized_channel)
        handle.meta.update(merged_meta)
    play_voice = bool(handle.meta.get("play_voice", True))

    if not session.session_open:
        return _respond(
            session,
            play_voice,
            rtype="exit",
            text="Сессия уже завершена.",
            voice_text="сессия завершена",
            voice_privacy=True,
            continuum_logged=False,
            force_play_voice=False,
        )

    session.session_open = False
    exit_reason = reason or session.exit_reason
    _log_session_end(session, exit_reason)
    _CONVERSATIONS.pop(handle.conversation_id, None)
    _log_event(
        "Nomis",
        "session-end",
        f"Сессия {session.session_id} завершена: {exit_reason or 'unknown'}",
        extra={"session_id": session.session_id},
        confidence=0.9,
        workspace_event=True,
    )
    exit_actions = _emit_naura_exit_actions(session)
    _persist_naura_session_summary(session, exit_actions)
    exit_extras: dict[str, Any] = {"channel": normalized_channel}
    if exit_actions:
        exit_extras["naura_exit_actions"] = exit_actions

    return _respond(
        session,
        play_voice,
        rtype="exit",
        text="Принято. Сессию закрываю. До связи.",
        voice_text="я остаюсь здесь, память сохранена",
        voice_privacy=True,
        continuum_logged=False,
        confidence=0.9,
        extras=exit_extras or None,
    )


def get_house_snapshot() -> dict[str, Any]:
    return _HOUSE_AGGREGATOR.snapshot(tail_n=200, climate_n=50)


# --- [Organica Integration Layer] ---
from service.house import HouseAggregator
from service import event_bus
from memory.continuum_v0_1 import utc_ts
from uuid import uuid4


async def _publish_event(*, event: str, session_id: str, corr_id: str, data: dict, meta: dict) -> None:
    await event_bus.publish(
        {
            "id": str(uuid4()),
            "ts": utc_ts(),
            "event": event,
            "session_id": session_id,
            "corr_id": corr_id,
            "data": data,
            "meta": meta,
        }
    )


async def speak(chat_id: str, message_id: str, text: str, params: dict, meta: dict) -> str:
    """Канонический разумный вход Nomis через Дом (HouseAggregator)."""
    phase = "Integration"
    house = HouseAggregator().snapshot()

    await _publish_event(
        event="house.snapshot",
        session_id=chat_id,
        corr_id=message_id,
        data=house,
        meta={"phase": phase},
    )
    await _publish_event(
        event="dialogue.user.in",
        session_id=chat_id,
        corr_id=message_id,
        data={"text": text},
        meta={"phase": phase},
    )

    response = ""
    try:
        response = await llm_runner.async_generate(text, params=params)
    except Exception as exc:
        response = f"[error:{exc}]"

    await _publish_event(
        event="dialogue.llm.out",
        session_id=chat_id,
        corr_id=message_id,
        data={"text": response},
        meta={"phase": phase, "house": house},
    )
    return response


__all__ = [
    "ConversationEngine",
    "ConversationHandle",
    "start_conversation",
    "handle_message",
    "end_conversation",
    "get_conversation_handle",
    "get_house_snapshot",
    "speak",
]
