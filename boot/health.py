"""Health snapshot utilities for Nomis boot diagnostics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core import policy
from core.memory import Memory
from core.state import get_internal_state
from memory import store as memory_store

BACKUP_DIR = memory_store.BACKUP_DIR
SELF_AUDIT_PATH: Path = memory_store.SELFAUDIT_LAST_PATH
_MEMORY = Memory()


def _latest_backup() -> str:
    if not BACKUP_DIR.exists():
        return ""
    backups = sorted(BACKUP_DIR.glob("*.json.bak"))
    if not backups:
        return ""
    return backups[-1].name


def _last_continuum_tail() -> tuple[int, str]:
    tail_items = _MEMORY.recent(limit=5)
    tail = [
        {
            "timestamp": item.created_at,
            "source": item.role,
            "summary": item.text,
            "meta": item.meta,
        }
        for item in tail_items
    ]
    count = len(tail)
    last_ts = ""
    if tail:
        last_ts = tail[-1].get("timestamp", "") or ""
    return count, last_ts


def _last_self_audit() -> tuple[str, str, dict[str, bool]]:
    if not SELF_AUDIT_PATH.exists():
        return "", "", {}

    content = SELF_AUDIT_PATH.read_text(encoding="utf-8").strip()
    summary = ""
    policy_status: dict[str, bool] = {}
    for line in content.splitlines():
        if line.startswith("Новые наблюдения:"):
            summary = line.split(":", 1)[-1].strip()
        if line.startswith("Policy status JSON:"):
            try:
                policy_status = json.loads(line.split(":", 1)[-1].strip())
            except json.JSONDecodeError:
                policy_status = {}
    return content, summary, policy_status


def get_health_snapshot() -> dict[str, Any]:
    """Return a consolidated view of Nomis runtime health."""

    persona = memory_store.load_identity()
    architect = memory_store.load_architect_profile()
    focus = memory_store.load_focus()

    continuum_count, last_continuum = _last_continuum_tail()
    audit_text, audit_summary, policy_status = _last_self_audit()
    silence_flagged = "низкая активность" in (audit_summary or "").lower()
    guard_statuses = policy.collect_guard_status()
    policy_ok = policy.policy_ok(guard_statuses)
    policy_status = policy_status or {name: ok for name, ok in guard_statuses}
    last_backup_name = _latest_backup()
    last_backup_path = str(
        BACKUP_DIR / last_backup_name) if last_backup_name else ""

    return {
        "identity_loaded": bool(persona),
        "architect_profile_loaded": bool(architect),
        "working_context_present": bool(
            isinstance(focus, dict) and focus.get(
                "focus") and focus.get("next_step")
        ),
        "continuum_tail_count": continuum_count,
        "last_continuum_timestamp": last_continuum,
        "backup_last_written": last_backup_path,
        "self_audit_last_report": audit_text,
        "self_audit_summary": audit_summary or "сводка отсутствует",
        "silence_flagged": silence_flagged,
        "policy_ok": policy_ok,
        "policy_status": policy_status,
        "internal_state": get_internal_state(),
    }


__all__ = ["get_health_snapshot"]
