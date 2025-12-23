"""Deterministic self-audit engine used in regression tests."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class SelfAudit:
    log: Path = Path("memory/continuum_log.jsonl")
    out_dir: Path = Path("memory")
    report_path: Path | None = None

    def _entries(self) -> list[dict[str, Any]]:
        if not self.log.exists():
            return []
        entries: list[dict[str, Any]] = []
        for line in self.log.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return entries

    def _analyze(self, entries: list[dict[str, Any]]) -> dict[str, Any]:
        total = len(entries)
        avg_conf = 0.0
        avg_error = 0.0
        if entries:
            avg_conf = sum(float(entry.get("confidence", 0) or 0) for entry in entries) / total
            avg_error = sum(float(entry.get("prediction_error", 0) or 0) for entry in entries) / total
        state = "steady"
        flags: list[str] = []
        if avg_conf <= 0.6 and avg_error >= 0.6:
            state = "drift"
            flags.append("drift_suspected")
        reflection = (
            "Я ощущаю, что анализирую {total} событий: средняя уверенность"
            f" {avg_conf:.2f}, ошибка {avg_error:.2f}."
        )
        return {
            "stats": {
                "entries_analyzed": total,
                "avg_confidence": round(avg_conf, 3),
                "avg_prediction_error": round(avg_error, 3),
            },
            "metacognition_state": state,
            "metacognition_flags": flags,
            "reflection": reflection,
        }

    def run(self) -> dict[str, Any]:
        entries = self._entries()
        report = self._analyze(entries)
        target = self.report_path or (self.out_dir / "self_audit_report.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report


__all__ = ["SelfAudit"]
