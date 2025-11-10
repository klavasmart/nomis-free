from __future__ import annotations

import inspect
import json
import os
import re
import time
from collections.abc import Iterable
from typing import Any

from fastapi import FastAPI, Request
from starlette.responses import JSONResponse, StreamingResponse


# ---- config helpers
def load_cfg() -> dict[str, Any]:
    try:
        from core.config import load_service_config

        cfg = load_service_config() or {}
    except Exception:
        cfg = {}
    svc = cfg.get("service") or {}
    svc.setdefault(
        "llm_url",
        os.getenv("LLM_URL")
        or f"http://{os.getenv('HOST', '127.0.0.1')}:{os.getenv('LLM_PORT', '8010')}/v1",
    )
    svc.setdefault("model_name", os.getenv("NOMIS_MODEL") or "nomis")
    cfg["service"] = svc
    return cfg


# ---- strip service tags if needed
def _strip_tags(x: str) -> str:
    if os.getenv("NOMIS_SSE_STRIP_TAGS", "0") != "1":
        return x
    x = re.sub(
        r"\[/?\s*(user|assistant|human|inst|sys|system|context)\s*\]", "", x, flags=re.I)
    x = re.sub(
        r"<<\s*/?\s*(user|assistant|human|inst|sys|system|context)\s*>>", "", x, flags=re.I)
    x = re.sub(r"</?s>", "", x)
    x = re.sub(r"<\|im_start\|>|<\|im_end\|>", "", x)
    x = re.sub(r"\s{2,}", " ", x)
    return x.strip()


def _get_adapter():
    from core.model_adapter import ModelAdapter

    return ModelAdapter(load_cfg())


def _yield_from_gen(gen: Iterable[Any]) -> Iterable[str]:
    for item in gen:
        if isinstance(item, str):
            yield item
        elif isinstance(item, dict):
            ch = (item.get("choices") or [{}])[0]
            delta = ch.get("delta") or {}
            content = (
                delta.get("content")
                or (ch.get("message") or {}).get("content")
                or item.get("content")
                or item.get("text")
                or ""
            )
            if content:
                yield content
        else:
            s = str(item)
            if s:
                yield s


# ---- coalescing stream (phrases)
def _coalesce(chunks: Iterable[str]):
    MIN_EMIT = int(os.getenv("NOMIS_SSE_MIN_EMIT_CHARS", "120"))
    MAX_LAT = float(os.getenv("NOMIS_SSE_MAX_LATENCY", "0.40"))
    buf: list[str] = []
    size = 0
    last = time.time()

    def should_flush(now: float) -> bool:
        if size >= MIN_EMIT and (buf and buf[-1][-1:] in " .,!?:;)]}\"'…\n"):
            return True
        if now - last >= MAX_LAT and size > 0:
            return True
        return False

    for raw in chunks:
        s = _strip_tags(raw or "")
        if not s:
            continue
        buf.append(s)
        size += len(s)
        now = time.time()
        if should_flush(now):
            out = "".join(buf)
            buf.clear()
            size = 0
            last = now
            yield out
    if size > 0:
        yield "".join(buf)


def _choose_stream_kwargs(fn) -> dict:
    sig = inspect.signature(fn)
    names = set(sig.parameters.keys())
    kw = {}
    # token limit
    for k in ("max_tokens", "max_new_tokens", "n_predict", "tokens", "max_len"):
        if k in names:
            kw[k] = 512
            break
    # sampling knobs
    if "temperature" in names:
        kw["temperature"] = 0.7
    if "top_p" in names:
        kw["top_p"] = 0.95
    return kw


app = FastAPI()


@app.get("/core/status")
def status():
    cfg = load_cfg()["service"]
    return {
        "ok": True,
        "service": "nomis-web-raw",
        "llm": {"base_url": cfg["llm_url"], "model": cfg["model_name"]},
        "sse": {
            "min_emit_chars": int(os.getenv("NOMIS_SSE_MIN_EMIT_CHARS", "120")),
            "max_latency": float(os.getenv("NOMIS_SSE_MAX_LATENCY", "0.40")),
            "strip_tags": os.getenv("NOMIS_SSE_STRIP_TAGS", "0") == "1",
        },
    }


@app.get("/models/healthz")
def healthz():
    import requests

    base = load_cfg()["service"]["llm_url"]
    try:
        r = requests.get(f"{base}/models", timeout=3)
        r.raise_for_status()
        ids = [m.get("id") for m in (r.json().get("data") or [])]
        want = load_cfg()["service"]["model_name"]
        return {"ok": want in ids, "have": ids, "want": want, "base_url": base}
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e), "base_url": base}, status_code=502)


@app.post("/process/sse")
async def process_sse(req: Request):
    body = await req.json()
    text = (body or {}).get("text") or "ping"
    adapter = _get_adapter()
    msgs = [
        {
            "role": "system",
            "content": "Ты ассистент Nomis. Отвечай естественным русским, без служебных тегов.",
        },
        {"role": "user", "content": text},
    ]

    def gen():
        try:
            yield "event: nomis\ndata: ⏳ stream-start\n\n"
            stream_kwargs = _choose_stream_kwargs(adapter.stream)
            try:
                # позиционный вызов (чтобы не споткнуться о 'messages=')
                stream = adapter.stream(msgs, **stream_kwargs)
            except TypeError:
                # fallback: prompt-строка
                prompt = f"System: {msgs[0]['content']}\nUser: {text}\nAssistant:"
                stream = adapter.stream(prompt, **stream_kwargs)
            for chunk in _coalesce(_yield_from_gen(stream)):
                payload = json.dumps({"content": chunk}, ensure_ascii=False)
                yield f"data: {payload}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
        finally:
            yield "event: end\ndata: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
