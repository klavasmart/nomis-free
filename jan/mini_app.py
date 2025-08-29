#!/usr/bin/env python3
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

HTML = """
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
    fetch("{agent_url}", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ "text": "Привет, Nomis" })
    })
    .then(r => r.json())
    .then(res => alert(res.answer || JSON.stringify(res)))
    .catch(e => alert("Error calling agent: " + e));
  }
  </script>
</body>
</html>
"""

def render_html(result: str = "") -> HTMLResponse:
    try:
        rendered = HTML.replace("{agent_url}", AGENT_API).replace("{result}", result)
        return HTMLResponse(rendered)
    except Exception as e:
        log.exception("Template render error")
        return HTMLResponse(f"<pre>Template error: {e}</pre>")

@app.get("/", response_class=HTMLResponse)
async def home():
    return render_html()

@app.post("/send", response_class=HTMLResponse)
async def send(q: str = Form(...)):
    try:
        log.info("UI -> agent: %s", q)
        r = requests.post(AGENT_API, json={"text": q}, timeout=AGENT_TIMEOUT)
        r.raise_for_status()
        ans = r.json().get("answer", "")
    except requests.Timeout:
        log.exception("Agent timeout")
        ans = "Agent timeout"
    except Exception as e:
        log.exception("Error calling agent API")
        ans = f"Error: {e}"
    result_html = f"<h3>Ответ:</h3><pre>{ans}</pre>"
    return render_html(result_html)

@app.get("/v1/models")
async def list_models():
    return JSONResponse({"data": [{"id": "mistral-7b", "object": "model", "owned_by": "local"}]})

@app.post("/v1/chat/completions")
async def chat_completions(payload: Dict[str, Any]):
    try:
        messages: Optional[List[Dict[str, Any]]] = payload.get("messages")
        if messages:
            content = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        else:
            content = payload.get("prompt") or payload.get("input") or ""
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid payload: {e}")

    try:
        log.info("Forwarding to agent: %s", str(content)[:200])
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
            {
                "index": 0,
                "message": {"role": "assistant", "content": answer},
                "finish_reason": "stop"
            }
        ],
        "usage": {}
    }
    return JSONResponse(result)

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    try:
        agent_health_url = AGENT_API.replace("/ask", "/health")
        r = requests.get(agent_health_url, timeout=3)
        return {"ready": r.status_code == 200}
    except Exception:
        return {"ready": False}

