from __future__ import annotations

import json
import logging
import os
import pathlib
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from core.architect_grain import ArchitectGrain
from core.memory_maintainer import MemoryMaintainer
from core.config import load_thresholds, load_service_config

logger = logging.getLogger("nomis.service")
logging.basicConfig(level=logging.INFO)

ARCHITECT_LOCK = threading.Lock()
ARCHITECT: ArchitectGrain | None = None
ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def get_architect() -> ArchitectGrain:
    global ARCHITECT
    with ARCHITECT_LOCK:
        if ARCHITECT is None:
            ARCHITECT = ArchitectGrain()
        return ARCHITECT


def outline_text(query: str) -> str:
    goal = query if len(query) <= 200 else query[:200] + "…"
    bullets = [
        f"- Цель: {goal or 'не указана'}",
        "- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.",
        "- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память.",
        "- Метрики: latency_fast/heavy, recall@k, persona_match, hallucination_rate.",
        "- Риски: эхо-ответ, перегруз контекста, рассинхронизация индексов.",
        "- Next: проверить heavy на 2–3 реальных кейсах и зафиксировать метрики.",
    ]
    return "\n".join(bullets)


class NomisHandler(BaseHTTPRequestHandler):
    server_version = "NomisHTTP/1.0"

    def log_message(self, format: str, *args) -> None:  # pragma: no cover - quiet default stdout noise
        logger.info("%s - %s", self.address_string(), format % args)

    # ---- helpers --------------------------------------------------
    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def _write_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _write_text_stream(self, iterator) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        for chunk in iterator:
            if not chunk:
                continue
            if not chunk.endswith("\n"):
                chunk += "\n"
            data = chunk.encode("utf-8")
            self.wfile.write(data)
            self.wfile.flush()

    # ---- routing --------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802 (http.server naming)
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/", "/chat", "/chat/"}:
            self._serve_static("chat.html")
        elif path.startswith("/assets/"):
            rel = path.lstrip("/")
            self._serve_static(rel)
        elif path == "/models/health":
            self._models_health()
        elif path == "/core/status":
            self._core_status()
        elif path == "/core/thresholds":
            self._core_thresholds()
        elif path == "/memory/health":
            self._memory_health()
        elif path == "/memory/search":
            self._memory_search(parse_qs(parsed.query))
        else:
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/process":
            self._process()
        elif parsed.path == "/process/sse":
            self._process_stream()
        elif parsed.path == "/memory/append":
            self._memory_append()
        else:
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    # ---- endpoint handlers ---------------------------------------
    def _models_health(self) -> None:
        arch = get_architect()
        ok = False
        try:
            ok = arch.scheduler.model.available()
        except Exception:
            ok = False
        self._write_json({"ok": bool(ok)})

    def _core_status(self) -> None:
        base_cfg = load_service_config()
        svc = base_cfg.get("service", {})
        payload = {
            "ok": True,
            "service": "nomis-http",
            "pid": os.getpid(),
            "cwd": os.getcwd(),
            "time": int(time.time()),
            "llm": {
                "base_url": svc.get("llm_url"),
                "model": svc.get("model_name"),
            },
        }
        self._write_json(payload)

    def _core_thresholds(self) -> None:
        self._write_json({"ok": True, "thresholds": load_thresholds()})

    def _process(self) -> None:
        data = self._read_json()
        text = (data.get("text") or data.get("prompt") or "").strip()
        meta = data.get("meta") or data.get("metadata") or {}
        if not text:
            self._write_json({"ok": True, "route": "fast", "text": "Я на связи. Сформулируй задачу."})
            return
        arch = get_architect()
        try:
            result = arch.process(text, meta=meta)
        except Exception:
            logger.exception("Nomis process failure")
            result = {"ok": True, "route": "heavy", "text": outline_text(text)}
        self._write_json(result)

    def _process_stream(self) -> None:
        data = self._read_json()
        text = (data.get("text") or "").strip()
        meta = data.get("meta") or {}
        arch = get_architect()
        try:
            streaming = arch.process_rich(text, stream=True, meta=meta)
        except Exception:
            logger.exception("Nomis stream failure")
            self._write_text_stream([outline_text(text)])
            return
        self._write_text_stream(streaming.iter_text())

    def _memory_health(self) -> None:
        root = os.getcwd()
        sqlite_path = os.path.join(root, "memory", "retrieval.sqlite")
        faiss_path = os.path.join(root, "memory", "retrieval_index.faiss")
        jsonl_path = os.path.join(root, "storage", "entries.jsonl")
        detail = {
            "retrieval_sqlite": {"path": sqlite_path, "exists": os.path.exists(sqlite_path)},
            "retrieval_faiss": {"path": faiss_path, "exists": os.path.exists(faiss_path)},
            "entries_jsonl": {"path": jsonl_path, "exists": os.path.exists(jsonl_path)},
        }
        ok = any(item["exists"] for item in detail.values())
        self._write_json({"ok": ok, "detail": detail})

    def _memory_search(self, query: dict) -> None:
        q = ""
        if "q" in query:
            q = query["q"][0]
        k = 4
        if "k" in query:
            try:
                k = int(query["k"][0])
            except Exception:
                k = 4
        mem = MemoryMaintainer()
        hits = mem.search(q, top_k=max(1, k))
        self._write_json({"ok": True, "hits": hits})

    def _memory_append(self) -> None:
        entry = self._read_json()
        mem = MemoryMaintainer()
        saved = mem.add_entry(**entry)
        self._write_json({"ok": True, "entry": saved})

    def _serve_static(self, relative_path: str) -> None:
        try:
            target = (WEB_ROOT / relative_path).resolve()
        except Exception:
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")
            return

        web_root = WEB_ROOT.resolve()
        if target == WEB_ROOT:
            target = WEB_ROOT / "chat.html"
        if not target.exists() or not target.is_file() or web_root not in target.parents and target != web_root:
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")
            return

        content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        try:
            data = target.read_bytes()
        except Exception:
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "Failed to read asset")
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run(host: str = "127.0.0.1", port: int = 8090) -> None:
    server = ThreadingHTTPServer((host, port), NomisHandler)
    logger.info("Nomis HTTP server listening on %s:%s", host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover
        logger.info("Stopping Nomis HTTP server")
    finally:
        server.server_close()


if __name__ == "__main__":
    host = os.getenv("NOMIS_HOST", "127.0.0.1")
    port = int(os.getenv("NOMIS_PORT", "8090"))
    run(host, port)
