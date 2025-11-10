#!/usr/bin/env python3
"""Periodic watchdog that keeps FAISS index in sync with storage/entries.jsonl.

The previous variant imported non-existent helpers and crashed. This version uses
MemoryMaintainer directly, watching for file changes and triggering reindex when
needed. Logging happens in logs/memory_watchdog.log.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from core.memory_maintainer import MemoryMaintainer  # type: ignore
except ModuleNotFoundError as exc:  # pragma: no cover - env without faiss
    sys.stderr.write(f"[watchdog] cannot import MemoryMaintainer: {exc}\n")
    sys.exit(1)

LOG_FILE = ROOT / "logs" / "memory_watchdog.log"
ENTRIES_PATH = ROOT / "storage" / "entries.jsonl"
SQLITE_PATH = ROOT / "memory" / "retrieval.sqlite"
FAISS_INDEX = ROOT / "memory" / "retrieval_index.faiss"
WATCH_INTERVAL = int(os.getenv("WATCHDOG_INTERVAL", "10"))


def log(message: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    line = f"[{ts}] {message}"
    print(line)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def snapshot() -> tuple[float, float]:
    entries_mtime = ENTRIES_PATH.stat().st_mtime if ENTRIES_PATH.exists() else 0.0
    sqlite_mtime = SQLITE_PATH.stat().st_mtime if SQLITE_PATH.exists() else 0.0
    return entries_mtime, sqlite_mtime


def load_last_index_meta() -> dict[str, object]:
    if not FAISS_INDEX.exists():
        return {}
    meta_path = ROOT / "memory" / "retrieval_meta.json"
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def main() -> None:
    log("[watchdog] starting FAISS monitor")
    mm = MemoryMaintainer()
    mm.ensure_aux_tables()
    last_state = snapshot()
    last_meta = load_last_index_meta()

    while True:
        try:
            current_state = snapshot()
            if current_state != last_state or not FAISS_INDEX.exists():
                log(
                    f"[watchdog] detected memory change (state={current_state})")
                result = mm.reindex_faiss()
                log(f"[watchdog] reindex result: {result}")
                last_state = current_state
                last_meta = load_last_index_meta()
            else:
                log(
                    f"[watchdog] nothing to do (entries unchanged, count={last_meta.get('count', 'n/a')})"
                )
        except Exception as exc:  # pragma: no cover - watchdog should never crash silently
            log(f"[watchdog] error: {exc}")
        time.sleep(max(1, WATCH_INTERVAL))


if __name__ == "__main__":
    main()
