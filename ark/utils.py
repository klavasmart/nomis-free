from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

DIFF_HEADER_RE = re.compile(r"^diff --git a/.+ b/.+", re.MULTILINE)
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@", re.MULTILINE)
ALLOWED_PREFIXES = (
    "diff --git a/",
    "index ",
    "new file mode ",
    "deleted file mode ",
    "--- ",
    "+++ ",
    "@@ ",
    "+",
    "-",
    " ",
)


def strip_code_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        lines = t.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        t = "\n".join(lines).strip()
    return t


def _clean_header(line: str) -> str:
    if line.startswith("index "):
        m = re.match(r"^(index\s+[0-9a-f]+\.\.[0-9a-f]+)", line)
        return m.group(1) if m else "index 0000000..0000000"
    if line.startswith("new file mode "):
        m = re.match(r"^(new file mode\s+\d+)", line)
        return m.group(1) if m else "new file mode 100644"
    if line.startswith("deleted file mode "):
        m = re.match(r"^(deleted file mode\s+\d+)", line)
        return m.group(1) if m else "deleted file mode 100644"
    if line.startswith("--- "):
        if "/dev/null" in line:
            return "--- /dev/null"
        m = re.match(r"^---\s+a/(.+)$", line)
        return f"--- a/{m.group(1)}" if m else "--- /dev/null"
    if line.startswith("+++ "):
        m = re.match(r"^\+\+\+\s+b/(.+)$", line)
        return f"+++ b/{m.group(1)}" if m else "+++ b/UNKNOWN"
    if line.startswith("@@ "):
        m = re.match(r"^(@@\s+-\d+(?:,\d+)?\s+\+\d+(?:,\d+)?\s+@@)", line)
        return m.group(1) if m else line.split("  #")[0].rstrip()
    return line


def _split_files(diff: str) -> list[list[str]]:
    chunks, cur = [], []
    for ln in diff.splitlines():
        if ln.startswith("diff --git a/"):
            if cur:
                chunks.append(cur)
            cur = [ln]
        else:
            if not cur:
                continue
            cur.append(ln)
    if cur:
        chunks.append(cur)
    return chunks


def _normalize_new_file_hunks(chunk: list[str]) -> list[str]:
    is_new = any(ln.startswith("new file mode ") for ln in chunk)
    devnull = any(ln.strip() == "--- /dev/null" for ln in chunk)
    if not (is_new and devnull):
        return chunk
    for i, ln in enumerate(chunk):
        if ln.startswith("@@ "):
            plus = 0
            for l2 in chunk[i + 1 :]:
                if l2.startswith("diff --git a/") or l2.startswith("@@ "):
                    break
                if l2.startswith("+") and not l2.startswith("+++ "):
                    plus += 1
            chunk[i] = f"@@ -0,0 +1,{max(plus, 1)} @@"
            break
    return chunk


def sanitize_diff(text: str) -> str:
    keep = []
    for line in text.splitlines():
        if any(line.startswith(p) for p in ALLOWED_PREFIXES) or line.strip() == "":
            keep.append(line)
    cleaned = [_clean_header(line_item) for line_item in keep]
    chunks = _split_files("\n".join(cleaned))
    chunks = [_normalize_new_file_hunks(ch) for ch in chunks]
    return "\n".join("\n".join(ch) for ch in chunks).strip()


def run(cmd: list[str], cwd: str | None = None, check: bool = True) -> tuple[int, str, str]:
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
    out, err = p.communicate()
    if check and p.returncode != 0:
        raise RuntimeError(
            f"Command failed {cmd}:\nSTDOUT:\n{out}\nSTDERR:\n{err}")
    return p.returncode, out, err


def ensure_git_repo(root: Path) -> None:
    if not (root / ".git").exists():
        run(["git", "init"], cwd=str(root))


def whitelist_paths(patch: str, allow_globs: Iterable[str] | None = None) -> None:
    if not allow_globs:
        return
    import fnmatch

    bad = []
    for line in patch.splitlines():
        if line.startswith("diff --git a/"):
            path = line.split(" b/")[-1]
            if not any(fnmatch.fnmatch(path, g) for g in allow_globs):
                bad.append(path)
    if bad:
        raise ValueError(f"Patch touches disallowed paths: {bad}")


def validate_unified_diff(patch: str, allow_globs: Iterable[str] | None = None) -> None:
    if not DIFF_HEADER_RE.search(patch):
        raise ValueError(
            "Ответ не похож на unified git diff (нет 'diff --git').")
    if not HUNK_RE.search(patch):
        raise ValueError("В diff отсутствуют hunks ('@@ -n,+m @@').")
    whitelist_paths(patch, allow_globs)


def git_apply_check(patch: str, root: Path) -> None:
    p = subprocess.Popen(
        ["git", "apply", "--check", "-"],
        cwd=str(root),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    out, err = p.communicate(input=patch)
    if p.returncode != 0:
        raise RuntimeError(f"git apply --check не прошёл:\n{err}\n---\n{out}")


def git_apply(patch: str, root: Path) -> None:
    p = subprocess.Popen(
        ["git", "apply", "-"],
        cwd=str(root),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    out, err = p.communicate(input=patch)
    if p.returncode != 0:
        raise RuntimeError(f"git apply не прошёл:\n{err}\n---\n{out}")


def run_quality_gate(root: Path) -> None:
    for step in (
        ["Rscript", "tools/quality_gate.R", "styler"],
        ["Rscript", "tools/quality_gate.R", "lintr"],
        ["Rscript", "tools/quality_gate.R", "testthat"],
    ):
        code, out, err = run(step, cwd=str(root), check=False)
        print(out)
        if code != 0:
            raise RuntimeError(
                f"Quality gate failed: {' '.join(step)}\n{out}\n{err}")


def git_commit(root: Path, message: str, author: str | None = None) -> None:
    env = os.environ.copy()
    if author:
        name = author.split(" <")[0]
        email = author.split("<")[-1].rstrip(">")
        env.update(
            {
                "GIT_AUTHOR_NAME": name,
                "GIT_COMMITTER_NAME": name,
                "GIT_AUTHOR_EMAIL": email,
                "GIT_COMMITTER_EMAIL": email,
            }
        )
    run(["git", "add", "-A"], cwd=str(root))
    run(["git", "commit", "-m", message], cwd=str(root))
