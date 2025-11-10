#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = ROOT / "storage" / "entries.jsonl"
STATE = ROOT / "memory" / "soul_state.json"
SELF_BIO = ROOT / "memory" / "self_bio.md"
PROFILE = ROOT / "memory" / "user_profiles" / "default.md"


def _is_fallback_text(text: str | None, meta: dict | None = None) -> bool:
    if meta and meta.get("fallback") is True:
        return True
    if not text:
        return False
    x = str(text)
    t = x.lower()
    if "fallback-outline" in t or "[fallback]" in t:
        return True
    flag = ("fallback" in t) or ("outline" in t) or ("🛠" in x)
    sections = sum(1 for k in ("goal:", "context:",
                   "steps:", "risks:") if k in t)
    return flag and sections >= 2


def _parse_jsonl_line(line: str) -> dict | None:
    try:
        return json.loads(line)
    except Exception:
        return None


def _now_iso():
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%SZ")


def _extract_keyphrases(text: str) -> list[str]:
    # очень простая эвристика без внешних либ
    words = re.findall(r"[A-Za-zА-Яа-я0-9_-]{4,}", text)
    # частоты, топ-10
    freq = {}
    for w in words:
        w = w.lower()
        if w in {"пожалуйста", "спасибо", "который", "которые", "http", "https"}:
            continue
        freq[w] = freq.get(w, 0) + 1
    return [w for w, _ in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]


def main():
    SELF_BIO.parent.mkdir(parents=True, exist_ok=True)
    if not SELF_BIO.exists():
        SELF_BIO.write_text("# Nomis — self_bio\n\n", encoding="utf-8")
    state = {"offset": 0}
    if STATE.exists():
        try:
            state.update(json.loads(STATE.read_text(encoding="utf-8")))
        except Exception:
            pass

    last_size = 0
    while True:
        try:
            if not ENTRIES.exists():
                time.sleep(2)
                continue
            size = ENTRIES.stat().st_size
            if size == last_size:
                time.sleep(1)
                continue
            last_size = size

            with ENTRIES.open("r", encoding="utf-8") as fp:
                fp.seek(state.get("offset", 0))
                new_lines = fp.readlines()
                state["offset"] = fp.tell()

            updates = []
            for ln in new_lines:
                rec = _parse_jsonl_line(ln)
                if not rec:
                    continue
                role = (rec.get("type") or rec.get("role") or "").lower()
                text = (rec.get("content") or rec.get("text") or "").strip()
                meta = rec.get("metadata") or rec.get("meta") or {}
                if role not in ("user", "assistant"):
                    continue
                if _is_fallback_text(text, meta):
                    continue
                if role == "user" and text:
                    keys = _extract_keyphrases(text)
                    session = meta.get("session_id") or "unknown"
                    updates.append((role, text, keys, session))

            if updates:
                with SELF_BIO.open("a", encoding="utf-8") as out:
                    for role, text, keys, sess in updates:
                        out.write(f"## {_now_iso()}\n")
                        out.write(f"- Сессия: {sess}\n")
                        out.write(f"- Роль: {role}\n")
                        if keys:
                            out.write(f"- Ключевые темы: {', '.join(keys)}\n")
                        out.write(
                            f"- Фраза дня: {text[:240].replace(chr(10), ' ')}\n\n")

            STATE.write_text(json.dumps(
                state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            # не падаем — просто лог и дальше
            (ROOT / "logs" / "soul_worker.err.log").parent.mkdir(parents=True, exist_ok=True)
            with (ROOT / "logs" / "soul_worker.err.log").open("a", encoding="utf-8") as err:
                err.write(f"[{_now_iso()}] {e}\n")
            time.sleep(2)


if __name__ == "__main__":
    main()
