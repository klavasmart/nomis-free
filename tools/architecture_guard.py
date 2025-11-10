"""Architecture guard checks for core Nomis workflows.

This module verifies that architecture-critical changes are synced with docs and
that runtime instructions stay consistent (e.g. `dml-env` usage).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCH_DOC = ROOT / "docs" / "ARCHITECTURE.md"
SCRIPTS_DOC = ROOT / "docs" / "scripts_inventory.md"

CRITICAL_PREFIXES = (
    "core/",
    "interfaces/",
    "memory/",
    "storage/",
    "observability/",
    "cli/",
    "tools/",
    "web/",
)

SCRIPT_PREFIXES = (
    "scripts/",
    "bin/",
    "cli/",
)

BACKUP_SUFFIXES = (".bak", ".orig", ".broken")


@dataclass
class GuardReport:
    ok: bool
    changed: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "changed": self.changed,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def _normalize(path: str) -> str:
    return path.lstrip("./")


def _git_changes(root: Path) -> list[dict[str, str]]:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, PermissionError):
        return []
    lines: list[dict[str, str]] = []
    for line in out.stdout.splitlines():
        line = line.rstrip("\n")
        if not line:
            continue
        status = line[:2]
        path = line[3:] if len(line) > 3 else ""
        lines.append({"status": status, "path": _normalize(path)})
    return lines


def _needs_architecture_update(changed: Iterable[str]) -> bool:
    for path in changed:
        for prefix in CRITICAL_PREFIXES:
            if path.startswith(prefix):
                return True
    return False


def _check_architecture_doc() -> str | None:
    if not ARCH_DOC.exists():
        return "docs/ARCHITECTURE.md отсутствует"
    text = ARCH_DOC.read_text(encoding="utf-8")
    if "dml-env" not in text:
        return "В docs/ARCHITECTURE.md нет упоминания dml-env"
    if "arch_guard" not in text and "architecture" not in text.lower():
        return "docs/ARCHITECTURE.md не описывает архитектурные проверки"
    return None


def _check_scripts_inventory(changed: Iterable[str]) -> str | None:
    if not SCRIPTS_DOC.exists():
        return "docs/scripts_inventory.md отсутствует"
    touched = False
    for path in changed:
        if path == "bin/nomisctl" or any(path.startswith(prefix) for prefix in SCRIPT_PREFIXES):
            touched = True
            break
    if touched and "docs/scripts_inventory.md" not in changed:
        return "Изменения в scripts/bin/cli требуют обновить docs/scripts_inventory.md"
    return None


def _find_backup_artifacts(changed: Iterable[dict[str, str]], root: Path) -> list[str]:
    offenders: list[str] = []
    for record in changed:
        path = record.get("path", "")
        status = (record.get("status") or "").strip()
        if path.endswith(BACKUP_SUFFIXES) and status not in {"D", "D?", "?D"}:
            offenders.append(path)
    return offenders


def run_guard(
    *,
    root: Path | None = None,
    changed_files: Iterable[str] | None = None,
) -> dict:
    repo_root = root or ROOT
    raw_changes = list(
        changed_files) if changed_files is not None else _git_changes(repo_root)
    normalized_records: list[dict[str, str]] = []
    for item in raw_changes:
        if isinstance(item, dict):
            status = str(item.get("status") or "")
            path = str(item.get("path") or "")
        else:
            status = ""
            path = str(item)
        normalized_records.append(
            {"status": status.strip(), "path": _normalize(path)})
    visible_records = [
        rec for rec in normalized_records if rec["status"] not in {"D", "D?", "?D"}]
    changed = [rec["path"] for rec in visible_records]
    errors: list[str] = []
    warnings: list[str] = []

    doc_issue = _check_architecture_doc()
    if doc_issue:
        errors.append(doc_issue)

    scripts_issue = _check_scripts_inventory(changed)
    if scripts_issue:
        errors.append(scripts_issue)

    if changed:
        needs_update = _needs_architecture_update(changed)
        if needs_update and "docs/ARCHITECTURE.md" not in changed:
            errors.append(
                "Архитектура изменилась (core/interfaces/...) без обновления docs/ARCHITECTURE.md"
            )
    else:
        warnings.append(
            "Нет незакоммиченных изменений — проверка структуры пропущена")

    backups = _find_backup_artifacts(normalized_records, repo_root)
    if backups:
        preview = ", ".join(backups[:5])
        warnings.append(f"Обнаружены резервные файлы (.*bak/.orig): {preview}")

    return GuardReport(ok=not errors, changed=changed, errors=errors, warnings=warnings).to_dict()


def main() -> int:
    report = run_guard()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
