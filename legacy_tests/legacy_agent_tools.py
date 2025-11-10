# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import os
import textwrap
import time
from pathlib import Path

from core import agent_tools as tools


def test_sh_run_truncates_output(tmp_path, monkeypatch):
    # isolate repo root to temporary directory
    monkeypatch.setattr(tools, "REPO_ROOT", Path(tmp_path))
    big_output = "A" * 120000
    cmd = f"python3 - <<'PY'\nprint('{big_output}')\nPY"
    result = tools.sh_run(
        cmd, limits={"stdout_max": 2000, "stderr_max": 1000, "cpu_seconds": 5})
    assert result["ok"] is True
    assert result["returncode"] == 0
    assert result["stdout"].endswith("[truncated]")
    assert result["stderr"] == ""


def test_py_run_truncates_and_cleans(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "REPO_ROOT", Path(tmp_path))
    monkeypatch.setitem(tools.DEFAULT_LIMITS, "stdout_max", 2000)
    monkeypatch.setitem(tools.DEFAULT_LIMITS, "stderr_max", 500)
    monkeypatch.setitem(tools.DEFAULT_LIMITS, "cpu_seconds", 5)
    script = textwrap.dedent(
        """
        import sys
        for _ in range(1000):
            print('line-of-output')
        sys.stderr.write('err-' * 1000)
        """
    )
    result = tools.py_run(script)
    assert result["ok"] is True
    assert result["returncode"] == 0
    assert "[truncated]" in result["stdout"] or "[truncated]" in result["output"]
    tmp_dir = Path(tmp_path) / ".nomis_tmp"
    assert tmp_dir.exists()
    # temp file should be cleaned up
    assert not any(tmp_dir.glob("*.py"))


def test_sh_run_timeout_marks_timeout_status(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "REPO_ROOT", Path(tmp_path))
    cmd = "python3 - <<'PY'\nimport time\ntime.sleep(8)\nPY"
    result = tools.sh_run(cmd, limits={"cpu_seconds": 1})
    assert result["ok"] is False
    assert result["timeout"] is True
    assert result["returncode"] == 124
    assert result["stderr"] == "timeout"


def test_rlimit_fsize_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "REPO_ROOT", Path(tmp_path))
    cmd = "python3 - <<'PY'\nwith open('big.bin', 'wb') as fh:\n    fh.write(b'0' * (12 * 1024 * 1024))\nPY"
    result = tools.sh_run(cmd, limits={"cpu_seconds": 5})
    assert result["ok"] is False
    assert result["returncode"] != 0
    combined = "\n".join([result.get("stdout", ""), result.get("stderr", "")])
    assert "File too large" in combined or "errno 27" in combined or "Errno 27" in combined


def test_gc_tmp_removes_stale_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "REPO_ROOT", Path(tmp_path))
    tmp_root = Path(tmp_path) / ".nomis_tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    stale_file = tmp_root / "stale.txt"
    stale_file.write_text("x")
    old = time.time() - 7200
    os.utime(stale_file, (old, old))
    result = tools.sh_run("true")
    assert result["ok"] is True
    assert not stale_file.exists()
