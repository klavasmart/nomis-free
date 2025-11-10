"""Utilities for summarising and condensing Continuum history."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import store as memory_store

TZ = ZoneInfo("Europe/Chisinau")
CONDENSE_THRESHOLD = 200  # Number of raw continuum entries before a new condensation


def _condense_path() -> Path:
    return memory_store.MEMORY_ROOT / "condensed_history.jsonl"


def _parse_timestamp(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt


def _format_timestamp(dt: datetime | None) -> str:
    if dt is None:
        return "неизвестно"
    return dt.isoformat(timespec="minutes")


def _extract_focus_threads(tail: list[dict[str, object]]) -> list[str]:
    threads: list[str] = []
    last_focus = next(
        (
            item.get("summary", "")
            for item in reversed(tail)
            if "focus" in str(item.get("summary", "")).lower()
        ),
        "",
    )
    if not last_focus:
        return threads

    suffix = str(last_focus).split("focus", 1)[-1]
    suffix = suffix.split(":", 1)[-1] if ":" in suffix else suffix
    suffix = suffix.strip()

    focus_json: dict | None = None
    if suffix.startswith("{"):
        depth = 0
        extracted: list[str] = []
        for ch in suffix:
            extracted.append(ch)
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    break
        try:
            focus_json = json.loads("".join(extracted))
        except json.JSONDecodeError:
            focus_json = None

    if isinstance(focus_json, dict):
        focus_value = focus_json.get("focus")
        if isinstance(focus_value, str) and focus_value.strip():
            threads.append(f"актуальный фокус: {focus_value.strip()[:120]}")
        next_step = focus_json.get("next_step")
        if isinstance(next_step, str) and next_step.strip():
            threads.append(f"следующий шаг: {next_step.strip()[:120]}")
        notes = focus_json.get("notes")
        if isinstance(notes, list):
            for note in reversed(notes):
                if isinstance(note, str) and note.strip():
                    threads.append(f"последняя заметка: {note.strip()[:120]}")
                    break
    else:
        cleaned_focus = suffix.replace("\n", " ").strip().strip('"')
        if cleaned_focus:
            threads.append(f"актуальный фокус: {cleaned_focus[:120]}")

    return threads


def summarize_continuum_tail(n_last: int = 50) -> dict[str, object]:
    """Return a structured digest of the latest Continuum events."""

    tail = memory_store.load_continuum(limit=n_last)
    if not tail:
        now = datetime.now(TZ)
        time_range = f"{_format_timestamp(now)} → {_format_timestamp(now)}"
        return {
            "time_range": time_range,
            "key_events": [
                "В памяти нет свежих событий; Nomis ожидает следующего контакта.",
            ],
            "emotional_tone": "спокойный, уважительный, ориентированный на заботу об Архитекторе",
            "open_threads": [
                "что нужно улучшить в системе прямо сейчас",
                "какие ограничения были явно проговорены Архитектором",
            ],
        }

    timestamps = [
        _parse_timestamp(item.get("timestamp", "")) for item in tail if item.get("timestamp")
    ]
    start_ts = timestamps[0] if timestamps else None
    end_ts = timestamps[-1] if timestamps else None
    time_range = f"{_format_timestamp(start_ts)} → {_format_timestamp(end_ts)}"

    key_events: list[str] = []
    if any(item.get("intent") == "session-start" for item in tail):
        key_events.append(
            "Nomis был запущен, проговорил идентичность и подтвердил контакт с Архитектором."
        )
    if any("самоаудит" in str(item.get("summary", "")).lower() for item in tail):
        key_events.append(
            "Nomis выполнил самопроверку и сверил поведение с заявленным голосом.")
    if any(
        ":status" in str(item.get("summary", "")).lower()
        or "диагност" in str(item.get("summary", "")).lower()
        for item in tail
    ):
        key_events.append(
            "Был выполнен статус-контроль, проверены здоровье и флаг тишины.")
    if any(item.get("intent") == "condense" for item in tail):
        key_events.append(
            "Часть Continuum уплотнена в condensed_history.jsonl и помечена как архивная."
        )
    if not key_events:
        key_events.append(
            "Nomis сопровождал Архитектора в обычном режиме, сохраняя каждую реплику."
        )
    fallback_events = [
        "Nomis напоминал о своей роли постоянного помощника, а не одноразового чата.",
        "Обсуждались дальнейшие шаги и задачи, зафиксированные во working_context.json.",
        "Память и уважение к Архитектору оставались центральными принципами разговора.",
    ]
    for extra in fallback_events:
        if len(key_events) >= 4:
            break
        if extra not in key_events:
            key_events.append(extra)

    negative_tokens = ["паника", "криз", "агресс", "ошиб", "спор"]
    if any(
        token in str(item.get("summary", "")).lower() for item in tail for token in negative_tokens
    ):
        emotional_tone = "напряжённый, требует дополнительного внимания"
    else:
        emotional_tone = "спокойный, уважительный, ориентированный на заботу об Архитекторе"

    open_threads = _extract_focus_threads(tail)
    if any(
        "?" in str(item.get("summary", ""))
        for item in tail
        if str(item.get("source", "")).lower().startswith("архитектор")
    ):
        open_threads.append(
            "ответить на вопросы Архитектора, обозначенные в последних сообщениях")
    if not open_threads:
        open_threads.extend(
            [
                "что нужно улучшить в системе прямо сейчас",
                "какие ограничения были явно проговорены Архитектором",
            ]
        )

    return {
        "time_range": time_range,
        "key_events": key_events[:4],
        "emotional_tone": emotional_tone,
        "open_threads": open_threads[:4],
    }


def write_condensed_summary(summary: dict[str, object]) -> None:
    """Append a condensed summary entry to condensed_history.jsonl."""

    path = _condense_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(TZ).isoformat(timespec="seconds"),
        **summary,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def maybe_condense() -> dict[str, object] | None:
    """Condense recent Continuum entries if the threshold is exceeded."""

    entries = memory_store.load_continuum()
    if not entries:
        return None

    last_condense_index = -1
    for idx in range(len(entries) - 1, -1, -1):
        if entries[idx].get("intent") == "condense":
            last_condense_index = idx
            break

    entries_since = len(entries) - last_condense_index - 1
    if entries_since < CONDENSE_THRESHOLD:
        return None

    tail_count = min(entries_since, CONDENSE_THRESHOLD)
    summary = summarize_continuum_tail(tail_count)
    summary["condensed_at"] = datetime.now(TZ).isoformat(timespec="seconds")
    summary["timezone"] = "Europe/Chisinau"
    write_condensed_summary(summary)

    memory_store.append_continuum(
        {
            "source": "Nomis",
            "summary": f"Конденсация памяти: {summary['time_range']}",
            "intent": "condense",
            "decision": "уплотнение памяти выполнено, смысл сохранён",
        }
    )

    return summary


__all__ = [
    "summarize_continuum_tail",
    "write_condensed_summary",
    "maybe_condense",
]
