"""Service layer exposing Nomis as a structured conversational API."""

from __future__ import annotations

import io
import tarfile
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from boot.health import get_health_snapshot
from core import policy
from core.brain import NomisBrain
from core.memory import Memory
from core.state import get_internal_state as read_internal_state
from interfaces import chat_loop
from memory import condense as memory_condense
from memory import store as memory_store
from memory import tasks as memory_tasks
from self_audit import check_identity as self_audit
from naura.integration import evaluate_naura, apply_naura_layer
from naura.rituals import annotate_checkin_status, generate_exit_actions
from service import backend_policy

try:  # pragma: no cover - voice layer may be optional in tests
    from voice.speech_out import speak_text
except Exception:  # pragma: no cover - graceful fallback when voice absent

    # type: ignore[redef]
    def speak_text(text: str, privacy_mode: bool = False) -> None:
        mode_tag = "PRIV" if privacy_mode else "VOICE"
        print(f"[{mode_tag}] {text}")


TZ = ZoneInfo("Europe/Chisinau")
STRESS_THRESHOLD = 2
DEFAULT_BACKEND_PROFILE = "fast"

memory_store.configure_memory_root()
brain = NomisBrain()
memory = Memory()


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


def _summarize_working_context() -> tuple[str, str]:
    ctx = brain.focus if isinstance(
        brain.focus, dict) else memory_store.load_focus() or {}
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
        focus = memory_store.load_focus() or {}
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
        focus = memory_store.load_focus() or {}
    except Exception:
        focus = {}
    if not isinstance(focus, dict):
        focus = {}
    if focus.get("expected_intent") == normalized:
        return
    updated = dict(focus)
    updated["expected_intent"] = normalized
    try:
        memory_store.save_focus(updated)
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
    _log_event(
        session.architect_display,
        intent,
        _shorten_text(text),
        extra={"meta": {"channel": "cli"}},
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
    raw_reply = bundle.get("response", "")
    if debug_mode:
        return raw_reply
    normal_reply = bundle.get("normal_response")
    if normal_reply:
        return normal_reply
    return chat_loop.format_reply_for_architect(raw_reply)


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
    naura_meta: dict[str, Any] = field(default_factory=dict)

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


_SESSIONS: dict[str, SessionState] = {}


def start_session() -> dict[str, Any]:
    """Create a new conversational session and return a greeting payload."""

    _refresh_memory_root()
    session_id = datetime.now(TZ).isoformat(timespec="seconds")
    session = SessionState(session_id=session_id, brain=brain)
    _SESSIONS[session_id] = session

    greeting = chat_loop.start_session(brain)

    audit_ok = True
    audit_summary = "Самопроверка отсутствует"
    extras: dict[str, Any] = {}
    pending_log_lines: list[str] = []

    try:
        audit_result = self_audit.run()
    except Exception as exc:  # pragma: no cover - resilience path
        audit_ok = False
        guard_statuses = policy.collect_guard_status()
        policy_line = "; ".join(
            f"{name} {'✅' if ok else '❌'}" for name, ok in guard_statuses)
        audit_report = f"Self-audit failed: {exc}\nPolicy: {policy_line}"
        memory_store.SELFAUDIT_LAST_PATH.write_text(
            audit_report, encoding="utf-8")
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

    session.naura_meta.setdefault("naura_state", {})
    session.naura_meta.setdefault("entry_check_pending", True)
    annotate_checkin_status(session.naura_meta, extras)

    reply = _make_response(
        session,
        rtype="reply",
        text=greeting,
        voice_text=greeting,
        voice_privacy=False,
        continuum_logged=True,
        extras=extras,
        confidence=0.85,
    )

    return {"session_id": session_id, "reply": reply}


def send_message(session_id: str, text: str, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """Route Architect input through the active Nomis brain and return structured output."""

    _refresh_memory_root()
    session = _SESSIONS.get(session_id)
    if session is None or not session.session_open:
        raise ValueError(f"Unknown or closed session: {session_id}")
    meta = meta or {}
    if isinstance(meta, dict):
        session.naura_meta.update({k: v for k, v in meta.items() if k.startswith("naura_")})

    stripped = text.strip()
    expected_intent = _load_expected_intent()
    actual_intent = _classify_architect_intent(stripped)
    intent_prediction = _log_intent_prediction(session, expected_intent, actual_intent)
    _store_expected_intent(actual_intent)

    if not stripped:
        _log_architect_input(session, "dialogue-empty", text)
        return _make_response(
            session,
            rtype="error",
            text="Пустой запрос. Сформулируй, пожалуйста, мысль или команду.",
            voice_text="Запрос не распознан.",
            voice_privacy=False,
            continuum_logged=False,
            extras={"error": "empty_input"},
            confidence=0.4,
        )

    lowered = stripped.lower()

    if lowered in {":debug on", ":debug off"}:
        _log_architect_input(session, "debug-toggle", stripped)
        session.debug_mode = lowered.endswith("on")
        phrase = (
            "Режим подробного отчёта включён."
            if session.debug_mode
            else "Режим подробного отчёта выключен."
        )
        _log_event("Nomis", "debug-toggle", phrase, confidence=0.9)
        return _make_response(
            session,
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
        text_summary, voice_summary, status_extras = _format_status_snapshot(
            snapshot)
        status_extras.update({"command": ":status"})
        _log_event("Nomis", "status-response", _shorten_text(text_summary), confidence=0.9)
        return _make_response(
            session,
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
            return _make_response(
                session,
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
        return _make_response(
            session,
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
        return _make_response(
            session,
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
        return _make_response(
            session,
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
        return _make_response(
            session,
            rtype="memory_view",
            text=text_summary,
            voice_text=voice_summary,
            voice_privacy=False,
            continuum_logged=True,
            extras={"requested_memory": canonical_path},
            confidence=0.9,
        )

    naura_snapshot: dict[str, Any] | None = None
    backend_profile_hint = DEFAULT_BACKEND_PROFILE
    backend_label_hint: str | None = None
    if actual_intent == "dialogue":
        try:
            session.naura_meta.setdefault("session_id", session.session_id)
            extra_payload = {"session_id": session.session_id}
            if isinstance(meta, dict):
                extra_payload.update({k: v for k, v in meta.items() if k.startswith("naura_")})
            naura_snapshot = evaluate_naura(
                session=session.naura_meta,
                user_message=stripped,
                extras=extra_payload,
            )
            decision_block = naura_snapshot.get("decision") if isinstance(naura_snapshot, dict) else {}
            depth_hint = (
                (decision_block or {}).get("depth")
                or naura_snapshot.get("depth")
                if isinstance(naura_snapshot, dict)
                else None
            )
            backend_profile_hint = (
                "deep" if isinstance(depth_hint, str) and depth_hint.upper() in {"E", "M", "F"} else DEFAULT_BACKEND_PROFILE
            )
            backend_label_hint = backend_policy.select_backend_for_naura(
                (decision_block or {}).get("mode"),
                depth_hint,
            )
        except Exception:
            naura_snapshot = None

    setattr(session.brain, "backend_profile_hint", backend_profile_hint)
    setattr(session.brain, "backend_label_override", backend_label_hint)
    _log_architect_input(session, "dialogue", stripped)
    bundle = chat_loop.user_input(session.brain, stripped)
    formatted = _format_reply(bundle, session.debug_mode)

    internal_state = read_internal_state()
    extras: dict[str, Any] = {
        "mood": internal_state.get("mood"),
        "stress_level": internal_state.get("stress_level"),
        "connection_quality": internal_state.get("connection_quality"),
        "continuum_entry": bundle.get("continuum_entry"),
    }
    if "route" in bundle:
        route_meta = dict(bundle["route"])
        if naura_snapshot and "backend_profile" not in route_meta:
            depth_tag = str(
                naura_snapshot.get("depth")
                or naura_snapshot.get("decision", {}).get("depth")
                or ""
            ).upper()
            route_meta["backend_profile"] = "deep" if depth_tag in {"E", "M", "F"} else "fast"
        if backend_label_hint:
            route_meta.setdefault("backend", backend_label_hint)
            route_meta.setdefault("backend_label", backend_label_hint)
        extras["route"] = route_meta
    if backend_label_hint:
        extras["backend"] = backend_label_hint
        extras["backend_profile"] = backend_profile_hint
        extras["llm_backend"] = {
            "label": backend_label_hint,
            "profile": backend_profile_hint,
        }
    if "reflection" in bundle:
        extras["reflection"] = bundle["reflection"]
    if intent_prediction:
        extras["intent_prediction"] = intent_prediction
    if isinstance(meta, dict) and meta.get("naura_force_deep"):
        extras.setdefault("policy_guard", {})["naura_force_deep"] = True
        extras.setdefault("policy", {})["naura_force_deep"] = True
    anti_idol_decision = policy.make_anti_idol_decision(stripped)
    if getattr(anti_idol_decision, "triggered", False):
        extras.setdefault("policy", {})["anti_idol"] = {
            "triggered": True,
            "reasons": list(getattr(anti_idol_decision, "reasons", [])),
        }
    if naura_snapshot:
        naura_mode = naura_snapshot.get("mode") or naura_snapshot.get("decision", {}).get("mode")
        naura_depth = naura_snapshot.get("depth") or naura_snapshot.get("decision", {}).get("depth")
        decision_block = (
            naura_snapshot.get("decision")
            if isinstance(naura_snapshot, dict)
            else None
        )
        extras["naura"] = {
            "mode": naura_mode,
            "depth": naura_depth,
            "risk_flags": naura_snapshot.get("risk_flags") or naura_snapshot.get("flags") or [],
        }
        if isinstance(decision_block, dict):
            extras["naura"]["decision"] = dict(decision_block)

    final_text = formatted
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
    summary = _shorten_text(final_text)
    decision = None
    if isinstance(continuum_entry, dict):
        summary = continuum_entry.get("summary") or summary
        decision = continuum_entry.get("decision")
    meta_block: dict[str, Any] = {"channel": "cli"}
    if "route" in extras:
        meta_block["route"] = extras["route"]
    policy_meta: dict[str, Any] = {}
    policy_block = extras.get("policy") if isinstance(extras.get("policy"), dict) else {}
    anti_idol_meta = policy_block.get("anti_idol") if isinstance(policy_block, dict) else None
    if isinstance(anti_idol_meta, dict):
        policy_meta["anti_idol_trigger"] = bool(anti_idol_meta.get("triggered"))
        policy_meta["anti_idol_reasons"] = list(anti_idol_meta.get("reasons") or [])
    if isinstance(policy_block, dict) and policy_block.get("naura_force_deep"):
        policy_meta["naura_force_deep"] = True
    if policy_meta:
        meta_block["policy"] = policy_meta
    log_extra: dict[str, Any] | None = {"meta": meta_block}
    if "naura" in extras:
        log_extra["naura"] = extras["naura"]
    _log_event(
        "Nomis",
        "dialogue",
        summary,
        decision=decision,
        confidence=confidence,
        extra=log_extra,
    )

    if confidence is not None and confidence < 0.5:
        extras["metacognition_hint"] = "low_confidence"

    setattr(session.brain, "backend_profile_hint", None)
    setattr(session.brain, "backend_label_override", None)

    return _make_response(
        session,
        rtype="reply",
        text=final_text,
        voice_text=final_text,
        voice_privacy=False,
        continuum_logged=True,
        extras=extras,
        confidence=confidence,
    )


def end_session(session_id: str, reason: str | None = None) -> dict[str, Any]:
    """Close the session lifecycle and return a final acknowledgement."""

    _refresh_memory_root()
    session = _SESSIONS.get(session_id)
    if session is None:
        raise ValueError(f"Unknown session: {session_id}")

    if not session.session_open:
        return _make_response(
            session,
            rtype="exit",
            text="Сессия уже завершена.",
            voice_text="сессия завершена",
            voice_privacy=True,
            continuum_logged=False,
            play_voice=False,
        )

    session.session_open = False
    exit_reason = reason or session.exit_reason
    _log_session_end(session, exit_reason)
    _SESSIONS.pop(session_id, None)
    _log_event(
        "Nomis",
        "session-end",
        f"Сессия {session.session_id} завершена: {exit_reason or 'unknown'}",
        extra={"session_id": session.session_id},
        confidence=0.9,
        workspace_event=True,
    )

    exit_extras: dict[str, Any] = {}
    actions = generate_exit_actions(session.naura_meta.get("naura_state"))
    if actions:
        exit_extras["naura_exit_actions"] = actions
        try:
            memory_store.append_continuum_event(
                source="Naura",
                intent="naura-exit",
                summary="Наура завершает сессию и предлагает ритуал выхода",
                extra={"session_id": session.session_id, "actions": actions},
            )
        except Exception:
            pass

    return _make_response(
        session,
        rtype="exit",
        text="Принято. Сессию закрываю. До связи.",
        voice_text="я остаюсь здесь, память сохранена",
        voice_privacy=True,
        continuum_logged=False,
        confidence=0.9,
        extras=exit_extras or None,
    )


__all__ = ["start_session", "send_message", "end_session"]
