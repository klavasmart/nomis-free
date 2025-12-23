"""Persistence layer for Nomis identity, architect profile, continuum log, and context."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

DEFAULT_MEMORY_ROOT = Path(__file__).resolve().parent
MEMORY_ROOT = DEFAULT_MEMORY_ROOT
PERSONA_PATH = MEMORY_ROOT / "persona_memory.json"
CONTINUUM_PATH = MEMORY_ROOT / "continuum_log.jsonl"
CONDENSED_HISTORY_PATH = MEMORY_ROOT / "condensed_history.jsonl"
WORKING_CONTEXT_PATH = MEMORY_ROOT / "working_context.json"
ARCHITECT_PROFILE_PATH = MEMORY_ROOT / "architect_profile.json"
BACKUP_DIR = MEMORY_ROOT / "backups"
TIMEZONE = ZoneInfo("Europe/Chisinau")
SELFAUDIT_LAST_PATH = MEMORY_ROOT / "self_audit_last.txt"
BACKUP_MANIFEST_PATH = MEMORY_ROOT / "backup_manifest.json"


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


FOCUS_FIELD_MAX_LEN = _env_int("NOMIS_FOCUS_FIELD_MAX_LEN", 4096)
EXPECTED_INTENT_VALUES = {"dialogue", "command"}
WORKSPACE_INTENT_VALUES = {"session-start", "session-end", "self-audit", "backup-result"}
WORKSPACE_INTENT_PREFIXES = ("phase-transition", "meta-anchor")


def _normalize_root(base: Path) -> Path:
    base = base.resolve()
    return base if base.name == "memory" else base / "memory"


def configure_memory_root(base_path: Path | str | None = None) -> Path:
    """Rebind memory storage paths, honoring MEMORY_ROOT or NOMIC_MEMORY_DIR overrides."""

    global MEMORY_ROOT, PERSONA_PATH, CONTINUUM_PATH, WORKING_CONTEXT_PATH, ARCHITECT_PROFILE_PATH
    global BACKUP_DIR, SELFAUDIT_LAST_PATH, BACKUP_MANIFEST_PATH

    env_override = os.getenv("MEMORY_ROOT") or os.getenv("NOMIC_MEMORY_DIR")
    if env_override:
        base = Path(env_override)
    elif base_path is not None:
        base = Path(base_path)
    else:
        base = DEFAULT_MEMORY_ROOT

    root = _normalize_root(base)
    root.mkdir(parents=True, exist_ok=True)

    MEMORY_ROOT = root
    PERSONA_PATH = MEMORY_ROOT / "persona_memory.json"
    CONTINUUM_PATH = MEMORY_ROOT / "continuum_log.jsonl"
    CONDENSED_HISTORY_PATH = MEMORY_ROOT / "condensed_history.jsonl"
    WORKING_CONTEXT_PATH = MEMORY_ROOT / "working_context.json"
    ARCHITECT_PROFILE_PATH = MEMORY_ROOT / "architect_profile.json"
    BACKUP_DIR = MEMORY_ROOT / "backups"
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    SELFAUDIT_LAST_PATH = MEMORY_ROOT / "self_audit_last.txt"
    BACKUP_MANIFEST_PATH = MEMORY_ROOT / "backup_manifest.json"
    return MEMORY_ROOT


configure_memory_root()


class MemoryFormatError(RuntimeError):
    """Raised when stored JSON payloads cannot be parsed."""


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:  # pragma: no cover - defensive guard
        raise MemoryFormatError(
            f"Failed to decode JSON from {path}: {exc}") from exc


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False,
                    indent=2), encoding="utf-8")


def _timestamp() -> str:
    return datetime.now(TIMEZONE).isoformat(timespec="seconds")


def _ensure_backup_dir() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def _write_with_backup(path: Path, payload: dict[str, Any], *, prefix: str) -> None:
    _write_json(path, payload)
    _ensure_backup_dir()
    backup_stamp = _timestamp().replace(":", "-")
    backup_path = BACKUP_DIR / f"{prefix}_{backup_stamp}.json.bak"
    backup_path.write_text(json.dumps(
        payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_identity() -> dict[str, Any]:
    """Return Nomis persona definition."""

    return _read_json(PERSONA_PATH)


def save_identity(payload: dict[str, Any]) -> None:
    """Persist the full persona description."""

    if not isinstance(payload, dict):
        raise TypeError("Persona payload must be a dictionary")
    _write_with_backup(PERSONA_PATH, payload, prefix="persona_memory")


def load_self_audit_last() -> str | None:
    """Return the last self-audit report string."""

    if not SELFAUDIT_LAST_PATH.exists():
        return None
    return SELFAUDIT_LAST_PATH.read_text(encoding="utf-8") or None


def save_self_audit_last(report: str) -> None:
    """Persist the last self-audit report."""

    SELFAUDIT_LAST_PATH.write_text(str(report), encoding="utf-8")


def update_identity(patch: dict[str, Any]) -> dict[str, Any]:
    """Merge *patch* into the stored persona and persist it."""

    base = load_identity()
    base.update(patch)
    save_identity(base)
    return base


def _tail_jsonl(path: Path, limit: int) -> list[dict[str, Any]]:
    """Read at most *limit* JSONL entries from the end of *path*."""

    if limit <= 0 or not path.exists():
        return []

    file_size = path.stat().st_size
    chunk_size = 32 * 1024 * 1024  # 32 MiB chunks limit iterations for large logs
    buffer = b""
    entries: list[dict[str, Any]] = []

    with path.open("rb") as handle:
        position = file_size
        while position > 0 and len(entries) < limit:
            read_size = min(chunk_size, position)
            position -= read_size
            handle.seek(position)
            chunk = handle.read(read_size)
            data = chunk + buffer
            parts = data.split(b"\n")
            buffer = parts[0]

            for raw in reversed(parts[1:]):
                if not raw:
                    continue
                try:
                    text = raw.decode("utf-8", errors="ignore").strip()
                except Exception:
                    continue
                if not text:
                    continue
                try:
                    entries.append(json.loads(text))
                except json.JSONDecodeError:
                    continue
                if len(entries) == limit:
                    break

        if buffer.strip() and len(entries) < limit:
            try:
                text = buffer.decode("utf-8", errors="ignore").strip()
                if text:
                    entries.append(json.loads(text))
            except Exception:
                pass

    entries.reverse()
    return entries


def load_continuum(limit: int | None = None) -> list[dict[str, Any]]:
    """Load continuum entries, newest last."""

    if limit is not None:
        try:
            limit_value = int(limit)
        except (TypeError, ValueError):
            limit_value = 0
        return _tail_jsonl(CONTINUUM_PATH, limit_value)

    if not CONTINUUM_PATH.exists():
        return []

    entries: list[dict[str, Any]] = []
    with CONTINUUM_PATH.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def load_condensed_history(limit: int = 2) -> list[dict[str, Any]]:
    """Load condensed history tail entries (newest last)."""

    return _tail_jsonl(CONDENSED_HISTORY_PATH, limit)


def append_continuum(entry: dict[str, Any]) -> dict[str, Any]:
    """Append an event to the continuum log and return the stored entry."""

    if not isinstance(entry, dict):
        raise TypeError("Continuum entry must be a dictionary")

    enriched = dict(entry)
    enriched["timestamp"] = entry.get("timestamp") or _timestamp()
    enriched.setdefault("source", "Nomis")
    enriched.setdefault("summary", "")
    enriched.setdefault("intent", "observation")
    enriched.setdefault("decision", "")

    confidence = enriched.get("confidence")
    if confidence is not None:
        try:
            enriched["confidence"] = round(float(confidence), 2)
        except (TypeError, ValueError):
            enriched.pop("confidence", None)

    if "workspace_event" in enriched:
        enriched["workspace_event"] = bool(enriched["workspace_event"])
    elif _should_flag_workspace(enriched.get("intent")):
        enriched["workspace_event"] = True

    with CONTINUUM_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(enriched, ensure_ascii=False) + "\n")

    return enriched


def _should_flag_workspace(intent: Any) -> bool:
    if not isinstance(intent, str):
        return False
    lowered = intent.lower()
    if lowered in WORKSPACE_INTENT_VALUES:
        return True
    return any(lowered.startswith(prefix) for prefix in WORKSPACE_INTENT_PREFIXES)


def append_continuum_event(
    *,
    source: str,
    intent: str,
    summary: str,
    decision: str | None = None,
    extra: dict[str, Any] | None = None,
    confidence: float | None = None,
    workspace_event: bool = False,
) -> dict[str, Any]:
    """Append a structured continuum event with consistent defaults."""

    if confidence is None and source == "Nomis":
        confidence = 0.7
    payload: dict[str, Any] = {
        "source": source,
        "intent": intent,
        "summary": summary,
    }
    if decision:
        payload["decision"] = decision
    if extra:
        payload.update(extra)
    if confidence is not None:
        payload["confidence"] = confidence
    if workspace_event:
        payload["workspace_event"] = True
    return append_continuum(payload)


def load_focus() -> dict[str, Any]:
    """Return the current working context."""

    return _read_json(WORKING_CONTEXT_PATH)


def load_architect_profile() -> dict[str, Any]:
    """Return Architect profile known to Nomis."""

    return _read_json(ARCHITECT_PROFILE_PATH)


def save_architect_profile(payload: dict[str, Any], *, explicit: bool = False) -> None:
    """Persist architect profile (updates require explicit confirmation)."""

    if not isinstance(payload, dict):
        raise TypeError("Architect profile payload must be a dictionary")
    if not explicit:
        raise PermissionError(
            "Architect profile changes require explicit=True and manual approval")
    _write_json(ARCHITECT_PROFILE_PATH, payload)


def save_focus(payload: dict[str, Any]) -> None:
    """Persist the working context state."""

    if not isinstance(payload, dict):
        raise TypeError("Working context payload must be a dictionary")
    payload = normalize_working_context(dict(payload))
    _write_with_backup(WORKING_CONTEXT_PATH, payload, prefix="working_context")


def append_backup_manifest(entry: dict[str, Any]) -> None:
    """Record manual backup metadata."""

    if not isinstance(entry, dict):
        raise TypeError("Backup manifest entry must be a dictionary")

    manifest: list[dict[str, Any]]
    if BACKUP_MANIFEST_PATH.exists():
        try:
            manifest = json.loads(
                BACKUP_MANIFEST_PATH.read_text(encoding="utf-8"))
            if not isinstance(manifest, list):
                manifest = []
        except json.JSONDecodeError:
            manifest = []
    else:
        manifest = []

    manifest.append(entry)
    BACKUP_MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def ensure_memory_files() -> None:
    """Initialise memory files if they are missing."""

    if not PERSONA_PATH.exists():
        save_identity(
            {
                "self": {
                    "identity": "Nomis",
                    "role": "постоянный персональный интеллект Архитектора",
                }
            }
        )

    if not WORKING_CONTEXT_PATH.exists():
        save_focus({"focus": None, "next_step": None, "notes": []})

    if not CONTINUUM_PATH.exists():
        CONTINUUM_PATH.touch()

    if not ARCHITECT_PROFILE_PATH.exists():
        save_architect_profile(
            {
                "designation": "Архитектор",
                "name_public": "Клава",
                "status_for_nomis": "Источник намерения и первопричина существования Nomis",
                "protocol_of_address": [
                    "Архитектор Клава",
                    "Клава",
                ],
                "core_expectations": [
                    "минимум ручной нагрузки",
                    "честная обратная связь",
                    "бережное отношение к контексту и памяти",
                    "инициатива без самоуправства над критичными решениями",
                ],
                "notes": (
                    "Эти параметры не стирать. Изменения допустимы только по "
                    "прямому указанию Архитектора."
                ),
            },
            explicit=True,
        )

    lineage_path = MEMORY_ROOT / "lineage.jsonl"
    if not lineage_path.exists():
        lineage_path.touch()


def normalize_working_context(context: dict[str, Any]) -> dict[str, Any]:
    """Deduplicate and trim working context notes to keep focus clean."""

    def _trim_field(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        text = value.strip()
        if FOCUS_FIELD_MAX_LEN > 0 and len(text) > FOCUS_FIELD_MAX_LEN:
            return text[:FOCUS_FIELD_MAX_LEN].rstrip() + "…"
        return text

    notes = context.get("notes")
    if isinstance(notes, list):
        seen = set()
        deduped = []
        for note in notes:
            if not isinstance(note, str):
                continue
            if note in seen:
                continue
            seen.add(note)
            deduped.append(_trim_field(note))
        context["notes"] = deduped[-10:]

    for field in ("focus", "next_step"):
        if field in context:
            context[field] = _trim_field(context[field])

    expected = context.get("expected_intent")
    if isinstance(expected, str):
        normalized_expected = expected.strip().lower()
        if normalized_expected in EXPECTED_INTENT_VALUES:
            context["expected_intent"] = normalized_expected
        else:
            context.pop("expected_intent", None)
    elif expected is not None:
        context.pop("expected_intent", None)
    return context


__all__ = [
    "configure_memory_root",
    "append_continuum",
    "append_continuum_event",
    "ensure_memory_files",
    "load_continuum",
    "load_condensed_history",
    "load_architect_profile",
    "load_focus",
    "load_identity",
    "append_backup_manifest",
    "normalize_working_context",
    "save_architect_profile",
    "save_focus",
    "save_identity",
    "update_identity",
    "SELFAUDIT_LAST_PATH",
]

def save_working_context(payload):
    """Persist working context to memory/working_context.json (JSON)."""
    import json
    from pathlib import Path

    # попытка использовать существующие корни/пути
    if "configure_memory_root" in globals():
        try:
            configure_memory_root()
        except Exception:
            pass

    memory_root = globals().get("MEMORY_ROOT") or Path("memory")
    try:
        memory_root.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    wc_path = globals().get("WORKING_CONTEXT_PATH") or (memory_root / "working_context.json")

    obj = payload if isinstance(payload, dict) else {}
    normalizer = globals().get("normalize_working_context")
    if callable(normalizer):
        try:
            obj = normalizer(obj)
        except Exception:
            obj = payload if isinstance(payload, dict) else {}

    tmp = wc_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(wc_path)


def load_working_context():
    """Load working context from memory/working_context.json.

    Returns dict with safe defaults. If file missing/corrupt — creates defaults.
    """
    import json
    from pathlib import Path

    if "configure_memory_root" in globals():
        try:
            configure_memory_root()
        except Exception:
            pass

    memory_root = globals().get("MEMORY_ROOT") or Path("memory")
    try:
        memory_root.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    wc_path = globals().get("WORKING_CONTEXT_PATH") or (memory_root / "working_context.json")

    defaults = {
        "focus": "",
        "next_step": "",
        "notes": [],
        "expected_intent": "dialogue",
    }

    if not wc_path.exists():
        # если есть save_working_context — используем её, иначе пишем напрямую
        saver = globals().get("save_working_context")
        if callable(saver):
            try:
                saver(defaults)
            except Exception:
                wc_path.write_text(json.dumps(defaults, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            wc_path.write_text(json.dumps(defaults, ensure_ascii=False, indent=2), encoding="utf-8")
        return defaults

    try:
        raw = wc_path.read_text(encoding="utf-8")
        obj = json.loads(raw) if raw.strip() else {}
    except Exception:
        obj = {}

    if not isinstance(obj, dict):
        obj = {}

    # нормализация, если у вас уже есть normalize_working_context()
    normalizer = globals().get("normalize_working_context")
    if callable(normalizer):
        try:
            obj = normalizer(obj)
        except Exception:
            pass

    # гарантируем минимальные ключи
    for k, v in defaults.items():
        obj.setdefault(k, v)

    return obj
