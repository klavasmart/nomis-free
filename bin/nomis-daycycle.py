#!/usr/bin/env python3
"""Daily maintenance tasks orchestrator for Nomis ops."""

from __future__ import annotations

import datetime
import json
import subprocess
from pathlib import Path
from typing import Sequence

LOG_DIR = Path("logs/daycycle")
TASKS: tuple[Sequence[str], ...] = (
    ("bash", "-lc", "bin/nomis-health"),
    ("bash", "-lc", "bin/nomis-status"),
    ("bash", "-lc", "bin/ports_cleanup.sh"),
)


def _timestamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%dT%H%M%S")


def _run_task(cmd: Sequence[str]) -> dict[str, str | int]:
    result = subprocess.run(
        cmd,
        shell=False,
        check=False,
        capture_output=True,
        text=True,
    )
    return {
        "cmd": list(cmd),
        "returncode": getattr(result, "returncode", 0),
        "stdout": (getattr(result, "stdout", "") or "").strip(),
        "stderr": (getattr(result, "stderr", "") or "").strip(),
    }


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "ts": _timestamp(),
        "tasks": [_run_task(cmd) for cmd in TASKS],
    }
    path = LOG_DIR / f"daycycle_{report['ts']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
