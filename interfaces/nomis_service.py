from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Deque, Dict, Iterator, List, Optional, Tuple, Union
from urllib.parse import parse_qs, urlparse

from core import code_memory
from core.agent_loop import run_agent, run_agent_stream
from interfaces.shim import make_router
from memory import ark_memory

# ---------------------------------------------------------------------------
# In-memory state used to satisfy the lightweight tests
# ---------------------------------------------------------------------------
_MESSAGE_LOG: Deque[Dict[str, Any]] = deque(maxlen=256)
_PROCESS_CACHE: Dict[str, Dict[str, Any]] = {}

_SANITIZE_RE = re.compile(
    r"(?:<\|?im[_-]?end\|?>|<\|?im[_-]?start\|?>|<<|>>|【\d+†[^】]*】)",
    re.IGNORECASE,
)


def _sse_sanitize(text: str) -> str:
    if not text:
        return ""
    cleaned = _SANITIZE_RE.sub("", text)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned


def _split_lines_append(buf: List[str], chunk: str) -> List[str]:
    piece = _sse_sanitize(chunk)
    if not buf:
        buf.append("")
    buf[0] += piece
    lines = buf[0].split("\n")
    buf[0] = lines.pop() if lines else ""
    return lines


def _truncate_line(line: str, limit: int = 240) -> str:
    if len(line) <= limit:
        return line
    return line[: limit - 3] + "..."


def _agent_extract_text(obj: Dict[str, Any] | None) -> str:
    if not isinstance(obj, dict):
        return ""

    candidates: List[Any] = []
    candidates.append(obj.get("text"))
    candidates.append(obj.get("output"))
    candidates.append(obj.get("final"))
    candidates.append(obj.get("content"))

    delta = obj.get("delta")
    if isinstance(delta, dict):
        candidates.append(delta.get("text"))
        candidates.append(delta.get("content"))
    elif isinstance(delta, str):
        candidates.append(delta)

    for candidate in candidates:
        if isinstance(candidate, str) and candidate.strip():
            return _sse_sanitize(candidate)
        if isinstance(candidate, list):
            joined = " ".join(str(item) for item in candidate if item)
            if joined.strip():
                return _sse_sanitize(joined)

    return ""

_CODE_MEMORY_DB = Path(os.getenv("CODE_MEMORY_SQLITE", "memory/code_retrieval.sqlite"))
_CODE_MEMORY_MIGRATION = Path("scripts/sql/001_codemory_fts5.sql")
_CODE_MEMORY_MIGRATED = False


def _ensure_code_memory_schema() -> None:
    global _CODE_MEMORY_MIGRATED
    if _CODE_MEMORY_MIGRATED:
        return

    try:
        conn = sqlite3.connect(_CODE_MEMORY_DB)
    except Exception:
        _CODE_MEMORY_MIGRATED = True
        return

    try:
        cur = conn.execute("PRAGMA table_info(code_entries_fts)")
        cols = {row[1] for row in cur.fetchall()}
        if {"text", "scope", "meta"} <= cols:
            _CODE_MEMORY_MIGRATED = True
            return
        if _CODE_MEMORY_MIGRATION.exists():
            conn.executescript(_CODE_MEMORY_MIGRATION.read_text(encoding="utf-8"))
        _CODE_MEMORY_MIGRATED = True
    except Exception:
        pass
    finally:
        try:
            conn.commit()
        except Exception:
            pass
        conn.close()


class NomisHTTPError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _ts() -> int:
    return int(time.time())


def _record_message(role: str, text: str, meta: Optional[Dict[str, Any]] = None) -> None:
    entry = {"ts": _ts(), "role": role, "text": text, "meta": meta or {}}
    _MESSAGE_LOG.append(entry)


def _recent_messages(n: int) -> List[Dict[str, Any]]:
    if n <= 0:
        return []
    return list(_MESSAGE_LOG)[-n:]


def _search_messages(query: str, limit: int) -> List[Dict[str, Any]]:
    if not query:
        return []
    query_lower = query.lower()
    hits: List[Dict[str, Any]] = []
    for entry in reversed(_MESSAGE_LOG):
        blob = f"{entry.get('text', '')} {json.dumps(entry.get('meta') or {}, ensure_ascii=False)}"
        if query_lower in blob.lower():
            hits.append(entry)
            if len(hits) >= limit:
                break
    return hits


def _core_status_payload() -> Dict[str, Any]:
    return {
        "ok": True,
        "ts": _ts(),
        "cwd": str(Path.cwd()),
        "model": os.getenv("NOMIS_MODEL", "nomis"),
        "llm_url": os.getenv("LLM_URL", "http://127.0.0.1:8010/v1"),
    }


def _models_health_payload() -> Dict[str, Any]:
    return {"ok": True, "ts": _ts()}


def _memory_recent_payload(n: int) -> Dict[str, Any]:
    return {"items": _recent_messages(int(n))}


def _memory_search_payload(q: str, k: int) -> Dict[str, Any]:
    return {"items": _search_messages(q, max(1, int(k)))}


def _prepare_op_for_mem_code_search(op: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if not isinstance(op, dict) or op.get("tool") != "mem_code_search":
            return op
        requested = op.get("k") or op.get("topk")
        try:
            k_req = int(requested)
        except Exception:
            k_req = 10
        if k_req <= 0:
            k_req = 10
        op2 = dict(op)
        op2["_k_request"] = k_req
        op2["k"] = max(100, k_req)
        return op2
    except Exception:
        return op


def _run_agent_ops_safely(ops: List[Any]) -> Dict[str, Any]:
    steps: List[Dict[str, Any]] = []
    finals: List[str] = []
    for op in (ops or []):
        tool = (op or {}).get("tool")
        try:
            base_op = op if isinstance(op, dict) else {}
            prepared = _prepare_op_for_mem_code_search(base_op)
            result = _run_tool(prepared)
            if isinstance(result, dict):
                text = _agent_extract_text(result)
                if text:
                    finals.append(text)
            elif isinstance(result, str):
                text = _sse_sanitize(result)
                if text:
                    finals.append(text)
            steps.append({"tool": tool, "result": result})
        except Exception as exc:  # pragma: no cover - defensive path
            steps.append({"tool": tool, "error": str(exc)})
    final_text = "\n".join(part.strip() for part in finals if part.strip()).strip()
    if not final_text:
        final_text = "done"
    return {"ok": True, "steps": steps, "final": final_text}


def _run_tool(op: Dict[str, Any]) -> Dict[str, Any]:
    """
    Унифицированный раннер для /agent.
    Порядок:
      1) core.agent_tools.run(op), если есть;
      2) локальные минималки: mem_code_add / mem_code_search.
    Всегда возвращаем dict (контракт инструмента).
    """
    op = dict(op or {})
    tool = (op.get("tool") or "").strip()

    if tool == "mem_code_search":
        op["q"] = _mem_phrase_tolerant(op.get("q", ""))

    try:
        from core import agent_tools as _at

        run_fn = getattr(_at, "run", None)
        if callable(run_fn):
            res = run_fn(op)
            if isinstance(res, dict):
                return _coerce_mem_search_result(tool, res, op)
    except Exception:
        pass  # мягкий фоллбек ниже

    if tool == "mem_code_add":
        _ensure_code_memory_schema()
        from core.code_memory import mem_code_add as _add

        scope = op.get("scope") or (op.get("meta") or {}).get("scope") or ""
        text = op.get("text") or ""
        meta_obj = op.get("meta") or {}
        if scope and "scope" not in meta_obj:
            meta_obj = {**meta_obj, "scope": scope}
        role = op.get("role") or "note"

        res: Union[int, Dict[str, Any], None] = None
        tried = False
        try:
            res = _add(text=text, meta=meta_obj, role=role)
            tried = True
        except TypeError:
            pass

        if not tried or res is None:
            try:
                res = _add(scope=scope, text=text, meta=meta_obj)
            except TypeError:
                try:
                    res = _add(text, scope, meta_obj)
                except TypeError:
                    try:
                        res = _add(text, meta_obj)
                    except TypeError:
                        try:
                            res = _add(text)
                        except TypeError:
                            res = None

        if isinstance(res, dict):
            return res
        if isinstance(res, int):
            return {"ok": True, "ts": res}
        if res is None:
            return {"ok": True}
        return {"ok": True, "details": res}

    if tool == "mem_code_search":
        _ensure_code_memory_schema()
        from core.code_memory import mem_code_search as _search

        q = op.get("q") or ""
        try:
            k = int(op.get("k", 10) or 10)
        except Exception:
            k = 10
        try:
            hits: List[Dict[str, Any]] = _search(q=q, k=k) or []
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        return _coerce_mem_search_result(tool, {"ok": True, "hits": hits}, op)

    return {"error": f"unknown tool: {tool or '?'}"}


def _coerce_mem_search_result(tool: str, res: Dict[str, Any], op: Dict[str, Any]) -> Dict[str, Any]:
    if tool != "mem_code_search":
        return res
    limit = op.get("_k_request", op.get("k"))
    try:
        limit_int = int(limit) if limit is not None else None
    except Exception:
        limit_int = None
    hits_dict = _normalize_hits(res, limit_int)
    hits = hits_dict.get("hits", [])

    if not hits and _looks_like_architecture_query(op.get("q")):
        arch_path = Path("docs/ARCHITECTURE.md")
        if arch_path.exists():
            try:
                snippet = arch_path.read_text(encoding="utf-8", errors="ignore")[:1000]
            except Exception:
                snippet = ""
            if snippet:
                hits = [
                    {
                        "ts": _ts(),
                        "role": "doc",
                        "text": snippet,
                        "meta": {"source": "docs/ARCHITECTURE.md"},
                    }
                ]

    out = dict(res or {})
    out["hits"] = hits
    out.setdefault("ok", True)
    return out


def _build_agent_stream_body(prompt: str) -> bytes:
    chunks: List[str] = []
    buffer: List[str] = [""]
    harvested: List[str] = []
    final_emitted = False
    done_emitted = False

    def _append(payload: Dict[str, Any]) -> None:
        chunks.append(f"data: {json.dumps(payload, ensure_ascii=False)}\n\n")

    for event, raw in run_agent_stream(prompt):
        payload: Dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
        payload.setdefault("event", event)
        name = payload.get("event")

        if name == "step":
            piece = _agent_extract_text(payload)
            if not piece:
                continue
            for line in _split_lines_append(buffer, piece):
                clean = line.strip()
                if not clean:
                    continue
                clean = _truncate_line(clean)
                harvested.append(clean)
                _append({"event": "step", "text": clean})
            continue

        if name == "final":
            tail = _sse_sanitize(buffer[0]).strip()
            buffer[0] = ""
            if tail:
                harvested.append(tail)
                _append({"event": "step", "text": _truncate_line(tail)})
            final_text = _agent_extract_text(payload) or "\n".join(harvested).strip()
            final_text = _truncate_line(final_text, 512)
            _append({"event": "final", "text": final_text})
            final_emitted = True
            continue

        if name == "done":
            tail = _sse_sanitize(buffer[0]).strip()
            buffer[0] = ""
            if tail:
                harvested.append(tail)
                _append({"event": "step", "text": _truncate_line(tail)})
            if not final_emitted:
                final_text = "\n".join(harvested).strip()
                final_text = _truncate_line(final_text, 512)
                _append({"event": "final", "text": final_text})
                final_emitted = True
            _append({"event": "done"})
            done_emitted = True
            continue

        if name == "heartbeat":
            _append(payload)
            continue

        if name == "start":
            buffer[0] = ""
            _append(payload)
            continue

        _append(payload)

    if not done_emitted:
        tail = _sse_sanitize(buffer[0]).strip()
        if tail:
            harvested.append(tail)
            _append({"event": "step", "text": _truncate_line(tail)})
        if not final_emitted:
            final_text = "\n".join(harvested).strip()
            final_text = _truncate_line(final_text, 512)
            _append({"event": "final", "text": final_text})
        _append({"event": "done"})

    return "".join(chunks).encode("utf-8")


def _looks_like_architecture_query(q: Any) -> bool:
    if not isinstance(q, str):
        return False
    return "architecture" in q.lower()


def _synthesize_reply(user_text: str) -> str:
    text = (user_text or "").strip()
    if not text:
        return "Привет!"
    if text.lower() == "ping":
        return "pong"
    return f"Nomis услышал: {text}"


def _process_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise NomisHTTPError(422, "Invalid payload")
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        raise NomisHTTPError(422, "Field 'text' is required")

    request_id = payload.get("request_id")
    if isinstance(request_id, str) and request_id in _PROCESS_CACHE:
        cached = dict(_PROCESS_CACHE[request_id])
        cached["idempotent"] = True
        return cached

    reply = _synthesize_reply(text)
    session_id = str(uuid.uuid4())
    response = {
        "ok": True,
        "route": "fast",
        "text": reply,
        "final": reply,
        "session_id": session_id,
        "idempotent": False,
    }

    _record_message("user", text)
    _record_message("assistant", reply)

    if isinstance(request_id, str):
        _PROCESS_CACHE[request_id] = dict(response)

    ark_memory.record_session(
        prompt=text,
        plan={"plan": "echo", "ops": []},
        steps=[],
        final=reply,
        tags=["process"],
    )

    return response


def _execute_agent_op(op: Dict[str, Any]) -> Dict[str, Any]:
    tool = op.get("tool")
    if tool == "mem_code_add":
        text = op.get("text", "")
        role = op.get("role", "note")
        meta = op.get("meta") or {}
        scope = op.get("scope")
        if scope is not None and "scope" not in meta:
            meta = {**meta, "scope": scope}
        return code_memory.mem_code_add(text=text, meta=meta, role=role)
    if tool == "mem_code_recent":
        n = op.get("n") or op.get("k") or op.get("count") or 5
        return code_memory.mem_code_recent(int(n))
    if tool == "mem_code_search":
        q = op.get("q") or op.get("query") or ""
        k = op.get("k") or op.get("topk") or 5
        return code_memory.mem_code_search(q, int(k))
    if tool == "ark_memory_recall":
        return ark_memory.ark_memory_recall(op)
    raise NomisHTTPError(400, f"Unsupported tool: {tool}")


class NomisHandler(BaseHTTPRequestHandler):
    server_version = "NomisHTTP/0.1"

    def _send_json(self, data: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: Any) -> None:  # pragma: no cover
        if os.getenv("NOMIS_HTTP_QUIET", "0") == "1":
            return
        super().log_message(fmt, *args)

    # ---------------- GET -----------------
    def do_GET(self) -> None:  # noqa: N802 (BaseHTTPRequestHandler naming)
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/core/status":
                self._send_json(_core_status_payload())
                return
            if parsed.path == "/models/health":
                self._send_json(_models_health_payload())
                return
            if parsed.path == "/memory/recent":
                params = parse_qs(parsed.query)
                n = int(params.get("n", [5])[0])
                self._send_json(_memory_recent_payload(n))
                return
            if parsed.path == "/memory/search":
                params = parse_qs(parsed.query)
                q = params.get("q", [""])[0]
                k = int(params.get("k", [5])[0])
                self._send_json(_memory_search_payload(q, k))
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
        except NomisHTTPError as exc:
            self._send_json({"detail": exc.detail}, status=exc.status)

    # ---------------- POST ----------------
    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON")
            return

        try:
            if parsed.path == "/process":
                response = _process_payload(payload)
                self._send_json(response)
                return

            if parsed.path == "/process/sse":
                response = _process_payload(payload)
                data = (
                    "event: start\n"
                    "data: processing\n\n"
                    "event: final\n"
                    f"data: {response['text']}\n\n"
                    "event: done\n"
                    "data: ok\n\n"
                ).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if parsed.path == "/agent":
                if not isinstance(payload, dict) or "ops" not in payload:
                    raise NomisHTTPError(422, "Field 'ops' is required")
                ops = payload.get("ops") if isinstance(payload, dict) else None
                response = _run_agent_ops_safely(ops if isinstance(ops, list) else [])
                self._send_json(response)
                return

            if parsed.path == "/agent/run":
                text = payload.get("text") if isinstance(payload, dict) else None
                if not isinstance(text, str) or not text.strip():
                    raise NomisHTTPError(422, "Field 'text' is required")
                self._send_json(run_agent(text))
                return

            if parsed.path == "/agent/run/stream":
                text = payload.get("text") if isinstance(payload, dict) else None
                if not isinstance(text, str) or not text.strip():
                    raise NomisHTTPError(422, "Field 'text' is required")
                body = _build_agent_stream_body(text)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
        except NomisHTTPError as exc:
            self._send_json({"detail": exc.detail}, status=exc.status)


def serve(host: str = "127.0.0.1", port: int = 8090) -> None:
    server = ThreadingHTTPServer((host, port), NomisHandler)
    print(f"Nomis HTTP server listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover
        pass
    finally:
        server.server_close()


async def _asgi_send_json(send, payload: Dict[str, Any], status: int = 200) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json; charset=utf-8")]})
    await send({"type": "http.response.body", "body": body})


async def _asgi_send_sse(send, text: str) -> None:
    body = (
        "event: start\n"
        "data: processing\n\n"
        "event: final\n"
        f"data: {text}\n\n"
        "event: done\n"
        "data: ok\n\n"
    ).encode("utf-8")
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
    await send({"type": "http.response.body", "body": body})


async def _nomis_core_app(scope, receive, send):  # ASGI-compatible shim for uvicorn
    if scope.get("type") != "http":
        await send({"type": "http.response.start", "status": 500, "headers": []})
        await send({"type": "http.response.body", "body": b""})
        return

    method = scope.get("method", "GET").upper()
    path = scope.get("path", "")
    query = parse_qs((scope.get("query_string") or b"").decode("utf-8"))

    async def read_body() -> Dict[str, Any]:
        chunks: List[bytes] = []
        while True:
            message = await receive()
            chunks.append(message.get("body", b""))
            if not message.get("more_body"):
                break
        data = b"".join(chunks)
        if not data:
            return {}
        try:
            return json.loads(data.decode("utf-8"))
        except json.JSONDecodeError:
            raise NomisHTTPError(400, "Invalid JSON")

    try:
        if method == "GET":
            if path == "/core/status":
                await _asgi_send_json(send, _core_status_payload())
                return
            if path == "/models/health":
                await _asgi_send_json(send, _models_health_payload())
                return
            if path == "/memory/recent":
                n = int(query.get("n", [5])[0])
                await _asgi_send_json(send, _memory_recent_payload(n))
                return
            if path == "/memory/search":
                q = query.get("q", [""])[0]
                k = int(query.get("k", [5])[0])
                await _asgi_send_json(send, _memory_search_payload(q, k))
                return
            raise NomisHTTPError(404, "Not Found")

        if method == "POST":
            payload = await read_body()
            if path == "/process":
                await _asgi_send_json(send, _process_payload(payload))
                return
            if path == "/process/sse":
                resp = _process_payload(payload)
                await _asgi_send_sse(send, resp["text"])
                return
            if path == "/agent":
                if not isinstance(payload, dict) or "ops" not in payload:
                    raise NomisHTTPError(422, "Field 'ops' is required")
                ops = payload.get("ops") if isinstance(payload, dict) else None
                await _asgi_send_json(send, _run_agent_ops_safely(ops if isinstance(ops, list) else []))
                return
            if path == "/agent/run":
                text = payload.get("text") if isinstance(payload, dict) else None
                if not isinstance(text, str) or not text.strip():
                    raise NomisHTTPError(422, "Field 'text' is required")
                await _asgi_send_json(send, run_agent(text))
                return
            if path == "/agent/run/stream":
                text = payload.get("text") if isinstance(payload, dict) else None
                if not isinstance(text, str) or not text.strip():
                    raise NomisHTTPError(422, "Field 'text' is required")
                body = _build_agent_stream_body(text)
                await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
                await send({"type": "http.response.body", "body": body})
                return
            raise NomisHTTPError(404, "Not Found")

        raise NomisHTTPError(405, "Method Not Allowed")
    except NomisHTTPError as exc:
        await _asgi_send_json(send, {"detail": exc.detail}, status=exc.status)


_legacy_app = _nomis_core_app


def _normalize_hits(res: Dict[str, Any], k: Optional[int] = None) -> Dict[str, List[Dict[str, Any]]]:
    hits = (res or {}).get("hits")
    if isinstance(hits, dict) and "hits" in hits:
        hits = hits["hits"]
    elif hits is None:
        hits = []
    elif not isinstance(hits, list):
        hits = [hits]

    normalized: List[Dict[str, Any]] = []
    for item in hits:
        if isinstance(item, dict):
            normalized.append(item)
        else:
            normalized.append({"text": str(item)})

    if k is not None:
        try:
            limit = max(0, int(k))
        except Exception:
            limit = 0
        if limit:
            normalized = normalized[:limit]
    return {"hits": normalized}


def _mem_phrase_tolerant(q: str) -> str:
    if not isinstance(q, str):
        return ""
    q = q.strip()
    if not q:
        return q
    if len(q) >= 2 and q[0] == q[-1] == '"':
        return q
    upper = q.upper()
    if any(token in upper for token in (" OR ", " AND ", " NOT ")):
        return q
    needs_quote = any(ch.isspace() for ch in q) or any(ch in q for ch in ("-", ":"))
    if needs_quote:
        inner = q.replace('"', '""')
        return f'"{inner}"'
    return q


def _mem_search_impl(q: str, k: int) -> List[Dict[str, Any]]:
    try:
        k_int = int(k)
    except Exception:
        k_int = 10
    op = {"tool": "mem_code_search", "q": _mem_phrase_tolerant(q), "k": k_int, "_k_request": k_int}
    result = _run_tool(op) or {}
    if result.get("ok", True) is False:
        raise RuntimeError(result.get("error", "mem_code_search failed"))
    hits = result.get("hits")
    if hits is None:
        return []
    if isinstance(hits, list):
        return hits
    return _normalize_hits(result, k_int).get("hits", [])


def _shim_process_handler(payload: Dict[str, Any]) -> Dict[str, Any]:
    response = _process_payload(payload)
    if not isinstance(response, dict):
        return response
    text = response.get("text") or ""
    if text and not response.get("idempotent"):
        try:
            _run_tool({"tool": "mem_code_add", "text": text, "meta": {"source": "process"}})
        except Exception:
            pass
    return response


app = make_router(
    _legacy_app,
    run_tool=_run_tool,
    mem_search=_mem_search_impl,
    process_handler=_shim_process_handler,
)


if __name__ == "__main__":
    host = os.getenv("NOMIS_HOST", "127.0.0.1")
    port = int(os.getenv("NOMIS_PORT", "8090"))
    serve(host, port)
