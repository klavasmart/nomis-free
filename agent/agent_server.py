#!/usr/bin/env python3
# agent_server.py — FastAPI agent wrapper for Nomis (llama-server HTTP first, CLI fallback)
import os
import shlex
import subprocess
import logging
from pathlib import Path
from typing import Optional, List, Any, Dict

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("nomis.agent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# Configurable via env
LLAMA_BIN = os.environ.get("NOMIS_LLAMA_BIN", str(ROOT / "llama.cpp" / "build" / "bin" / "llama-run"))
MODEL_PATH = os.environ.get("NOMIS_MODEL_PATH", str(ROOT / "models" / "mistral-7b" / "mistral-7b-instruct-v0.2.Q4_K_M.gguf"))
MEMORY_API = os.environ.get("NOMIS_MEMORY_API", "http://127.0.0.1:8001")
LLAMA_SERVER_URL = os.environ.get("NOMIS_LLAMA_SERVER", "http://127.0.0.1:5000/")  # must include trailing slash ok
LLM_TIMEOUT = int(os.environ.get("NOMIS_LLM_TIMEOUT", "300"))   # seconds for llama calls
LLM_THREADS = int(os.environ.get("NOMIS_LLM_THREADS", "4"))
LLM_TEMP = float(os.environ.get("NOMIS_LLM_TEMP", "0.8"))

app = FastAPI(title="Nomis Agent")

# Принимаем разные формы запроса: text или prompt (+optional context)
class Query(BaseModel):
    text: Optional[str] = None
    prompt: Optional[str] = None
    context: Optional[List[str]] = None

def _extract_text_from_llama_json(j: Any) -> Optional[str]:
    """Robustly extract a text answer from various llama-server / LLM HTTP JSON shapes."""
    if j is None:
        return None
    # common flat keys
    for k in ("answer", "response", "text", "result", "output"):
        v = j.get(k) if isinstance(j, dict) else None
        if isinstance(v, str) and v.strip():
            return v.strip()
        # sometimes 'result' can be list/dict
        if isinstance(v, list) and v:
            # try first element if it's str or dict with text
            if isinstance(v[0], str):
                return v[0].strip()
            if isinstance(v[0], dict):
                for kk in ("text","response","output","answer"):
                    if kk in v[0] and isinstance(v[0][kk], str):
                        return v[0][kk].strip()
    # openai-like choices
    if isinstance(j, dict) and "choices" in j and isinstance(j["choices"], list) and j["choices"]:
        first = j["choices"][0]
        # try 'message' -> 'content' (chat)
        if isinstance(first, dict):
            if "message" in first and isinstance(first["message"], dict) and isinstance(first["message"].get("content"), str):
                return first["message"]["content"].strip()
            # try 'text' key
            if isinstance(first.get("text"), str):
                return first["text"].strip()
    # nested 'data'
    if isinstance(j, dict) and isinstance(j.get("data"), dict):
        for k in ("response","text","output","result","answer"):
            v = j["data"].get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    # fallback: if j is string-like
    if isinstance(j, str) and j.strip():
        return j.strip()
    return None

def _call_llama_server(prompt: str) -> Optional[str]:
    """Try HTTP llama-server. Return text or raise Exception."""
    try:
        LOG.info("Calling llama-server HTTP: %s", LLAMA_SERVER_URL)
        r = requests.post(LLAMA_SERVER_URL, json={"prompt": prompt}, timeout=LLM_TIMEOUT)
        r.raise_for_status()
        # try parse JSON
        try:
            j = r.json()
            text = _extract_text_from_llama_json(j)
            if text:
                LOG.debug("llama-server returned via JSON")
                return text
        except ValueError:
            # not JSON, try raw text
            body = r.text.strip()
            if body:
                LOG.debug("llama-server returned raw text")
                return body
        # final fallback to raw body if present
        body = r.text.strip()
        if body:
            return body
        raise RuntimeError("llama-server returned no usable text")
    except Exception as e:
        LOG.warning("llama-server call failed: %s", e)
        raise

def _call_llama_cli(prompt: str) -> str:
    """Fallback: call local llama-run CLI. Returns text or raises."""
    if not Path(LLAMA_BIN).exists() or not Path(MODEL_PATH).exists():
        raise RuntimeError(f"LLAMA binary or model missing: {LLAMA_BIN} / {MODEL_PATH}")
    cmd = [
        LLAMA_BIN,
        "--threads", str(LLM_THREADS),
        "--temp", str(LLM_TEMP),
        MODEL_PATH,
        "-p", prompt
    ]
    LOG.info("Calling LLM CLI: %s ... (timeout=%s)", " ".join(shlex.quote(p) for p in cmd), LLM_TIMEOUT)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=LLM_TIMEOUT)
        out = (proc.stdout or proc.stderr or "").strip()
        if proc.returncode != 0:
            LOG.warning("LLM CLI exited %s; stderr=%s", proc.returncode, (proc.stderr or "")[:1000])
            if not out:
                raise RuntimeError(f"LLM CLI failed (rc={proc.returncode})")
        return out
    except subprocess.TimeoutExpired:
        LOG.exception("LLM CLI timeout after %s", LLM_TIMEOUT)
        raise RuntimeError("LLM CLI timeout")
    except Exception as e:
        LOG.exception("LLM CLI call error: %s", e)
        raise

@app.post("/ask")
def ask(q: Query):
    # pick text from possible fields
    user_text = q.text or q.prompt or ""
    LOG.info("Received /ask text=%s", user_text[:200])

    # 1) retrieve context from memory if available (best-effort)
    context = ""
    try:
        mem_res = requests.get(f"{MEMORY_API}/memory", params={"q": user_text}, timeout=10)
        mem_res.raise_for_status()
        mem_json = mem_res.json()
        # try a few shapes
        results = mem_json.get("results") if isinstance(mem_json, dict) else None
        if not results and isinstance(mem_json, list):
            results = mem_json
        if results and isinstance(results, list):
            context = "\n".join([ (r.get("text") if isinstance(r, dict) else str(r)) for r in results[:3] if r ])
    except Exception as e:
        LOG.warning("Memory retrieval failed (continuing without it): %s", e)
        context = ""

    # include explicit context param if provided
    if q.context:
        try:
            extra = "\n".join(q.context)
            if context:
                context = extra + "\n" + context
            else:
                context = extra
        except Exception:
            pass

    # 2) build prompt
    prompt = f"You are Nomis. Use the context if present.\n\nContext:\n{context}\n\nUser: {user_text}\nNomis:"
    LOG.debug("Prompt length: %d", len(prompt))

    # 3) try llama-server HTTP first, then CLI
    out = ""
    tried = []
    llm_error = None
    try:
        try:
            out = _call_llama_server(prompt)
            tried.append("http")
        except Exception as e_http:
            LOG.info("llama-server probe returned no usable data, falling back to CLI: %s", e_http)
            out = _call_llama_cli(prompt)
            tried.append("cli")
    except Exception as e:
        LOG.exception("LLM error: %s", e)
        llm_error = e
        out = ""

    # 4) save Q/A pair into memory (best-effort)
    try:
        if out:
            body = {"title":"dialog","text": f"User: {user_text}\nNomis: {out}", "tags":["dialog"]}
        else:
            body = {"title":"dialog","text": f"User: {user_text}\nNomis: (no answer - LLM error)", "tags":["dialog","error"]}
        requests.post(f"{MEMORY_API}/memory", json=body, timeout=5)
    except Exception as e:
        LOG.warning("Failed to save to memory (continuing): %s", e)

    if llm_error:
        # return 502 to client so they know LLM failed
        raise HTTPException(status_code=502, detail=f"LLM error: {llm_error}")

    LOG.info("Returning answer (len=%d) via %s", len(out), ",".join(tried) or "none")
    return {"answer": out}

# Health endpoints
@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    checks = {"memory": False, "llama_http": False, "llama_cli": False}
    # memory check
    try:
        r = requests.get(MEMORY_API + "/health", timeout=2)
        checks["memory"] = r.status_code == 200
    except:
        checks["memory"] = False
    # llama-server HTTP probe
    try:
        r = requests.get(LLAMA_SERVER_URL, timeout=2)
        checks["llama_http"] = r.status_code == 200
    except:
        checks["llama_http"] = False
    # llama-run presence
    checks["llama_cli"] = Path(LLAMA_BIN).exists() and Path(MODEL_PATH).exists()
    return {"ready": all(checks.values()), "checks": checks}
