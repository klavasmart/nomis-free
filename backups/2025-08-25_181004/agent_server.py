#!/usr/bin/env python3
# ~/nomis_project/agent/agent_server.py
"""Agent service: retrieves context from memory, calls LLM server (or fallback CLI) and stores dialog."""

import os
import shlex
import subprocess
import logging
from pathlib import Path
from typing import Optional

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("nomis.agent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# Config via env
MEMORY_API = os.environ.get("NOMIS_MEMORY_API", "http://127.0.0.1:8001")
LLAMA_SERVER_URL = os.environ.get("NOMIS_LLAMA_SERVER", "")  # e.g. http://127.0.0.1:5000/
LLAMA_CLI_BIN = os.environ.get("NOMIS_LLAMA_BIN", str(ROOT / "llama.cpp" / "build" / "bin" / "llama-run"))
MODEL_PATH = os.environ.get("NOMIS_MODEL_PATH", str(ROOT / "models" / "mistral-7b" / "mistral-7b-instruct-v0.2.Q4_K_M.gguf"))
LLM_TIMEOUT = int(os.environ.get("NOMIS_LLM_TIMEOUT", "300"))
LLM_THREADS = int(os.environ.get("NOMIS_LLM_THREADS", "4"))
LLM_TEMP = float(os.environ.get("NOMIS_LLM_TEMP", "0.8"))

app = FastAPI(title="Nomis Agent")

class Query(BaseModel):
    text: str

def call_llama_server(prompt: str) -> str:
    if not LLAMA_SERVER_URL:
        raise RuntimeError("NOMIS_LLAMA_SERVER not configured")
    try:
        r = requests.post(LLAMA_SERVER_URL, json={"prompt": prompt}, timeout=LLM_TIMEOUT)
        r.raise_for_status()
        # server response may vary; attempt common keys
        data = r.json()
        return data.get("response") or data.get("answer") or data.get("text") or ""
    except Exception as e:
        raise RuntimeError(f"llama-server error: {e}")

def call_llama_cli(prompt: str) -> str:
    # fallback to cli llama-run when llama-server is not available
    if not Path(LLAMA_CLI_BIN).exists():
        raise RuntimeError(f"LLAMA CLI binary not found: {LLAMA_CLI_BIN}")
    if not Path(MODEL_PATH).exists():
        raise RuntimeError(f"Model file not found: {MODEL_PATH}")
    cmd = [
        LLAMA_CLI_BIN,
        MODEL_PATH,
        prompt
    ]
    # Some llama-run variants accept prompt as last argument; adjust if needed
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=LLM_TIMEOUT)
        out = (proc.stdout or proc.stderr or "").strip()
        if proc.returncode != 0 and not out:
            raise RuntimeError(f"LLM CLI returned code {proc.returncode}")
        return out
    except subprocess.TimeoutExpired:
        raise RuntimeError("LLM CLI timeout")
    except Exception as e:
        raise RuntimeError(f"LLM CLI error: {e}")

@app.post("/ask")
def ask(q: Query):
    LOG.info("Received /ask text=%s", (q.text or "")[:200])
    # 1) retrieve context
    context = ""
    try:
        mem_res = requests.get(f"{MEMORY_API}/memory", params={"q": q.text, "limit": 3}, timeout=10)
        mem_res.raise_for_status()
        mem = mem_res.json().get("results", [])
        context = "\n".join([r.get("text","") for r in mem[:3]])
    except Exception as e:
        LOG.warning("Memory retrieval failed (continuing): %s", e)
        context = ""

    # 2) build prompt
    prompt = f"You are Nomis. Use the context if present.\n\nContext:\n{context}\n\nUser: {q.text}\nNomis:"

    # 3) call LLM (prefer server, fallback to CLI)
    try:
        if LLAMA_SERVER_URL:
            out = call_llama_server(prompt)
        else:
            out = call_llama_cli(prompt)
    except Exception as e:
        LOG.exception("LLM call failed")
        raise HTTPException(status_code=502, detail=str(e))

    # 4) save Q/A pair to memory (best-effort)
    try:
        requests.post(f"{MEMORY_API}/memory", json={"title":"dialog","text": f"User: {q.text}\nNomis: {out}", "tags":["dialog"]}, timeout=5)
    except Exception as e:
        LOG.warning("Failed to save to memory (continuing): %s", e)

    return {"answer": out}

# Health / Ready
@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    # memory and llm checks
    try:
        mem_ok = requests.get(MEMORY_API + "/health", timeout=2).status_code == 200
    except:
        mem_ok = False
    # check LLM server or CLI presence
    if LLAMA_SERVER_URL:
        try:
            llm_ok = requests.get(LLAMA_SERVER_URL, timeout=2).status_code == 200
        except:
            llm_ok = False
    else:
        llm_ok = Path(LLAMA_CLI_BIN).exists() and Path(MODEL_PATH).exists()
    return {"ready": mem_ok and llm_ok}
