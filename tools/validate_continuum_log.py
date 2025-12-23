#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

from contracts_v0_1 import ContinuumEvent


def validate_jsonl(path: str | Path = "memory/continuum_log.jsonl") -> None:
    p = Path(path)
    bad = 0
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            ContinuumEvent.model_validate(obj)
        except Exception as exc:  # pragma: no cover
            bad += 1
            print(f"[BAD] line {i}: {exc}")
    if bad:
        raise SystemExit(f"Validation failed: {bad} bad lines")
    print("OK")


if __name__ == "__main__":  # pragma: no cover
    validate_jsonl()
