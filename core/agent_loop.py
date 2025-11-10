from __future__ import annotations

import json
import os
import re
import time
import uuid
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from core import agent_tools as tools
from core import code_memory as code_mem
from core.model_adapter import ModelAdapter
from memory import ark_memory

CODER_URL = os.getenv("CODER_URL", "http://127.0.0.1:8011/v1").rstrip("/")
CODER_MODEL = os.getenv("CODER_MODEL", "coder")
MAX_STEPS = int(os.getenv("ARK_MAX_STEPS", os.getenv("AGENT_MAX_STEPS", "8")))
RECALL_TOPK = int(os.getenv("ARK_MEMORY_TOPK", "4"))
PLAN_TIMEOUT_TOKENS = int(os.getenv("ARK_PLAN_MAX_TOKENS", "512"))
SYSTEM_PROMPT = (
    "Ты Арк — код-архитектор Nomis. Ты анализируешь репозиторий, строишь план действий, "
    "используешь доступные инструменты и оставляешь короткий отчёт о результате. "
    "Держись профессионального тона и помни о границах файловой песочницы. "
    "При изменениях архитектуры, скриптов или сервисов — запускай arch_guard до финального шага."
)
PLAN_INSTRUCTIONS = (
    "Сформируй план в JSON-формате с ключами: "
    "plan (краткое описание стратегии), ops (массив шагов) и final (итог). "
    "Каждый шаг — объект с ключем tool и аргументами для этого инструмента. "
    "Доступные инструменты: fs_ls, fs_glob, fs_grep, fs_read, fs_write, sh_run, py_run, "
    "pytest_run, arch_guard, mem_code_add, mem_code_recent, mem_code_search, ark_memory_recall. "
    "Не превышай {max_steps} шагов. Если план не нужен, верни пустой массив ops. "
    "Если затронуты core/interfaces/memory/scripts/bin/cli — включи шаг arch_guard "
    "и проанализируй вывод."
)
JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)
JOURNAL_PATH = Path("storage/agent_events.jsonl")


def _journal(kind: str, payload: dict[str, Any]) -> None:
    try:
        JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(
            {
                "ts": int(time.time()),
                "id": str(uuid.uuid4()),
                "kind": kind,
                "payload": payload,
            },
            ensure_ascii=False,
        )
        with JOURNAL_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def _extract_json_block(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = JSON_BLOCK_RE.search(text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            return None
    return None


def _format_memory_hits(hits: Iterable[dict[str, Any]]) -> str:
    lines: list[str] = []
    for item in hits:
        ts = item.get("ts", 0)
        plan = item.get("plan", {}) or {}
        summary = plan.get("plan") or item.get("final") or ""
        lines.append(f"- {ts}: {summary}")
    return "\n".join(lines)


def _ark_memory_context(prompt: str) -> tuple[str, list[dict[str, Any]]]:
    hits = ark_memory.recall(prompt, RECALL_TOPK).get("hits") or []
    if not hits:
        recent = ark_memory.recent(1).get("items") or []
        hits = recent
    return _format_memory_hits(hits), hits


def _available_tools() -> dict[str, Any]:
    def _ark_recall_tool(
        q: str | None = None,
        query: str | None = None,
        k: int | None = None,
        topk: int | None = None,
        **_: Any,
    ) -> dict[str, Any]:
        return ark_memory.recall(q or query or "", k or topk)

    return {
        "fs_ls": tools.fs_ls,
        "fs_glob": tools.fs_glob,
        "fs_grep": tools.fs_grep,
        "fs_read": tools.fs_read,
        "fs_write": tools.fs_write,
        "sh_run": tools.sh_run,
        "py_run": tools.py_run,
        "pytest_run": tools.pytest_run,
        "arch_guard": tools.arch_guard,
        "mem_code_add": code_mem.mem_code_add,
        "mem_code_recent": code_mem.mem_code_recent,
        "mem_code_search": code_mem.mem_code_search,
        "ark_memory_recall": _ark_recall_tool,
    }


TOOLS = _available_tools()


class ArkAgent:
    def __init__(self) -> None:
        self.adapter = ModelAdapter(llm_url=CODER_URL, model=CODER_MODEL)

    def _build_messages(self, prompt: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        memory_block, raw_hits = _ark_memory_context(prompt)
        instructions = PLAN_INSTRUCTIONS.format(max_steps=MAX_STEPS)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": instructions},
        ]
        if memory_block:
            messages.append(
                {
                    "role": "system",
                    "content": "Память предыдущих сессий:\n" + memory_block,
                }
            )
        user_payload = (
            f"Задача:\n{prompt.strip()}\n\nОтветь ТОЛЬКО JSON-объектом без лишнего текста."
        )
        messages.append({"role": "user", "content": user_payload})
        return messages, raw_hits

    def _draft_plan(self, prompt: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        messages, hits = self._build_messages(prompt)
        try:
            response_text = self.adapter.chat(
                messages,
                max_tokens=PLAN_TIMEOUT_TOKENS,
                temperature=0.2,
            )
        except Exception as exc:  # noqa: BLE001
            _journal("ark_plan_error", {"prompt": prompt, "error": str(exc)})
            return None, hits
        plan = _extract_json_block(response_text)
        return plan, hits

    def _execute_ops(self, ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
        steps: list[dict[str, Any]] = []
        for idx, op in enumerate(ops or []):
            if idx >= MAX_STEPS:
                steps.append(
                    {
                        "tool": "noop",
                        "result": {"error": "max steps reached"},
                    }
                )
                break
            tool_name = op.get("tool")
            fn = TOOLS.get(tool_name or "")
            if not fn:
                res = {"error": f"unknown tool: {tool_name}"}
            else:
                kwargs = {k: v for k, v in op.items() if k != "tool"}
                if "path" in kwargs and "rel" not in kwargs:
                    kwargs["rel"] = kwargs.pop("path")
                try:
                    res = fn(**kwargs)
                except Exception as exc:  # noqa: BLE001
                    res = {"error": f"{tool_name} failed: {exc}"}
            steps.append({"tool": tool_name, "result": res})
        return steps

    def run(self, prompt: str) -> dict[str, Any]:
        prompt_text = str(prompt or "").strip()
        plan, memory_hits = self._draft_plan(prompt_text)
        if not plan:
            plan = self._fallback_plan(prompt_text)
        ops = plan.get("ops") if isinstance(plan, dict) else []
        steps = self._execute_ops(ops if isinstance(ops, list) else [])
        final_text = plan.get("final") if isinstance(plan, dict) else None
        if not isinstance(final_text, str) or not final_text.strip():
            final_text = plan.get("plan") if isinstance(plan, dict) else None
        if not isinstance(final_text, str) or not final_text.strip():
            final_text = "Завершено без формального отчёта."

        tags = plan.get("tags") if isinstance(plan, dict) else None
        if tags and not isinstance(tags, list):
            tags = [str(tags)]

        session_log = {
            "prompt": prompt_text,
            "plan": plan,
            "steps": steps,
            "final": final_text,
            "memory_hits": memory_hits,
        }
        _journal("ark_session", session_log)
        ark_memory.record_session(
            prompt_text, plan, steps, final_text, tags=tags)

        return {"ok": True, "final": final_text, "plan": plan, "steps": steps}

    def run_stream(self, prompt: str) -> Iterator[tuple[str, dict[str, Any]]]:
        result = self.run(prompt)
        yield ("start", {})
        for step in result.get("steps", []):
            yield ("step", step)
        yield ("final", {"final": result.get("final")})
        yield ("done", {"ok": True})

    @staticmethod
    def _fallback_plan(prompt: str) -> dict[str, Any]:
        prompt_lower = prompt.lower()
        ops: list[dict[str, Any]] = []
        if "архитектур" in prompt_lower:
            ops.append({"tool": "fs_read", "path": "docs/ARCHITECTURE.md"})
        else:
            ops.append({"tool": "fs_ls", "path": "."})
        return {
            "plan": "Локальный fallback план",
            "ops": ops,
            "final": "Выполнен упрощённый план без LLM.",
        }


def run_agent(text: str) -> dict[str, Any]:
    agent = ArkAgent()
    return agent.run(text)


def run_agent_stream(text: str) -> Iterator[tuple[str, dict[str, Any]]]:
    agent = ArkAgent()
    yield from agent.run_stream(text)
