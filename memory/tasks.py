"""Simple task registry for Nomis promises and open intentions."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import store as memory_store

TZ = ZoneInfo("Europe/Chisinau")


def _timestamp() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _todos_path() -> Path:
    return memory_store.MEMORY_ROOT / "todos.json"


def _ensure_file() -> None:
    path = _todos_path()
    if not path.exists():
        path.write_text(json.dumps(
            {"tasks": []}, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_payload() -> dict[str, object]:
    _ensure_file()
    path = _todos_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        data = {"tasks": []}
    if not isinstance(data, dict):
        data = {"tasks": []}
    data.setdefault("tasks", [])
    return data


def _write_payload(payload: dict[str, object]) -> None:
    path = _todos_path()
    path.write_text(json.dumps(payload, ensure_ascii=False,
                    indent=2), encoding="utf-8")


def todos_path() -> Path:
    """Return current todos.json path (alias for compatibility)."""

    return _todos_path()


def load_tasks() -> dict[str, object]:
    """Return full todos payload."""

    return _read_payload()


def add_task(title: str, notes: str = "") -> None:
    """Append a new pending task to the registry."""

    if not title:
        raise ValueError("Task title must not be empty")

    payload = _read_payload()
    tasks = payload.get("tasks")
    if not isinstance(tasks, list):
        tasks = []
        payload["tasks"] = tasks

    tasks.append(
        {
            "title": title,
            "status": "pending",
            "notes": notes,
            "added_at": _timestamp(),
        }
    )
    _write_payload(payload)


def list_open_tasks() -> list[dict[str, object]]:
    """Return pending tasks sorted by insertion order."""

    payload = _read_payload()
    tasks = payload.get("tasks")
    if not isinstance(tasks, list):
        return []
    return [task for task in tasks if isinstance(task, dict) and task.get("status") != "done"]


def mark_task_done(title: str) -> None:
    """Mark the first task with matching title as completed."""

    if not title:
        raise ValueError("Task title must not be empty")

    payload = _read_payload()
    tasks = payload.get("tasks")
    updated = False
    if isinstance(tasks, list):
        for task in tasks:
            if not isinstance(task, dict):
                continue
            if task.get("title") == title and task.get("status") != "done":
                task["status"] = "done"
                task["closed_at"] = _timestamp()
                updated = True
                break
    if updated:
        _write_payload(payload)


__all__ = [
    "load_tasks",
    "add_task",
    "list_open_tasks",
    "mark_task_done",
    "todos_path",
]
