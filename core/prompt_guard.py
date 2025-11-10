from __future__ import annotations

import os
import re
import sqlite3
from typing import Any

DB_PATH = os.getenv("NOMIS_DB", "memory/retrieval.sqlite")

SYSTEM_PROMPT = (
    "Всегда отвечай на русском. Ты — Nomis, локальная оффлайн-экосистема персонального ассистента. "
    "Nomis не связан с блокчейном, криптой и dApp. "
    "RAG = Retrieval-Augmented Generation. Отвечай кратко и структурно."
)

_NO_CRYPTO = "Не упоминай блокчейн/крипту/dApp без явного запроса."


def _safe_conn():
    try:
        return sqlite3.connect(DB_PATH)
    except Exception:
        return None


def load_authority_primers(limit: int = 2) -> list[str]:
    """Берём 1–2 праймера с authority:true из локальной SQLite."""
    con = _safe_conn()
    if not con:
        return []
    try:
        cur = con.cursor()
        # meta хранится как TEXT(JSON); фильтруем по подстроке
        cur.execute(
            """SELECT text FROM entries
               WHERE meta LIKE '%"authority": true%' OR meta LIKE '%"authority":true%'
               ORDER BY ts DESC LIMIT ?""",
            (limit,),
        )
        rows = cur.fetchall()
        return [r[0] for r in rows if isinstance(r[0], str) and r[0].strip()]
    except Exception:
        return []
    finally:
        try:
            con.close()
        except:
            pass


def ensure_gen_meta(meta: dict[str, Any] | None) -> dict[str, Any]:
    meta = dict(meta or {})
    meta.setdefault("temperature", 0.1)
    meta.setdefault("top_p", 0.9)
    meta.setdefault("max_tokens", 700)
    return meta


def build_augmented_text(user_text: str) -> str:
    primers = load_authority_primers(limit=2)
    primer_block = ("\n\n".join(primers)).strip()
    parts = [
        "СИСТЕМНЫЕ ПРАВИЛА:",
        SYSTEM_PROMPT,
    ]
    if primer_block:
        parts += ["\nПРАЙМЕР:", primer_block]
    parts += ["\nТРЕБОВАНИЯ:", _NO_CRYPTO,
        "\nЗАДАЧА:", (user_text or "").strip()]
    # разделяем двойными переводами строк, убираем лишние пробелы
    text = "\n".join(parts)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def _extract_text(obj: Any) -> str | None:
    """Достаём текст из разных форматов ответов."""
    if not isinstance(obj, dict):
        return None
    if isinstance(obj.get("text"), str):
        return obj["text"]
    if isinstance(obj.get("answer"), str):
        return obj["answer"]
    ch = obj.get("choices")
    if isinstance(ch, list) and ch and isinstance(ch[0], dict):
        msg = ch[0].get("message")
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            return msg["content"]
    return None


def normalize_response(raw: dict[str, Any], fallback_route: str | None = None) -> dict[str, Any]:
    """Единый ответ /process с совместимостью."""
    text = _extract_text(raw) or ""
    route = raw.get("route") or fallback_route or "heavy"
    ok = bool(raw.get("ok", True))
    res = {
        "ok": ok,
        "route": route,
        "text": text,
        "answer": text,  # совместимость со старыми клиентами
    }
    # перенесём полезные поля, если они есть
    for k in ("request_id", "session_id", "idempotent"):
        if k in raw:
            res[k] = raw[k]
    return res
