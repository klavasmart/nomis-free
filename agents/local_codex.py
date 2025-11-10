from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import yaml
from openai import OpenAI

from agents.local_tools import (
    ToolConfig,
    apply_patch,
    copy_file,
    delete_file,
    format_black,
    git_add,
    git_branch,
    git_commit,
    git_diff,
    git_status,
    lint_ruff,
    list_dir,
    move_file,
    pr_template,
    read_file,
    refactor_py_symbol,
    run_cmd,
    run_pytest,
    search_replace,
    search_text,
    write_file,
)

TOOLS = {
    "list_dir": {"args": {"path": "str", ".": ".", "depth": "int:2"}},
    "read_file": {"args": {"path": "str", "max_kb": "int:256"}},
    "write_file": {"args": {"path": "str", "content": "str", "mode": "str:w"}},
    "move_file": {"args": {"src": "str", "dst": "str"}},
    "copy_file": {"args": {"src": "str", "dst": "str"}},
    "delete_file": {"args": {"path": "str"}},
    "search_text": {"args": {"pattern": "str", "path": "str:."}},
    "search_replace": {"args": {"pattern": "str", "repl": "str", "path": "str:."}},
    "run_cmd": {"args": {"cmd": "str"}},
    "format_black": {"args": {"path": "str:."}},
    "lint_ruff": {"args": {"path": "str:."}},
    "run_pytest": {"args": {"args": "str:-q"}},
    "git_status": {},
    "git_branch": {"args": {"name": "str"}},
    "git_add": {"args": {"pathspec": "str:."}},
    "git_commit": {"args": {"message": "str"}},
    "git_diff": {"args": {"pathspec": "str:"}},
    "apply_patch": {"args": {"patch_text": "str"}},
    "pr_template": {"args": {"title": "str", "body": "str"}},
    "refactor_py_symbol": {"args": {"old": "str", "new": "str", "path": "str:."}},
}

SYS_PROMPT = (
    """Ты — LocalCodex Pro: локальный инженер-агент уровня ChatGPT Codex.
Доступ: весь рабочий каталог (и только он). Выполняй рефакторинг, тесты и git-операции.
ИНСТРУМЕНТЫ (JSON):
"""
    + json.dumps(TOOLS, ensure_ascii=False, indent=2)
    + """
ПРОТОКОЛ: отвечай СТРОГО одним JSON-объектом без пояснений. Примеры:
{"tool":"list_dir","args":{"path":"interfaces","depth":1}}
{"tool":"read_file","args":{"path":"interfaces/nomis_service.py"}}
{"tool":"apply_patch","args":{"patch_text":"<unified diff>"}}
{"tool":"git_branch","args":{"name":"feat/sse-heartbeat"}}
{"tool":"git_add","args":{"pathspec":"."}}
{"tool":"git_commit","args":{"message":"feat(sse): heartbeat + flush"}}
Финал:
{"final":"Краткий отчёт: что сделано, где смотреть diff, TODO."}

СТРАТЕГИЯ:
1) Сделай обзор дерева и точечно прочитай файлы.
2) Сформируй патч (минимальный, атомарный), примени его.
3) Прогони ruff/black/pytest по необходимости.
4) Сформируй git-ветку и коммит.
5) Сгенерируй PR шаблон с описанием.
"""
)


def _json_from_text(s: str) -> dict[str, Any] | None:
    try:
        start = s.find("{")
        end = s.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        return json.loads(s[start : end + 1])
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--goal", required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--config", default="config/local_codex.yaml")
    args = ap.parse_args()

    # конфиг с ${ENV} подстановкой
    raw = Path(args.config).read_text(encoding="utf-8")

    def subst(m):
        key, d = m.group(1), (m.group(2) or "")
        return os.getenv(key, d)

    raw = re.sub(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}", subst, raw)
    cfg = yaml.safe_load(raw)

    workdir = Path(args.repo).resolve()
    tools_cfg = ToolConfig(
        workdir=workdir,
        allow_cmds=cfg["allow_cmds"],
        allow_all=str(cfg.get("allow_all_cmds", "0")) == "1",
        allow_delete=str(cfg.get("allow_delete", "0")) == "1",
        cmd_timeout=int(cfg["timeouts"]["cmd_seconds"]),
        env_allow=list(cfg.get("env_allowlist", [])),
        git_author=(cfg["git"]["author_name"], cfg["git"]["author_email"]),
    )

    client = OpenAI(base_url=cfg["base_url"],
                    api_key=os.getenv("OPENAI_API_KEY", "nokey"))
    model = cfg["model"]

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYS_PROMPT},
        {
            "role": "user",
            "content": (
                f"Проект: {workdir}\n"
                f"Цель: {args.goal}\n"
                "Начни с list_dir по ключевым каталогам."
            ),
        },
    ]

    snapdir = Path("snapshots/local-codex") / time.strftime("%Y%m%d-%H%M%S")
    snapdir.mkdir(parents=True, exist_ok=True)
    logf = (snapdir / "transcript.jsonl").open("w", encoding="utf-8")

    step_limit = int(cfg["timeouts"]["steps"])
    for step in range(1, step_limit + 1):
        resp = client.chat.completions.create(
            model=model,
            temperature=cfg["temperature"],
            messages=messages,
            max_tokens=cfg["max_tokens"],
        )
        out = resp.choices[0].message.content or ""
        logf.write(json.dumps(
            {"role": "assistant", "content": out}, ensure_ascii=False) + "\n")
        logf.flush()

        data = _json_from_text(out)
        if not data:
            messages.append(
                {"role": "user", "content": "Ответ не JSON. Повтори в формате протокола."}
            )
            continue

        if "final" in data:
            (snapdir / "final.txt").write_text(data["final"], encoding="utf-8")
            print(data["final"])
            break

        tool = data.get("tool")
        argsd = data.get("args") or {}
        try:
            if tool == "list_dir":
                result = list_dir(tools_cfg, **argsd)
            elif tool == "read_file":
                result = read_file(tools_cfg, **argsd)
            elif tool == "write_file":
                result = write_file(tools_cfg, **argsd)
            elif tool == "move_file":
                result = move_file(tools_cfg, **argsd)
            elif tool == "copy_file":
                result = copy_file(tools_cfg, **argsd)
            elif tool == "delete_file":
                result = delete_file(tools_cfg, **argsd)
            elif tool == "search_text":
                result = search_text(tools_cfg, **argsd)
            elif tool == "search_replace":
                result = search_replace(tools_cfg, **argsd)
            elif tool == "run_cmd":
                result = run_cmd(tools_cfg, **argsd)
            elif tool == "format_black":
                result = format_black(tools_cfg, **argsd)
            elif tool == "lint_ruff":
                result = lint_ruff(tools_cfg, **argsd)
            elif tool == "run_pytest":
                result = run_pytest(tools_cfg, **argsd)
            elif tool == "git_status":
                result = git_status(tools_cfg)
            elif tool == "git_branch":
                result = git_branch(tools_cfg, **argsd)
            elif tool == "git_add":
                result = git_add(tools_cfg, **argsd)
            elif tool == "git_commit":
                result = git_commit(tools_cfg, **argsd)
            elif tool == "git_diff":
                result = git_diff(tools_cfg, **argsd)
            elif tool == "apply_patch":
                result = apply_patch(tools_cfg, **argsd)
            elif tool == "pr_template":
                result = pr_template(tools_cfg, **argsd)
            elif tool == "refactor_py_symbol":
                result = refactor_py_symbol(tools_cfg, **argsd)
            else:
                result = f"ERR: unknown tool {tool}"
        except Exception as e:
            result = f"ERR: {type(e).__name__}: {e}"

        messages.append(
            {"role": "user", "content": f"RESULT[{tool}]:\n{result[:12000]}"})
        logf.write(
            json.dumps({"role": "tool", "name": tool,
                       "result": result}, ensure_ascii=False) + "\n"
        )
        logf.flush()
    else:
        print("Незавершено: достигнут лимит шагов.")
    logf.close()
