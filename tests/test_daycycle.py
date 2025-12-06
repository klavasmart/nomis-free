import datetime
import importlib.util
from pathlib import Path


def _load_daycycle():
    spec = importlib.util.spec_from_file_location(
        "nomis_daycycle", Path("bin/nomis-daycycle.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_daycycle_no_legacy(monkeypatch, tmp_path):
    daycycle = _load_daycycle()
    daycycle.LOG_DIR = tmp_path / "logs"
    daycycle.LOG_DIR.mkdir(parents=True, exist_ok=True)

    called = []

    class _FakeResult:
        stdout = ""

    def fake_run(cmd, shell, check, capture_output, text):
        called.append(cmd)
        return _FakeResult()

    monkeypatch.setattr(daycycle.subprocess, "run", fake_run)

    class _FixedDatetime(datetime.datetime):
        @classmethod
        def now(cls):
            return cls(2024, 1, 1)

    monkeypatch.setattr(daycycle.datetime, "datetime", _FixedDatetime)

    daycycle.main()

    assert called
    assert all("nomis_core" not in cmd for cmd in called)
    reports = list(daycycle.LOG_DIR.glob("daycycle_*.json"))
    assert reports
