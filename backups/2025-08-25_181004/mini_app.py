#!/usr/bin/env python3
# ~/nomis_project/jan/mini_app.py — minimal UI for Nomis

import os
import time
import uuid
import logging
from typing import List, Dict, Any, Optional
import requests
from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

AGENT_API = os.environ.get("NOMIS_AGENT_API", "http://127.0.0.1:8002/ask")
AGENT_TIMEOUT = float(os.environ.get("NOMIS_AGENT_TIMEOUT", "180"))

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("mini_app")

app = FastAPI(title="Nomis mini Jan shim")

HTML_TEMPLATE = """
<!doctype html>
<html>
<head><meta charset="utf-8"><title>Nomis mini UI</title></head>
<body>
  <h2>Nomis — mini UI</h2>
  <form method="post" action="/send">
    <input name="q" style="width:600px" placeholder="Введите сообщение"/>
    <button type="submit">Отправить</button>
  </form>
  <button onclick="fetchAgent()">Test Agent</button>
  {result}
  <hr/>
  <script>
  function fetchAgent(){
    fetch("{agent_url}", {{
      method: "POST",
      headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify({{ "text": "Привет, Nomis" }})
    }})
    .then(r => r.json())
    .then(res => alert(res.answer || JSON.stringify(res)));
  }
  </script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
async def home():
    html = HTML_TEMPLATE.format(result="", agent_url=AGENT_API)
    return html

@app.post("/send", response_class=HTMLResponse)
async def send(q: str = Form(...)):
    try:
        payload = {"text": q}
        log.info("UI -> agent: %s", q)
        r = requests.post(AGENT_API, json=payload, timeout=AGENT_TIMEOUT)
        r.raise_for_status()
        ans = r.json().get("answer", "")
    except Exception as e:
        log.exception("Error calling agent API")
        ans = f"Error: {e}"
    result_html = "<h3>Ответ:</h3><pre>{}</pre>".format(ans)
    html = HTML_TEMPLATE.format(result=result_html, agent_url=AGENT_API)
    return html

@app.get("/v1/models")
async def list_models():
    return JSONResponse({"data": [{"id": "mistral-7b", "object": "model", "owned_by": "local"}]})

@app.post("/v1/chat/completions")
async def chat_completions(payload: Dict[str, Any]):
    try:
        messages: Optional[List[Dict[str, Any]]] = payload.get("messages")
        if messages and isinstance(messages, list):
            content = next((m["content"] for m in reversed(messages) if m.get("role")=="user"), "")
        else:
            content = payload.get("prompt") or payload.get("input") or ""
        content = str(content)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid payload: {e}")

    try:
        log.info("Forwarding to agent: %s", content[:200])
        resp = requests.post(AGENT_API, json={"text": content}, timeout=AGENT_TIMEOUT)
        resp.raise_for_status()
        answer = resp.json().get("answer", resp.text)
    except requests.Timeout:
        log.exception("Agent timeout")
        raise HTTPException(status_code=504, detail="LLM timeout")
    except Exception as e:
        log.exception("Error calling agent")
        raise HTTPException(status_code=502, detail=str(e))

    completion_id = "cmpl-" + uuid.uuid4().hex[:12]
    now = int(time.time())
    result = {
        "id": completion_id,
        "object": "chat.completion",
        "created": now,
        "model": payload.get("model", "mistral-7b"),
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}
        ],
        "usage": {}
    }
    return JSONResponse(result)

# Health / Ready
@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    try:
        r = requests.get(AGENT_API.replace("/ask","/health"), timeout=3)
        ready = r.status_code == 200
    except:
        ready = False
    return {"ready": ready}
