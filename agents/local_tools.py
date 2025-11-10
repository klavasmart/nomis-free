from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ToolConfig:
    workdir: Path
    allow_cmds: list[str]
    allow_all: bool
    allow_delete: bool
    cmd_timeout: int
    env_allow: list[str]
    git_author: tuple[str, str]


def _inside(cfg: ToolConfig, path: Path) -> bool:
    return str(path.resolve()).startswith(str(cfg.workdir.resolve()))


def _ok_cmd(cmd: str, cfg: ToolConfig) -> bool:
    if cfg.allow_all:
        return True
    head = shlex.split(cmd or "")[:1]
    if not head:
        return False
    base = os.path.basename(head[0])
    return base in cfg.allow_cmds


def list_dir(cfg: ToolConfig, path: str = ".", depth: int = 2) -> str:
    p = cfg.workdir / path
    if not _inside(cfg, p):
        return "ERR: path outside workspace"
    lines = []
    for root, dirs, files in os.walk(p):
        rel = os.path.relpath(root, cfg.workdir)
        indent = "  " * rel.count(os.sep)
        lines.append(f"{rel}/")
        for d in sorted(dirs)[:300]:
            lines.append(f"{indent}  {d}/")
        for f in sorted(files)[:600]:
            lines.append(f"{indent}  {f}")
        if rel.count(os.sep) >= depth:
            break
    return "\n".join(lines[:4000]) or "EMPTY"


def read_file(cfg: ToolConfig, path: str, max_kb: int = 256) -> str:
    p = cfg.workdir / path
    if not _inside(cfg, p):
        return "ERR: path outside workspace"
    if not p.exists():
        return "ERR: not found"
    data = p.read_text(encoding="utf-8", errors="ignore")
    return data if len(data) <= max_kb * 1024 else data[: max_kb * 1024] + "\n…[truncated]"


def write_file(cfg: ToolConfig, path: str, content: str, mode: str = "w") -> str:
    p = cfg.workdir / path
    if not _inside(cfg, p):
        return "ERR: path outside workspace"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open(mode, encoding="utf-8") as f:
        f.write(content)
    return f"OK: wrote {path} ({len(content)} bytes, mode={mode})"


def move_file(cfg: ToolConfig, src: str, dst: str) -> str:
    s = cfg.workdir / src
    d = cfg.workdir / dst
    if not (_inside(cfg, s) and _inside(cfg, d)):
        return "ERR: path outside workspace"
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(s, d)
    return f"OK: moved {src} -> {dst}"


def copy_file(cfg: ToolConfig, src: str, dst: str) -> str:
    s = cfg.workdir / src
    d = cfg.workdir / dst
    if not (_inside(cfg, s) and _inside(cfg, d)):
        return "ERR: path outside workspace"
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(s, d)
    return f"OK: copied {src} -> {dst}"


def delete_file(cfg: ToolConfig, path: str) -> str:
    if not cfg.allow_delete:
        return "ERR: delete disabled"
    p = cfg.workdir / path
    if not _inside(cfg, p):
        return "ERR: path outside workspace"
    if p.is_dir():
        shutil.rmtree(p)
        return f"OK: rmdir {path}"
    if p.exists():
        p.unlink()
        return f"OK: rm {path}"
    return "ERR: not found"


def search_text(cfg: ToolConfig, pattern: str, path: str = ".") -> str:
    try:
        rx = re.compile(pattern, re.I | re.M)
    except re.error as e:
        return f"ERR: bad regex: {e}"
    root = cfg.workdir / path
    out = []
    for fp in root.rglob("*"):
        if fp.is_file() and fp.stat().st_size < 4_000_000:
            try:
                s = fp.read_text(encoding="utf-8", errors="ignore")
                for m in rx.finditer(s):
                    line = s[: m.start()].count("\n") + 1
                    out.append(f"{fp.as_posix()}:{line}:{m.group(0)[:160]}")
            except Exception:
                pass
        if len(out) > 1000:
            break
    return "\n".join(out)[:8000] or "EMPTY"


def search_replace(cfg: ToolConfig, pattern: str, repl: str, path: str = ".") -> str:
    try:
        rx = re.compile(pattern, re.M)
    except re.error as e:
        return f"ERR: bad regex: {e}"
    root = cfg.workdir / path
    changed = 0
    for fp in root.rglob("*"):
        if fp.is_file() and fp.suffix in {
            ".py",
            ".md",
            ".txt",
            ".yaml",
            ".yml",
            ".json",
            ".ini",
            ".sh",
        }:
            s = fp.read_text(encoding="utf-8", errors="ignore")
            ns, n = rx.subn(repl, s)
            if n:
                fp.write_text(ns, encoding="utf-8")
                changed += 1
            if changed >= 400:
                break
    return f"OK: files_changed={changed}"


def run_cmd(cfg: ToolConfig, cmd: str) -> str:
    if not _ok_cmd(cmd, cfg):
        return "ERR: command not allowed"
    {k: v for k, v in os.environ.items() if (
        k in cfg.env_allow or k.startswith("PYTHON"))}
    try:
        p = subprocess.run(
            cmd,
            cwd=cfg.workdir,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=cfg.cmd_timeout,
            encoding="utf-8",
            errors="ignore",
        )
        return f"$ {cmd}\n{p.stdout[:12000]}"
    except subprocess.TimeoutExpired:
        return f"ERR: timeout after {cfg.cmd_timeout}s"


def format_black(cfg: ToolConfig, path: str = ".") -> str:
    return run_cmd(cfg, f"black -q {shlex.quote(path)}")


def lint_ruff(cfg: ToolConfig, path: str = ".") -> str:
    return run_cmd(cfg, f"ruff check {shlex.quote(path)}")


def run_pytest(cfg: ToolConfig, args: str = "-q") -> str:
    return run_cmd(cfg, f"pytest {args}")


def git_status(cfg: ToolConfig) -> str:
    return run_cmd(cfg, "git status -s")


def git_branch(cfg: ToolConfig, name: str) -> str:
    return run_cmd(cfg, f"git checkout -B {shlex.quote(name)}")


def git_add(cfg: ToolConfig, pathspec: str = ".") -> str:
    return run_cmd(cfg, f"git add {pathspec}")


def git_commit(cfg: ToolConfig, message: str) -> str:
    name, email = cfg.git_author
    quoted_message = shlex.quote(message)
    commit_cmd = (
        f'git -c user.name="{name}" -c user.email="{email}" commit -m {quoted_message} || true'
    )
    return run_cmd(cfg, commit_cmd)


def git_diff(cfg: ToolConfig, pathspec: str = "") -> str:
    cmd = "git diff --unified=1"
    if pathspec:
        cmd += " -- " + shlex.quote(pathspec)
    return run_cmd(cfg, cmd)


def apply_patch(cfg: ToolConfig, patch_text: str) -> str:
    tmp = cfg.workdir / ".lcx.patch"
    tmp.write_text(patch_text, encoding="utf-8")
    r = run_cmd(cfg, f"git apply --index {tmp.name}")
    return r + ("\nNOTE: ensure unified diff paths are correct.")


def pr_template(cfg: ToolConfig, title: str, body: str) -> str:
    p = cfg.workdir / "snapshots/local-codex/PR_TEMPLATE.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
    return f"OK: wrote {p}"


def refactor_py_symbol(cfg: ToolConfig, old: str, new: str, path: str = ".") -> str:
    # простая безопасная замена имён в python-идентификаторах
    import io
    import tokenize

    root = cfg.workdir / path
    changed = 0
    for fp in root.rglob("*.py"):
        s = fp.read_text(encoding="utf-8", errors="ignore")
        out = []
        g = tokenize.generate_tokens(io.StringIO(s).readline)
        for tok_type, tok_str, a, b, line in g:
            if tok_type == tokenize.NAME and tok_str == old:
                tok_str = new
            out.append((tok_type, tok_str))
        ns = tokenize.untokenize(out)
        if ns != s:
            fp.write_text(ns, encoding="utf-8")
            changed += 1
    return f"OK: python_files_changed={changed}"
