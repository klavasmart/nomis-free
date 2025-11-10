#!/usr/bin/env python3
import json
import os
import re
import sys

import requests

API = "http://127.0.0.1:8090"
Q = " ".join(
    sys.argv[1:]) or "Собери архитектуру Nomis с пайплайном RAG и метриками"
TIMEOUT = int(os.getenv("NOMIS_ASK_TIMEOUT", "300"))

# --- санитайзеры ---
ban_words = re.compile(r"\b(blockchain|crypto|dapp|токеномик)\b", re.I)


def clean_text(t: str) -> str:
    t = t.replace("\r", "").strip()
    t = ban_words.sub("[filtered]", t)
    return t


def is_noise(t: str) -> bool:
    s = t.strip().lower()
    if not s:
        return True
    if s in {"ok", "engine", "hits", "data", "start", "[done]"}:
        return True
    # выкидываем очень короткие куски и чистую пунктуацию
    if len(s) < 15:
        return True
    # нужен хоть какой-то «текст» (буквы)
    if not re.search(r"[a-zA-Zа-яА-Я]", s):
        return True
    return False


def search(q: str, k: int = 6):
    try:
        r = requests.get(f"{API}/memory/search",
                         params={"q": q, "k": k}, timeout=20)
        r.raise_for_status()
        return r.json().get("hits", [])
    except Exception:
        return []


def hit_text(h):
    if isinstance(h, dict):
        return (h.get("text") or h.get("snippet") or "")[:1200]
    if isinstance(h, str):
        return h[:1200]
    return ""


def slice_ctx(items, limit=600, max_items=5):
    out = []
    for h in items:
        t = clean_text(hit_text(h))[:limit]
        if not t or is_noise(t):
            continue
        if t not in out:
            out.append(t)
        if len(out) >= max_items:
            break
    return out


# --- собираем компактный контекст ---
primers = search("НЕ блокчейн оффлайн-экосистема RAG", k=3)
hits = search(Q + " Nomis архитектура RAG метрики", k=6)

ctx_chunks = slice_ctx(primers, 700, 2) + slice_ctx(hits, 500, 3)
ctx = "\n\n".join(ctx_chunks)

user_task = (
    "Контекст (обязателен, не игнорируй):\n"
    + (
        ctx
        or "Nomis — локальная оффлайн-экосистема ассистента (НЕ блокчейн/НЕ крипта/НЕ dApp). RAG=Retrieval-Augmented Generation."
    )
    + "\n\nЗадача: На русском, кратко и структурно. Сформируй архитектуру Nomis (UI→nomis-web→планировщик→память/RAG→LLM→рефлексия→память), "
    "опиши этапы RAG (индексация→поиск→ранжирование→сборка промпта→генерация→постпроцессинг) и перечисли метрики "
    "(SLO/SLA, latency p95/p99, MTTR/MTBF, error-rate, RPS/QPS, retrieval hit-rate, index freshness, hallucination-rate, cost/1k токенов). "
    "Не упоминай блокчейн/крипту/dApp.\n\nВопрос: " + Q
)
payload = {"text": user_task}


def extract_text(js):
    if isinstance(js, dict):
        if isinstance(js.get("text"), str):
            return js["text"]
        if isinstance(js.get("answer"), str):
            return js["answer"]
        ch = js.get("choices")
        if isinstance(ch, list) and ch and isinstance(ch[0], dict):
            msg = ch[0].get("message")
            if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                return msg["content"]
    return None


def ask_sync():
    try:
        r = requests.post(f"{API}/process", json=payload, timeout=TIMEOUT)
        r.raise_for_status()
        js = r.json()
        txt = extract_text(js)
        print(txt if txt else json.dumps(js, ensure_ascii=False, indent=2))
        return True
    except requests.exceptions.ReadTimeout:
        return False
    except Exception:
        return False


def ask_sse():
    headers = {"Accept": "text/event-stream",
        "Content-Type": "application/json"}
    with requests.post(
        f"{API}/process/sse",
        headers=headers,
        data=json.dumps(payload),
        stream=True,
        timeout=TIMEOUT,
    ) as r:
        r.raise_for_status()
        out = []
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue
            data = line[6:]
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                tok = obj.get("token")
                if isinstance(tok, str):
                    # пропускаем служебное "start"
                    if tok.strip().lower() == "start":
                        continue
                    out.append(tok)
                elif isinstance(obj.get("text"), str):
                    out.append(obj["text"])
        print("".join(out).replace("\\n", "\n"))


# пробуем sync, если долго/пусто — стримим
if not ask_sync():
    ask_sse()
