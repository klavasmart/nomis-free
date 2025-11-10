"""Minimal HTTP surface for the autonomous Nomis brain."""

from __future__ import annotations

import json
import logging
import mimetypes
import os
import subprocess
import time
from collections.abc import Iterable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from core.brain import NomisBrain
from core.memory import Memory
from memory import store as memory_store

LOG = logging.getLogger("nomis.service")

HOST = os.getenv("NOMIS_HOST", "127.0.0.1")
PORT = int(os.getenv("NOMIS_PORT", "8090"))
WEB_ROOT = Path(__file__).resolve().parents[1] / "web"
memory_store.configure_memory_root()
NOMIS = NomisBrain()
MEMORY = Memory()
ALLOW_ORIGIN = os.getenv("NOMIS_ALLOW_ORIGIN", "*")
ALLOW_HEADERS = os.getenv("NOMIS_ALLOW_HEADERS", "Content-Type, Accept")


def _set_cors(handler: BaseHTTPRequestHandler) -> None:
    handler.send_header("Access-Control-Allow-Origin", ALLOW_ORIGIN)
    handler.send_header("Access-Control-Allow-Headers", ALLOW_HEADERS)
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    handler.send_header("Access-Control-Expose-Headers", "Content-Length")


def _safe_write(handler: BaseHTTPRequestHandler, data: bytes) -> bool:
    try:
        handler.wfile.write(data)
        return True
    except (BrokenPipeError, ConnectionResetError):
        LOG.debug("client disconnected before response finished")
        return False


def _safe_flush(handler: BaseHTTPRequestHandler) -> bool:
    try:
        handler.wfile.flush()
        return True
    except (BrokenPipeError, ConnectionResetError):
        LOG.debug("client disconnected before response finished")
        return False


def _json_response(
    handler: BaseHTTPRequestHandler,
    payload: dict[str, Any],
    status: int = 200,
    write_body: bool = True,
) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    _set_cors(handler)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    if write_body:
        _safe_write(handler, body)


def _encode_sse(event: str, data: Any) -> bytes:
    payload = json.dumps(data, ensure_ascii=False) if not isinstance(
        data, str) else data
    lines = [f"event: {event}"]
    for line in payload.splitlines() or [""]:
        lines.append(f"data: {line}")
    lines.append("")
    return ("\n".join(lines) + "\n\n").encode("utf-8")


def _iter_sse_chunks(chunks: Iterable[str]) -> Iterator[str]:
    min_emit = int(os.getenv("NOMIS_SSE_MIN_EMIT_CHARS",
                   os.getenv("NOMIS_STREAM_MIN_EMIT", "40")))
    max_latency = float(
        os.getenv("NOMIS_SSE_MAX_LATENCY", os.getenv(
            "NOMIS_STREAM_MAX_LATENCY", "0.20"))
    )
    sentence_endings = " .,!?:;)]}\"'…\n"

    buf: list[str] = []
    chars = 0
    last_flush = time.time()

    for raw in chunks:
        piece = raw or ""
        if not piece:
            continue
        buf.append(piece)
        chars += len(piece)
        now = time.time()

        combined = None
        flush = False
        if chars >= min_emit:
            combined = combined or "".join(buf)
            trimmed = combined.rstrip()
            if trimmed and trimmed[-1] in sentence_endings:
                flush = True
        if not flush and chars and now - last_flush >= max_latency:
            combined = combined or "".join(buf)
            flush = True

        if flush:
            yield combined or "".join(buf)
            buf.clear()
            chars = 0
            last_flush = now

    if buf:
        yield "".join(buf)


def _serve_file(
    handler: BaseHTTPRequestHandler, file_path: Path, write_body: bool = True
) -> None:
    try:
        resolved = file_path.resolve(strict=True)
        base = WEB_ROOT.resolve()
        resolved.relative_to(base)
    except Exception:
        _json_response(
            handler, {"ok": False, "error": "not found"}, status=404, write_body=write_body)
        return

    mime, encoding = mimetypes.guess_type(str(resolved))
    data = resolved.read_bytes()

    handler.send_response(200)
    handler.send_header("Content-Type", mime or "application/octet-stream")
    handler.send_header("Content-Length", str(len(data)))
    if encoding:
        handler.send_header("Content-Encoding", encoding)
    _set_cors(handler)
    handler.end_headers()
    if write_body:
        _safe_write(handler, data)


def _run_bridge_command(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        input_str = json.dumps(payload, ensure_ascii=False)
        result = subprocess.run(
            ["python3", "nomis-bridge-client.py"],
            input=input_str.encode("utf-8"),
            capture_output=True,
            check=False,
        )
        output = result.stdout.decode("utf-8").strip()
        return json.loads(output)
    except Exception as e:
        return {"ok": False, "error": str(e)}


class NomisHandler(BaseHTTPRequestHandler):
    server_version = "NomisHTTP/1.0"

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle_get(head_only=True)

    def do_GET(self) -> None:  # noqa: N802
        self._handle_get(head_only=False)

    def _handle_get(self, *, head_only: bool) -> None:
        path, _, query = self.path.partition("?")

        if path == "/ready":
            NOMIS.reload_memory()
            identity = NOMIS.persona.get("self", {}) if isinstance(
                NOMIS.persona, dict) else {}
            focus = NOMIS.focus if isinstance(NOMIS.focus, dict) else {}
            continuum = NOMIS.continuum if isinstance(
                NOMIS.continuum, list) else []
            payload = {
                "ok": True,
                "identity": identity,
                "focus": focus,
                "continuum_size": len(continuum),
                "archetype_bias": NOMIS.dna.archetype_bias(),
            }
            _json_response(self, payload, write_body=not head_only)
            return

        if path in ("/", "/health"):
            _json_response(
                self,
                {"ok": True, "message": "Nomis готов"},
                write_body=not head_only,
            )
            return

        if path == "/memory/recent":
            params = parse_qs(query or "")
            limit = int(params.get("n", params.get("limit", [10]))[0])
            limit = max(1, min(limit, 100))
            memory_store.configure_memory_root()
            items = MEMORY.recent(limit)
            entries = [
                {
                    "id": item.id,
                    "role": item.role,
                    "text": item.text,
                    "created_at": item.created_at,
                    "meta": item.meta,
                }
                for item in items
            ]
            _json_response(
                self,
                {"ok": True, "entries": entries, "limit": limit},
                write_body=not head_only,
            )
            return

        if path == "/memory/search":
            params = parse_qs(query or "")
            query_text = (params.get("q") or [""])[0].strip()
            top_k = int(params.get("k", params.get("limit", [5]))[0])
            top_k = max(1, min(top_k, 50))
            # reuse store search for compliance
            memory_store.configure_memory_root()
            hits = [
                {
                    "id": item.id,
                    "role": item.role,
                    "text": item.text,
                    "created_at": item.created_at,
                    "meta": item.meta,
                }
                for item in MEMORY.search(query_text, top_k=top_k)
            ]
            _json_response(self, {"ok": True, "hits": hits,
                           "query": query_text, "limit": top_k}, write_body=not head_only)
            return

        if path in ("/chat", "/chat.html"):
            _serve_file(self, WEB_ROOT / "chat.html", write_body=not head_only)
            return

        if path == "/favicon.ico":
            _serve_file(self, WEB_ROOT / "favicon.ico", write_body=not head_only)
            return

        if path.startswith("/assets/"):
            asset_path = WEB_ROOT / path.lstrip("/")
            _serve_file(self, asset_path, write_body=not head_only)
            return

        _json_response(
            self,
            {"ok": False, "error": "not found"},
            status=404,
            write_body=not head_only,
        )

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        _set_cors(self)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        path, _, _ = self.path.partition("?")

        if path == "/bridge":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                _json_response(
                    self, {"ok": False, "error": "invalid json"}, status=400)
                return

            result = _run_bridge_command(payload)
            _json_response(self, result)
            return

        is_sse = path.endswith("/sse")
        base_path = path[:-4] if is_sse else path

        if base_path not in ("/process", "/query"):
            _json_response(
                self, {"ok": False, "error": "not found"}, status=404)
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            _json_response(
                self, {"ok": False, "error": "invalid json"}, status=400)
            return

        text = str(payload.get("text", "")).strip()
        if not text:
            _json_response(
                self, {"ok": False, "error": "'text' is required"}, status=400)
            return

        meta = payload.get("meta")
        if not isinstance(meta, dict):
            meta = None

        if is_sse:
            self._handle_sse(text, meta)
            return

        try:
            result = NOMIS.think(text, meta=meta)
            answer = result.get("response") or result.get("text") or ""
            payload = {
                "ok": True,
                "text": answer,
                "route": result.get("route"),
                "reflection": result.get("reflection"),
            }
        except Exception as exc:
            LOG.exception("Nomis processing failed: %s", exc)
            _json_response(self, {"ok": False, "error": str(exc)}, status=500)
            return
        else:
            _json_response(self, payload)

    def _handle_sse(self, text: str, meta: dict[str, Any] | None) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        _set_cors(self)
        self.end_headers()

        try:
            if not _safe_write(self, _encode_sse("start", {"ok": True})):
                return
            if not _safe_flush(self):
                return
            for chunk in self._stream_response(text, meta):
                if not _safe_write(self, _encode_sse("delta", {"token": chunk})):
                    return
                if not _safe_flush(self):
                    return
            if not _safe_write(self, _encode_sse("end", {"ok": True})):
                return
            _safe_flush(self)
        except (BrokenPipeError, ConnectionResetError):
            LOG.debug("client disconnected from SSE stream")
        except Exception as exc:
            LOG.exception("SSE streaming failed: %s", exc)
            try:
                _safe_write(self, _encode_sse("error", {"error": str(exc)}))
            except Exception:
                pass

    def _stream_response(self, text: str, meta: dict[str, Any] | None) -> Iterator[str]:
        try:
            result = NOMIS.think(text, meta=meta)
            answer = result.get("response") or result.get("text") or ""
        except Exception as exc:
            LOG.exception("Nomis streaming failed: %s", exc)
            raise
        return _iter_sse_chunks([answer])

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        LOG.debug("%s - %s", self.address_string(), format % args)


def main() -> None:
    logging.basicConfig(level=logging.INFO,
                        format="[%(levelname)s] %(message)s")
    server = ThreadingHTTPServer((HOST, PORT), NomisHandler)
    LOG.info("Nomis service listening on http://%s:%s", HOST, PORT)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOG.info("Shutting down nomis service")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
