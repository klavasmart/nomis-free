from __future__ import annotations

import textwrap
from pathlib import Path

from tools import architecture_guard as guard


def _write_doc(path: Path, *, include_env: bool = True) -> None:
    content = "# Architecture\n"
    if include_env:
        content += "Use dml-env for runtime.\n"
    content += "arch_guard ensures compliance.\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content), encoding="utf-8")


def test_guard_requires_architecture_doc_update(tmp_path: Path, monkeypatch) -> None:
    doc_path = tmp_path / "docs" / "ARCHITECTURE.md"
    _write_doc(doc_path)
    monkeypatch.setattr(guard, "ARCH_DOC", doc_path)

    report = guard.run_guard(root=tmp_path, changed_files=[
                             "core/new_module.py"])
    assert not report["ok"]
    assert any("ARCHITECTURE.md" in err for err in report["errors"])

    report_ok = guard.run_guard(
        root=tmp_path,
        changed_files=["core/new_module.py", "docs/ARCHITECTURE.md"],
    )
    assert report_ok["ok"]


def test_guard_requires_dml_env_reference(tmp_path: Path, monkeypatch) -> None:
    doc_path = tmp_path / "docs" / "ARCHITECTURE.md"
    _write_doc(doc_path, include_env=False)
    monkeypatch.setattr(guard, "ARCH_DOC", doc_path)

    report = guard.run_guard(root=tmp_path, changed_files=[
                             "docs/ARCHITECTURE.md"])
    assert not report["ok"]
    assert any("dml-env" in err for err in report["errors"])


def test_guard_requires_scripts_inventory(tmp_path: Path, monkeypatch) -> None:
    arch_doc = tmp_path / "docs" / "ARCHITECTURE.md"
    _write_doc(arch_doc)
    scripts_doc = tmp_path / "docs" / "scripts_inventory.md"
    monkeypatch.setattr(guard, "ARCH_DOC", arch_doc)
    monkeypatch.setattr(guard, "SCRIPTS_DOC", scripts_doc)

    report_missing = guard.run_guard(
        root=tmp_path, changed_files=["scripts/new_task.sh"])
    assert not report_missing["ok"]
    assert any("scripts_inventory" in err for err in report_missing["errors"])

    scripts_doc.write_text("inventory\n", encoding="utf-8")
    report_ok = guard.run_guard(
        root=tmp_path,
        changed_files=["scripts/new_task.sh", "docs/scripts_inventory.md"],
    )
    assert report_ok["ok"]


def test_guard_warns_on_backup_files(tmp_path: Path, monkeypatch) -> None:
    arch_doc = tmp_path / "docs" / "ARCHITECTURE.md"
    scripts_doc = tmp_path / "docs" / "scripts_inventory.md"
    _write_doc(arch_doc)
    scripts_doc.write_text("inventory\n", encoding="utf-8")
    monkeypatch.setattr(guard, "ARCH_DOC", arch_doc)
    monkeypatch.setattr(guard, "SCRIPTS_DOC", scripts_doc)

    report = guard.run_guard(
        root=tmp_path,
        changed_files=["core/module.py.bak",
            "docs/ARCHITECTURE.md", "docs/scripts_inventory.md"],
    )
    assert report["ok"]
    assert any(".bak" in warn for warn in report["warnings"])
