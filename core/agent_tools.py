from __future__ import annotations

import fnmatch
import logging
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

_os = os
_Path = Path


def _str(x):
    return "" if x is None else str(x)


def _p(x):
    try:
        return x if isinstance(x, _Path) else _Path(_str(x))
    except Exception:
        return _Path(_str(x or ""))


CM_JSONL = _p(_os.getenv("CODE_MEMORY_JSONL", "storage/code_entries.jsonl"))
CM_SQLITE = _p(_os.getenv("CODE_MEMORY_SQLITE",
               "memory/code_retrieval.sqlite"))

try:  # POSIX resource limits (not available on Windows)
    import resource  # type: ignore
except Exception:  # pragma: no cover - platform specific
    resource = None

try:  # optional: set no_new_privs if libprctl available
    import prctl  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    prctl = None

try:
    from tools.architecture_guard import run_guard as _run_arch_guard
except Exception:  # noqa: BLE001
    _run_arch_guard = None


# --- Jail & limits ---
REPO_ROOT = pathlib.Path(
    os.getenv("NOMIS_REPO_ROOT", "/root/nomis_project")).resolve()
MAX_BYTES = int(os.getenv("AGENT_FS_MAX_BYTES", "200000"))
DEFAULT_LIMITS = {
    "cpu_seconds": int(os.getenv("AGENT_CPU_SECONDS", "10")),
    "rss_mb": int(os.getenv("AGENT_RSS_MB", "512")),
    "nofile": int(os.getenv("AGENT_NOFILE", "256")),
    "stdout_max": int(os.getenv("AGENT_STDOUT_MAX", "100000")),
    "stderr_max": int(os.getenv("AGENT_STDERR_MAX", "50000")),
}

# Ignore policies for listing/glob/grep
IGNORE_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".cache",
}
IGNORE_SUFFIXES = {".pyc", ".pyo", ".so", ".dll", ".dylib"}
IGNORE_NAMES = {"="}  # странные имена, попавшие в дерево


def _ensure_under_repo(p: pathlib.Path) -> None:
    try:
        p.relative_to(REPO_ROOT)
    except Exception:
        raise ValueError(f"path escapes repo: {p}")


def _safe_path(rel: str) -> pathlib.Path:
    p = (REPO_ROOT / (rel or ".")).resolve()
    _ensure_under_repo(p)
    return p


def _rel(p: pathlib.Path) -> str:
    try:
        return str(p.relative_to(REPO_ROOT))
    except Exception:
        return str(p)


def _tmp_root_jail(base: pathlib.Path) -> pathlib.Path:
    tmp_root = base / ".nomis_tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    return tmp_root


def _apply_limits(lim: dict[str, int]) -> Callable[[], None]:
    def _setter() -> None:
        if resource is not None:
            try:
                cpu = int(
                    lim.get("cpu_seconds", DEFAULT_LIMITS["cpu_seconds"]))
                resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
            except Exception:
                pass
            try:
                rss_mb = int(lim.get("rss_mb", DEFAULT_LIMITS["rss_mb"]))
                rss_bytes = rss_mb * 1024 * 1024
                resource.setrlimit(resource.RLIMIT_AS, (rss_bytes, rss_bytes))
            except Exception:
                pass
            try:
                nofile = int(lim.get("nofile", DEFAULT_LIMITS["nofile"]))
                resource.setrlimit(resource.RLIMIT_NOFILE, (nofile, nofile))
            except Exception:
                pass
            try:
                resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))
            except Exception:
                pass
            try:
                limit_bytes = 10 * 1024 * 1024
                resource.setrlimit(resource.RLIMIT_FSIZE,
                                   (limit_bytes, limit_bytes))
            except Exception:
                pass
        if prctl is not None:
            try:
                prctl.set_no_new_privs(True)
            except Exception:
                pass
        try:
            os.setsid()
        except Exception:
            pass

    return _setter


def _prepare_env(tmp_root: pathlib.Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
        "PYTHONUNBUFFERED": "1",
        "TMPDIR": str(tmp_root),
    }
    if extra:
        env.update(extra)
    return env


def _truncate_stream(data: bytes, limit: int) -> str:
    if limit <= 0:
        return ""
    if len(data) <= limit:
        return data.decode("utf-8", errors="replace")
    snippet = data[:limit].decode("utf-8", errors="replace")
    return snippet + "\n... [truncated]"


def _gc_tmp(tmp_root: pathlib.Path, ttl_sec: int = 3600) -> int:
    now = time.time()
    removed = 0
    for entry in tmp_root.glob("*"):
        try:
            age = now - entry.stat().st_mtime
        except Exception:
            continue
        if age <= ttl_sec:
            continue
        try:
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
            removed += 1
        except Exception:
            pass
    if removed:
        logger.debug("tmp_gc_removed=%s ttl=%s path=%s",
                     removed, ttl_sec, tmp_root)
    return removed


def _wall_timeout_seconds(lim: dict[str, int]) -> int:
    cpu_budget = int(lim.get("cpu_seconds", DEFAULT_LIMITS["cpu_seconds"]))
    return max(cpu_budget + 2, 5)


def _build_exec_result(
    returncode: int,
    stdout_txt: str,
    stderr_txt: str,
    *,
    timeout: bool = False,
) -> dict[str, Any]:
    combined = stdout_txt
    if stderr_txt:
        combined = (combined + ("\n" if combined else "")) + stderr_txt
    result = {
        "ok": returncode == 0 and not timeout,
        "returncode": returncode,
        "stdout": stdout_txt,
        "stderr": stderr_txt,
        "output": combined,
        "code": returncode,
        "out": combined,
    }
    if timeout:
        result["timeout"] = True
    return result


# --- FS tools ---


def fs_ls(rel: str = ".", limit: int = 1000) -> dict[str, Any]:
    base = _safe_path(rel)
    if not _p(base).exists():
        return {"error": f"not found: {rel}"}
    items: list[str] = []
    if base.is_file():
        items = [_rel(base)]
    else:
        for child in base.iterdir():
            name = child.name
            if name in IGNORE_NAMES:
                continue
            if child.is_dir() and name in IGNORE_DIRS:
                continue
            if any(name.endswith(suf) for suf in IGNORE_SUFFIXES):
                continue
            items.append(_rel(child))
    items = sorted(set(items), key=lambda x: ("/" not in x, x.lower()))
    truncated = len(items) > limit
    if truncated:
        items = items[:limit]
    return {"items": items, "truncated": truncated}


def fs_read(rel: str, *, max_bytes: int = MAX_BYTES) -> dict[str, Any]:
    p = _safe_path(rel)
    if not _p(p).exists():
        return {"error": f"not found: {rel}"}
    if p.is_dir():
        return {"error": f"is a directory: {rel}"}
    data = p.read_bytes()
    if len(data) > max_bytes:
        data = data[:max_bytes]
        truncated = True
    else:
        truncated = False
    text = data.decode("utf-8", errors="replace")
    return {"path": _rel(p), "text": text, "truncated": truncated}


def fs_write(rel: str, content: str) -> dict[str, Any]:
    p = _safe_path(rel)
    _p(p).parent.mkdir(parents=True, exist_ok=True)
    data = (content or "").encode("utf-8", errors="replace")
    if len(data) > MAX_BYTES:
        return {"error": f"content too large (> {MAX_BYTES} bytes)"}
    p.write_bytes(data)
    return {"path": _rel(p)}


def _iter_files_for_glob(base: pathlib.Path) -> list[pathlib.Path]:
    out: list[pathlib.Path] = []
    for root, dirs, files in os.walk(base):
        # prune ignored dirs
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        root_p = pathlib.Path(root)
        for f in files:
            if f in IGNORE_NAMES:
                continue
            if any(f.endswith(suf) for suf in IGNORE_SUFFIXES):
                continue
            out.append(root_p / f)
    return out


def fs_glob(pattern: str, *, limit: int = 200) -> dict[str, Any]:
    # Supports ** patterns relative to repo root
    files = _iter_files_for_glob(REPO_ROOT)
    hits = []
    for p in files:
        rp = _rel(p)
        if fnmatch.fnmatch(rp, pattern):
            hits.append(rp)
            if len(hits) >= limit:
                break
    return {"matches": hits, "truncated": len(hits) >= limit}


def fs_grep(rel: str, pattern: str, *, max_hits: int = 50) -> dict[str, Any]:
    p = _safe_path(rel)
    if not _p(p).exists():
        return {"error": f"not found: {rel}"}
    if p.is_dir():
        return {"error": f"is a directory: {rel}"}
    try:
        rx = re.compile(pattern)
    except re.error as e:
        return {"error": f"bad regex: {e}"}
    hits: list[dict[str, Any]] = []
    with p.open("r", encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f, 1):
            if rx.search(line):
                hits.append({"file": _rel(p), "line_no": i,
                            "line": line.rstrip("\n")})
                if len(hits) >= max_hits:
                    break
    return {"hits": hits}


# --- Exec tools ---


def sh_run(cmd: str, *, limits: dict[str, int] | None = None) -> dict[str, Any]:
    lim = {**DEFAULT_LIMITS, **(limits or {})}
    tmp_root = _tmp_root_jail(REPO_ROOT)
    _gc_tmp(tmp_root)
    env = _prepare_env(tmp_root)
    args = ["bash", "-lc", cmd]
    try:
        proc = subprocess.Popen(
            args,
            cwd=REPO_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            close_fds=True,
            start_new_session=True,
            preexec_fn=_apply_limits(lim),
        )
        try:
            out, err = proc.communicate(timeout=_wall_timeout_seconds(lim))
        except subprocess.TimeoutExpired:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                pass
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
            return _build_exec_result(124, "", "timeout", timeout=True)

        stdout_txt = _truncate_stream(out or b"", lim["stdout_max"])
        stderr_txt = _truncate_stream(err or b"", lim["stderr_max"])
        rc = proc.returncode
        timeout_flag = False
        if rc == 124:
            timeout_flag = True
        elif rc is not None:
            if rc < 0 and abs(rc) == signal.SIGKILL:
                timeout_flag = True
                rc = 124
            elif rc >= 128 and rc - 128 == signal.SIGKILL:
                timeout_flag = True
                rc = 124
        combined_len = len(
            stdout_txt) + (1 if stdout_txt and stderr_txt else 0) + len(stderr_txt)
        if combined_len > MAX_BYTES:
            truncated = (stdout_txt + ("\n" if stdout_txt and stderr_txt else "") + stderr_txt)[
                :MAX_BYTES
            ]
            if not truncated.endswith("... [truncated]"):
                truncated = truncated + "\n... [truncated]"
            stdout_txt = truncated
            stderr_txt = ""
        if timeout_flag:
            stdout_txt = stdout_txt if stdout_txt else ""
            stderr_txt = "timeout"
        return _build_exec_result(rc, stdout_txt, stderr_txt, timeout=timeout_flag)
    except Exception as exc:
        return _build_exec_result(1, "", f"[error] {exc}")


def py_run(code: str) -> dict[str, Any]:
    tmp_root = _tmp_root_jail(REPO_ROOT)
    _gc_tmp(tmp_root)
    script_path: pathlib.Path | None = None
    lim = DEFAULT_LIMITS
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, dir=tmp_root) as tf:
            tf.write(code)
            tf.flush()
            script_path = pathlib.Path(tf.name)
        env = _prepare_env(tmp_root)
        proc = subprocess.Popen(
            [sys.executable, str(script_path)],
            cwd=REPO_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            close_fds=True,
            start_new_session=True,
            preexec_fn=_apply_limits(lim),
        )
        try:
            out, err = proc.communicate(timeout=_wall_timeout_seconds(lim))
        except subprocess.TimeoutExpired:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                pass
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
            timeout_result = _build_exec_result(
                124, "", "timeout", timeout=True)
            timeout_result["path"] = script_path.name if script_path else ""
            return timeout_result

        stdout_txt = _truncate_stream(out or b"", lim["stdout_max"])
        stderr_txt = _truncate_stream(err or b"", lim["stderr_max"])
        rc = proc.returncode
        timeout_flag = False
        if rc == 124:
            timeout_flag = True
        elif rc is not None:
            if rc < 0 and abs(rc) == signal.SIGKILL:
                timeout_flag = True
                rc = 124
            elif rc >= 128 and rc - 128 == signal.SIGKILL:
                timeout_flag = True
                rc = 124
        combined_len = len(
            stdout_txt) + (1 if stdout_txt and stderr_txt else 0) + len(stderr_txt)
        if combined_len > MAX_BYTES:
            truncated = (stdout_txt + ("\n" if stdout_txt and stderr_txt else "") + stderr_txt)[
                :MAX_BYTES
            ]
            if not truncated.endswith("... [truncated]"):
                truncated = truncated + "\n... [truncated]"
            stdout_txt = truncated
            stderr_txt = ""
        if timeout_flag:
            stdout_txt = stdout_txt if stdout_txt else ""
            stderr_txt = "timeout"
        success = _build_exec_result(
            rc, stdout_txt, stderr_txt, timeout=timeout_flag)
        success["path"] = script_path.name if script_path else ""
        return success
    except Exception as exc:
        failure = _build_exec_result(1, "", f"[error] {exc}")
        failure["path"] = script_path.name if script_path else ""
        return failure
    finally:
        if script_path:
            try:
                script_path.unlink()
            except Exception:
                pass


def pytest_run(sel: str) -> dict[str, Any]:
    py = sys.executable
    cmd = f"{py} -m pytest -q {shlex.quote(sel)}"
    return sh_run(cmd)


def arch_guard() -> dict[str, Any]:
    if _run_arch_guard is None:
        return {"ok": False, "error": "tools.architecture_guard недоступен"}
    try:
        return _run_arch_guard()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"architecture_guard failed: {exc}"}


logger = logging.getLogger(__name__)
