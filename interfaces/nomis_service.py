from __future__ import annotations

import json
import mimetypes
import os
import re
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs

import requests

# --- Базовые пути/настройки ---
ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
STORE_DIR = ROOT / "storage"
UPLOAD_DIR = STORE_DIR / "uploads"
LOG_FILE = STORE_DIR / "entries.jsonl"

LLM_URL = os.getenv("LLM_URL", "http://127.0.0.1:8088/v1").rstrip("/")
MODEL = os.getenv("NOMIS_MODEL", "nomis")
CONNECT_TO = int(os.getenv("NOMIS_CONNECT_TIMEOUT", "5"))
READ_TO = int(os.getenv("NOMIS_READ_TIMEOUT", "15"))

for d in (STORE_DIR, UPLOAD_DIR):
    d.mkdir(parents=True, exist_ok=True)
if not LOG_FILE.exists():
    LOG_FILE.write_text("", encoding="utf-8")

METRICS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


# ---------- утилиты ----------
def _now_ts() -> int:
    return int(time.time())


def _json(obj: dict, status: int = 200, extra_headers: dict | None = None):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    headers = [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    if extra_headers:
        for k, v in extra_headers.items():
            headers.append((k.encode("ascii"), v.encode("utf-8")))
    return status, headers, body


def _text(text: str, status: int = 200, content_type="text/plain; charset=utf-8"):
    body = text.encode("utf-8")
    headers = [
        (b"content-type", content_type.encode("ascii")),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    return status, headers, body


def _file_bytes(p: Path):
    data = p.read_bytes()
    ct = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    headers = [
        (b"content-type", ct.encode("ascii")),
        (b"content-length", str(len(data)).encode("ascii")),
        (b"cache-control", b"no-cache"),
    ]
    return 200, headers, data


def _append_log(event: dict):
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _encode_sse(event: str, data: dict | str):
    if isinstance(data, (dict, list)):
        payload = json.dumps(data, ensure_ascii=False)
    else:
        payload = str(data)
    out = f"event: {event}\n"
    for line in payload.splitlines() or [""]:
        out += f"data: {line}\n"
    return (out + "\n").encode("utf-8")


# ---------- LLM вызовы ----------
def _llm_chat(text: str, detail: str = "auto") -> str:
    """
    Упрощённый вызов модели.

    ВАЖНО:
    - Без роли "system". Только твой вопрос как пользователя.
    - Никаких лишних указаний, чтобы модель не зависала.
    """
    url = f"{LLM_URL}/chat/completions"

    payload = {
        "model": MODEL,
        "messages": [
            {"role": "user", "content": text},
        ],
        "temperature": 0.6,
        "stream": False,
    }

    r = requests.post(url, json=payload, timeout=(CONNECT_TO, READ_TO))
    r.raise_for_status()
    j = r.json()
    return j["choices"][0]["message"]["content"]


class NomisApp:
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await send({"type": "http.response.start", "status": 500, "headers": []})
            await send({"type": "http.response.body", "body": b"Only HTTP supported"})
            return

        method = scope["method"]
        path = scope["path"] or "/"
        query = parse_qs(
            scope.get("query_string", b"").decode("utf-8", "ignore"))

        # ---- GET /chat ----
        if method == "GET" and path in ("/chat", "/chat.html"):
            html = WEB_DIR / "chat.html"
            if html.exists():
                status, headers, body = _file_bytes(html)
            else:
                status, headers, body = _text(
                    "<h1>chat.html not found</h1>", 404, "text/html; charset=utf-8"
                )
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": body})
            return

        # ---- GET /ready ----
        if method == "GET" and path == "/ready":
            ok = True
            degraded = False
            llm_ok = False
            llm_status = None
            try:
                rr = requests.get(f"{LLM_URL}/models",
                                  timeout=(CONNECT_TO, READ_TO))
                llm_status = rr.status_code
                llm_ok = rr.status_code == 200
                if not llm_ok:
                    ok = False
                    degraded = True
            except Exception:
                ok = True  # сервис сам по себе жив, просто LLM недоступна
                degraded = True

            try:
                msg_count = sum(1 for _ in LOG_FILE.open(
                    "r", encoding="utf-8"))
            except Exception:
                msg_count = 0

            body = {
                "ok": ok,
                "ready": True,
                "degraded": degraded,
                "basics": {
                    "ts": _now_ts(),
                    "model": MODEL,
                    "llm_url": LLM_URL,
                    "message_count": msg_count,
                },
                "checks": {
                    "llm_models": {"ok": llm_ok, "status": llm_status},
                    "jsonl_rw": {"ok": True, "path": str(LOG_FILE)},
                },
            }
            status, headers, data = _json(body, 200)
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": data})
            return

        # ---- GET /metrics ----
        if method == "GET" and path == "/metrics":
            # минимальный набор совместимых метрик
            lines = [
                "# HELP up Up metric.",
                "# TYPE up gauge",
                'up{job="nomis"} 1',
                "# HELP nomis_ready_degraded 1 если деградация (LLM не доступна), иначе 0",
                "# TYPE nomis_ready_degraded gauge",
            ]
            try:
                rr = requests.get(f"{LLM_URL}/models",
                                  timeout=(CONNECT_TO, READ_TO))
                degraded_flag = 0 if rr.status_code == 200 else 1
            except Exception:
                degraded_flag = 1
            lines.append(f"nomis_ready_degraded {degraded_flag}")
            text = "\n".join(lines) + "\n"
            status, headers, data = _text(text, 200, METRICS_CONTENT_TYPE)
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": data})
            return

        # ---- POST /process (sync) ----
        if method == "POST" and path == "/process":
            raw = await _read_body(receive)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                status, headers, data = _json(
                    {"ok": False, "detail": "bad_json"}, 400)
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": data})
                return

            text = (payload.get("text") or "").strip()
            detail = (payload.get("detail") or query.get(
                "detail", ["auto"])[0]).strip() or "auto"
            if not text:
                status, headers, data = _json(
                    {"ok": False, "detail": "Field 'text' is required"}, 422
                )
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": data})
                return

            _append_log({"ts": _now_ts(), "role": "user", "text": text})

            try:
                final = _llm_chat(text, detail)
            except Exception as e:
                status, headers, data = _json(
                    {"ok": False, "detail": f"llm_error: {e}"}, 502)
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": data})
                return

            _append_log({"ts": _now_ts(), "role": "assistant", "text": final})
            status, headers, data = _json(
                {"ok": True, "route": "fast", "text": final, "final": final}
            )
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": data})
            return

        # ---- POST /process/sse (эмуляция стрима) ----
        if method == "POST" and path == "/process/sse":
            raw = await _read_body(receive)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                await send(
                    {
                        "type": "http.response.start",
                        "status": 400,
                        "headers": [(b"content-type", b"text/plain; charset=utf-8")],
                    }
                )
                await send({"type": "http.response.body", "body": b"bad_json"})
                return

            text = (payload.get("text") or "").strip()
            detail = (payload.get("detail") or query.get(
                "detail", ["auto"])[0]).strip() or "auto"
            if not text:
                await send(
                    {
                        "type": "http.response.start",
                        "status": 422,
                        "headers": [(b"content-type", b"text/plain; charset=utf-8")],
                    }
                )
                await send({"type": "http.response.body", "body": b"Field 'text' is required"})
                return

            _append_log({"ts": _now_ts(), "role": "user", "text": text})

            headers = [
                (b"content-type", b"text/event-stream"),
                (b"cache-control", b"no-cache"),
                (b"connection", b"keep-alive"),
            ]
            await send({"type": "http.response.start", "status": 200, "headers": headers})
            await send({"type": "http.response.body", "body": _encode_sse("start", {})})

            try:
                final = _llm_chat(text, detail)
            except Exception as e:
                await send(
                    {
                        "type": "http.response.body",
                        "body": _encode_sse("final", {"final": f"⚠️ fallback (llm_error: {e})"}),
                    }
                )
                await send(
                    {"type": "http.response.body",
                        "body": _encode_sse("done", {"ok": False})}
                )
                return

            # порубим ответ на псевдо-токены для вида
            for chunk in _chunk_text(final, 40):
                await send(
                    {"type": "http.response.body", "body": _encode_sse(
                        "delta", {"token": chunk})}
                )
            await send(
                {"type": "http.response.body", "body": _encode_sse(
                    "final", {"final": final})}
            )

            _append_log({"ts": _now_ts(), "role": "assistant", "text": final})
            await send({"type": "http.response.body", "body": _encode_sse("done", {"ok": True})})
            return

        # ---- POST /memory/upload ----
        if method == "POST" and path == "/memory/upload":
            raw = await _read_body(receive)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                status, headers, data = _json(
                    {"ok": False, "error": "bad_json"}, 400)
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": data})
                return

            filename = (payload.get("filename")
                        or "upload.txt").strip() or "upload.txt"
            text = (payload.get("text") or "").strip()
            if not text:
                status, headers, data = _json(
                    {"ok": False, "error": "empty_file"}, 400)
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": data})
                return

            safe = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)
            out = UPLOAD_DIR / f"{int(time.time())}_{uuid.uuid4().hex}_{safe}"
            out.write_text(text, encoding="utf-8")

            # простая "сводка"
            summary = _first_sentences(text, limit_chars=800)
            outline = [
                line.strip()
                for line in text.splitlines()
                if re.match(r"^\s*([#\-*]|\d+\.)\s+", line)
            ]
            chunks = max(1, len(text) // 2000)

            _append_log(
                {
                    "ts": _now_ts(),
                    "role": "system",
                    "event": "memory_ingest",
                    "file": out.name,
                    "orig": filename,
                    "chars": len(text),
                }
            )

            status, headers, data = _json(
                {
                    "ok": True,
                    "path": str(out),
                    "chunks": chunks,
                    "summary": summary,
                    "outline": outline,
                }
            )
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": data})
            return

        # ---- POST /documents/summarize ----
        if method == "POST" and path == "/documents/summarize":
            raw = await _read_body(receive)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                status, headers, data = _json(
                    {"ok": False, "error": "bad_json"}, 400)
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": data})
                return

            source = (payload.get("source") or "").strip()
            detail = (payload.get("detail") or "deep").strip()
            if not source:
                status, headers, data = _json(
                    {"ok": False, "error": "source_required"}, 422)
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": data})
                return

            # ищем файл по хвосту имени
            cand = None
            for p in sorted(UPLOAD_DIR.glob("*"), reverse=True):
                if p.name.endswith(source):
                    cand = p
                    break
            if not cand:
                status, headers, data = _json(
                    {"ok": False, "error": "not_found"}, 404)
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": data})
                return

            text = cand.read_text(encoding="utf-8", errors="ignore")
            prompt = f"Сделай {'краткое' if detail == 'brief' else 'глубокое'} резюме документа:\n\n{text[:12000]}"
            try:
                summary = _llm_chat(prompt, detail)
            except Exception:
                # запасной путь — локальный summarizer
                summary = _first_sentences(text, limit_chars=1200)

            outline = [
                line.strip()
                for line in text.splitlines()
                if re.match(r"^\s*([#\-*]|\d+\.)\s+", line)
            ]
            status, headers, data = _json(
                {
                    "ok": True,
                    "source": source,
                    "chunks": max(1, len(text) // 2000),
                    "char_total": len(text),
                    "summary": summary,
                    "outline": outline,
                }
            )
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": data})
            return

        # ---- 404 ----
        await send(
            {
                "type": "http.response.start",
                "status": 404,
                "headers": [(b"content-type", b"text/plain")],
            }
        )
        await send({"type": "http.response.body", "body": b"Not Found"})


# -------- вспомогательные корутины/функции --------
async def _read_body(receive):
    body = b""
    more = True
    while more:
        m = await receive()
        if m["type"] == "http.request":
            body += m.get("body", b"")
            more = m.get("more_body", False)
        else:
            break
    return body


def _first_sentences(text: str, limit_chars: int = 800) -> str:
    # очень простой извлекатель "первых предложений"
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= limit_chars:
        return cleaned
    # режем по точкам
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    out = []
    total = 0
    for p in parts:
        if not p:
            continue
        if total + len(p) > limit_chars:
            break
        out.append(p)
        total += len(p) + 1
    return " ".join(out) or cleaned[:limit_chars]


def _chunk_text(s: str, n: int):
    for i in range(0, len(s), n):
        yield s[i : i + n]


# ---- экспортируем ASGI-приложение ----
app = NomisApp()
