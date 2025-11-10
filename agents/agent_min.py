from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from openai import OpenAI

# --- настройки ---
ALLOW_CMDS = {"ls", "cat", "wc", "grep", "rg",
    "find", "git", "python3", "bash", "sh"}
MAX_STEPS = int(os.getenv("AGENT_MAX_STEPS", "16"))

SYS = r"""
Ты — локальный инженер-агент. Отвечай РОВНО ОДНИМ JSON-объектом без пояснений.
Инструменты (ключ "tool"):
- list_dir(path=".", depth=1)
- read_file(path, max_kb=64)
- write_file(path, content, mode="w")
- search_text(pattern, path=".")
- run_cmd(cmd)            # только из белого списка
- git_diff(pathspec="")   # git diff
- apply_patch(patch)      # unified diff
Когда цель достигнута, верни {"final":"краткий вывод"}.
JSON строго валидный (без комментариев // или #, без висячих запятых). Без Markdown и лишних слов.
Разрешены ТОЛЬКО два варианта ответа: {"tool": "...", "args": {...}} ИЛИ {"final": "..."}.
Если не знаешь с чего начать — начни с {"tool":"list_dir","args":{"path":".","depth":1}}.
"""

VALIDATION_PROMPT = (
    "Неверно. Верни РОВНО ОДИН объект JSON без Markdown: "
    "{\"tool\":\"search_text\",\"args\":{\"pattern\":\"(?i)(text/event-stream|"
    "EventSource|SSE)\",\"path\":\".\"}} "
    "или {\"final\":\"...\"}."
)


# --- инструменты ---
def list_dir(path=".", depth=1):
    p = Path(path)
    items = []
    try:
        for ch in sorted(p.iterdir()):
            t = "dir" if ch.is_dir() else "file"
            items.append({"name": ch.name, "type": t})
    except Exception as e:
        return {"error": str(e), "path": str(p)}
    return {"path": str(p), "items": items}


def read_file(path, max_kb=64):
    p = Path(path)
    txt = p.read_text(errors="replace") if p.exists() else ""
    lim = max_kb * 1024
    if len(txt) > lim:
        txt = txt[:lim] + "\n...[truncated]..."
    return {"path": str(p), "content": txt}


def write_file(path, content, mode="w"):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open(mode, encoding="utf-8") as f:
        f.write(content)
    return {"written": str(p), "bytes": len(content.encode("utf-8"))}


def search_text(pattern, path="."):
    try:
        rx = re.compile(pattern)
    except Exception as e:
        return {"error": f"bad_regex: {e}"}
    hits = []
    for fp in Path(path).rglob("*"):
        if fp.is_file():
            try:
                txt = fp.read_text(errors="ignore")
            except Exception:
                continue
            if rx.search(txt):
                hits.append(str(fp))
                if len(hits) >= 200:
                    break
    return {"pattern": pattern, "count": len(hits), "paths": hits}


def run_cmd(cmd):
    if os.getenv("AGENT_ALLOW_ALL") != "1":
        parts = cmd.strip().split()
        if not parts or parts[0] not in ALLOW_CMDS:
            return {"error": f"cmd '{cmd}' запрещена (allow-list)"}
    try:
        cp = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, cwd=str(REPO))
        return {
            "cmd": cmd,
            "code": cp.returncode,
            "stdout": cp.stdout[-8000:],
            "stderr": cp.stderr[-3000:],
        }
    except Exception as e:
        return {"cmd": cmd, "error": str(e)}


def git_diff(pathspec=""):
    cmd = f"git diff -- {pathspec}" if pathspec else "git diff"
    return run_cmd(cmd)


def apply_patch(patch):
    tmp = REPO / ".agent.patch"
    tmp.write_text(patch)
    cp = subprocess.run(
        "patch -p0 < .agent.patch", shell=True, cwd=str(REPO), capture_output=True, text=True
    )
    if cp.returncode != 0:
        cp = subprocess.run(
            "git apply --allow-empty --reject .agent.patch",
            shell=True,
            cwd=str(REPO),
            capture_output=True,
            text=True,
        )
    return {"code": cp.returncode, "stdout": cp.stdout, "stderr": cp.stderr}


# --- helpers ---
def _trim_msgs(msgs, limit_chars=2800):
    sysm = [m for m in msgs if m.get("role") == "system"][:1]
    rest = [m for m in msgs if m.get("role") != "system"]
    acc = 0
    kept = []
    for m in reversed(rest):
        c = len(m.get("content", ""))
        if acc + c > limit_chars and kept:
            break
        kept.append(m)
        acc += c
    kept.reverse()
    return (sysm + kept) if sysm else kept


def _coerce_json(txt: str):
    t = (txt or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t).rstrip("` \n")
        t = re.sub(r"```$", "", t)
    m = re.search(r"(\{.*\}|\[.*\])", t, flags=re.S)
    if m:
        t = m.group(1)
    t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)  # /* ... */
    t = re.sub(r"//.*", "", t)  # // ...
    t = re.sub(r"#.*", "", t)  # # ...
    t = re.sub(r",\s*(?=[}\]])", "", t)  # trailing commas
    try:
        obj = json.loads(t)
    except Exception:
        m2 = re.search(r"\{.*\}", t, flags=re.S)
        if m2:
            obj = json.loads(m2.group(0))
        else:
            return {"final": t}
    if isinstance(obj, dict):
        return obj
    if isinstance(obj, list):
        for it in obj:
            if isinstance(it, dict):
                return it
        return {"final": json.dumps(obj, ensure_ascii=False)}
    if isinstance(obj, str):
        return {"final": obj}
    return {"final": str(obj)}


def _looks_like_validation_babble(text: str) -> bool:
    if not isinstance(text, str):
        return False
    t = text.lower()
    cues = [
        "json-объект",
        "json объект",
        "валид",
        "ключ",
        "значен",
        "заключен",
        "скобк",
        "кавыч",
        "формат",
        "правил",
        "строк",
    ]
    return sum(c in t for c in cues) >= 2


def _sanitize_args(tool: str, a):
    if not isinstance(a, dict):
        return {}
    fixed = {}
    for k, v in a.items():
        nk = str(k)
        nk = re.sub(r"\s+", "", nk)  # убрать пробелы
        nk = nk.rstrip(".,;:")  # path. -> path
        if nk in ("filepath", "file", "filename"):
            nk = "path"
        if nk in ("paths", "dir", "directory"):
            nk = "path"
        if nk in ("regex", "re", "patternregex"):
            nk = "pattern"
        fixed[nk] = v

    def to_int(x, default):
        try:
            return int(x)
        except Exception:
            return default

    if tool == "list_dir":
        fixed.setdefault("path", ".")
        fixed["depth"] = to_int(fixed.get("depth", 1), 1)
    elif tool == "read_file":
        fixed.setdefault("path", fixed.get("file", fixed.get("filepath", "")))
        fixed["max_kb"] = to_int(fixed.get("max_kb", 64), 64)
    elif tool == "write_file":
        fixed.setdefault("mode", "w")
        fixed.setdefault("content", "")
    elif tool == "search_text":
        fixed.setdefault("path", ".")
    elif tool == "run_cmd":
        if isinstance(fixed.get("cmd"), list):
            fixed["cmd"] = " ".join(map(str, fixed["cmd"]))
    elif tool == "git_diff":
        fixed.setdefault("pathspec", "")
    elif tool == "apply_patch":
        if "patch" not in fixed and "diff" in fixed:
            fixed["patch"] = fixed["diff"]
    return fixed


# --- LLM ---
def call_llm(messages: list[dict[str, str]]) -> dict[str, Any]:
    base_url = os.environ.get("LLM_URL") or "http://127.0.0.1:8011/v1"
    model = os.environ.get("AGENT_MODEL") or "deepseek-coder"
    client = OpenAI(base_url=base_url, api_key=os.getenv(
        "OPENAI_API_KEY", "nokey"))
    resp = client.chat.completions.create(
        model=model,
        messages=_trim_msgs(messages),
        temperature=0.1,
        max_tokens=512,
    )
    txt = (resp.choices[0].message.content or "").strip()
    try:
        return _coerce_json(txt)
    except Exception:
        return {"error": "model_non_json", "raw": txt}


# --- основной цикл ---
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("goal")
    ap.add_argument("repo")
    args = ap.parse_args()

    global REPO
    REPO = Path(args.repo).resolve()

    messages = [
        {"role": "system", "content": SYS},
        {"role": "user", "content": f"Цель: {args.goal}\nРабочая папка: {REPO}"},
    ]

    for _ in range(MAX_STEPS):
        raw = call_llm(messages)
        action = (
            raw
            if isinstance(raw, dict)
            else (
                {"final": raw}
                if isinstance(raw, str)
                else {"error": "bad_action_type", "raw_type": type(raw).__name__}
            )
        )

        if "final" in action:
            fin = action["final"]
            if _looks_like_validation_babble(fin):
                messages.append({"role": "user", "content": VALIDATION_PROMPT})
                continue
            print(fin)
            return 0

        if "error" in action and action.get("error") != "model_non_json":
            print(json.dumps(action, ensure_ascii=False, indent=2))
            return 1

        tool = action.get("tool")
        a = action.get("args", {}) or {}
        a = _sanitize_args(tool, a)

        if tool == "list_dir":
            res = list_dir(**a)
        elif tool == "read_file":
            res = read_file(**a)
        elif tool == "write_file":
            res = write_file(**a)
        elif tool == "search_text":
            res = search_text(**a)
        elif tool == "run_cmd":
            res = run_cmd(**a)
        elif tool == "git_diff":
            res = git_diff(**a)
        elif tool == "apply_patch":
            res = apply_patch(**a)
        else:
            res = {"error": f"unknown_tool:{tool}", "got": action}

        messages.append(
            {"role": "assistant", "content": json.dumps(action, ensure_ascii=False)})
        messages.append(
            {
                "role": "user",
                "content": f"Результат инструмента:\n{json.dumps(res, ensure_ascii=False)[:2000]}",
            }
        )
        if tool == "search_text" and isinstance(res, dict) and "count" in res:
            note = (
                "Итого: найдено "
                f"{res.get('count')} совпадений по шаблону {a.get('pattern')}. "
                "Если цель достигнута — верни "
                "{\"final\":\"кратко укажи пути\"} "
                " или скажи, что не найдено."
            )
            messages.append({"role": "user", "content": note})

    print(
        json.dumps(
            {"error": "max_steps", "hint": "уточни цель или подними AGENT_MAX_STEPS"},
            ensure_ascii=False,
        )
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
