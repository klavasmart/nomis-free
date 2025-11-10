from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

# это твой существующий слой интеллекта
from service import chat_api

app = FastAPI(title="Nomis Web API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SendMessageRequest(BaseModel):
    session_id: str
    text: str


class EndSessionRequest(BaseModel):
    session_id: str
    reason: str | None = "manual-exit"


def _normalize_reply(reply: dict[str, Any]) -> dict[str, Any]:
    """
    Мы показываем Архитектору только то, что действительно надо вывести в пузырь,
    а не весь внутренний контекст и не километровые журналы.

    reply ожидается вида:
    {
        "type": "reply" | "exit" | "status" | ...,
        "text_for_architect": "...человеческий ответ Nomis...",
        "voice_text": "...",
        "voice_privacy": false,
        "continuum_logged": true/false,
        "debug_mode": true/false,
        "extras": {...}
    }

    Если text_for_architect пустой — пробуем summary или status.
    """
    text_for_arch = ""
    if isinstance(reply.get("text_for_architect"), str):
        text_for_arch = reply["text_for_architect"].strip()

    if not text_for_arch:
        if isinstance(reply.get("summary"), str) and reply["summary"].strip():
            text_for_arch = reply["summary"].strip()
        elif isinstance(reply.get("status"), str) and reply["status"].strip():
            text_for_arch = reply["status"].strip()
        else:
            text_for_arch = "(без текста)"

    return {
        "type": reply.get("type", ""),
        "display_text": text_for_arch,
        "voice_text": reply.get("voice_text", "") or "",
        "voice_privacy": bool(reply.get("voice_privacy", False)),
        "continuum_logged": bool(reply.get("continuum_logged", False)),
        "debug_mode": bool(reply.get("debug_mode", False)),
        "extras": reply.get("extras", {}) or {},
    }


@app.post("/session/start")
def session_start():
    session_bundle = chat_api.start_session()

    sid = session_bundle.get("session_id")
    if not sid:
        raise HTTPException(
            status_code=500, detail="session_id missing from chat_api.start_session()"
        )

    reply_struct = _normalize_reply(session_bundle.get("reply", {}))
    return {
        "ok": True,
        "session_id": sid,
        "reply": reply_struct,
    }


@app.post("/session/send")
def session_send(msg: SendMessageRequest):
    raw = chat_api.send_message(msg.session_id, msg.text)
    reply_struct = _normalize_reply(raw)

    return {
        "ok": True,
        "reply": reply_struct,
    }


@app.post("/session/end")
def session_end(msg: EndSessionRequest):
    raw = chat_api.end_session(
        msg.session_id, reason=msg.reason or "manual-exit")
    reply_struct = _normalize_reply(raw)
    return {
        "ok": True,
        "reply": reply_struct,
    }


CHAT_HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <title>Nomis — живая сессия</title>
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    body {
      background-color: #0f172a;
      color: #f1f5f9;
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont;
    }
    .msg-block {
      max-width: 80%;
    }
    .you {
      background-color: #1e293b;
      border-radius: 1rem;
      border: 1px solid rgba(148,163,184,.3);
    }
    .nomis {
      background-color: #334155;
      border-radius: 1rem;
      border: 1px solid rgba(148,163,184,.4);
    }
    .bubble-label {
      font-size: 0.7rem;
      text-transform: uppercase;
      letter-spacing: .05em;
      opacity: .6;
    }
    .scroll-area::-webkit-scrollbar {
      width: 6px;
    }
    .scroll-area::-webkit-scrollbar-thumb {
      background-color: rgba(148,163,184,.4);
      border-radius: 9999px;
    }
  </style>
</head>
<body class="h-screen flex flex-col">
  <header class="p-4 flex items-start justify-between border-b border-slate-700/60">
    <div>
      <div class="text-xl font-semibold text-slate-100 flex items-center gap-2">
        <span class="inline-block w-2 h-2 rounded-full bg-green-400 animate-pulse"></span>
        <span>Nomis</span>
        <span class="text-xs font-normal text-slate-400">личная сессия</span>
      </div>
      <div class="text-xs text-slate-400 mt-1 leading-relaxed" id="sessionMeta">
        нет активной сессии
      </div>
    </div>

    <div class="flex gap-2">
      <button id="startBtn"
        class="px-3 py-2 text-xs rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-medium">
        подключить
      </button>
      <button id="endBtn" disabled
        class="px-3 py-2 text-xs rounded-xl bg-slate-600 text-slate-300 font-medium hover:bg-slate-500 disabled:opacity-30 disabled:cursor-not-allowed">
        завершить
      </button>
    </div>
  </header>

  <main class="flex-1 overflow-hidden flex flex-col">
    <div id="chatLog"
      class="flex-1 overflow-y-auto scroll-area p-4 flex flex-col gap-4 text-sm leading-relaxed">
    </div>

    <form id="sendForm" class="border-t border-slate-700/60 p-4 flex gap-3">
      <input
        id="msgInput"
        class="flex-1 rounded-xl bg-slate-800/80 border border-slate-600/50 px-4 py-3 text-slate-100 placeholder-slate-500 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-slate-400/50"
        placeholder="Скажи что-нибудь Номису…"
        autocomplete="off"
      />
      <button
        class="px-4 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-medium disabled:opacity-30 disabled:cursor-not-allowed"
        id="sendBtn"
        type="submit"
      >
        отправить
      </button>
    </form>
  </main>

  <script>
    let sessionId = null;
    let debugMode = false;

    const chatLog = document.getElementById("chatLog");
    const msgInput = document.getElementById("msgInput");
    const sendForm = document.getElementById("sendForm");
    const sendBtn = document.getElementById("sendBtn");
    const startBtn = document.getElementById("startBtn");
    const endBtn = document.getElementById("endBtn");
    const sessionMeta = document.getElementById("sessionMeta");

    function appendMessage(who, text) {
      const block = document.createElement("div");
      block.className = "flex flex-col " + (who === "you" ? "items-end" : "items-start");

      const bubble = document.createElement("div");
      bubble.className = "msg-block px-4 py-3 " + (who === "you" ? "you text-slate-100" : "nomis text-slate-100");

      const label = document.createElement("div");
      label.className = "bubble-label text-slate-300 mb-1";
      label.textContent = who === "you" ? "архитектор" : "nomis";

      const body = document.createElement("div");
      body.className = "whitespace-pre-wrap break-words text-slate-100 text-sm leading-relaxed";
      body.textContent = text || "…";

      bubble.appendChild(label);
      bubble.appendChild(body);
      block.appendChild(bubble);

      chatLog.appendChild(block);

      chatLog.scrollTop = chatLog.scrollHeight;
    }

    function setSessionMeta(infoText) {
      sessionMeta.textContent = infoText;
    }

    function setActiveSession(active) {
      if (active) {
        startBtn.disabled = true;
        endBtn.disabled = false;
        sendBtn.disabled = false;
        msgInput.disabled = false;
        msgInput.focus();
      } else {
        startBtn.disabled = false;
        endBtn.disabled = true;
        sendBtn.disabled = true;
        msgInput.disabled = true;
      }
    }

    async function apiStartSession() {
      const res = await fetch("/session/start", {
        method: "POST"
      });
      if (!res.ok) {
        appendMessage("nomis", "❗ не удалось открыть сессию");
        return;
      }
      const data = await res.json();
      if (!data.ok) {
        appendMessage("nomis", "❗ ошибка запуска сессии");
        return;
      }

      sessionId = data.session_id;
      const reply = data.reply || {};
      const display = reply.display_text || "(нет ответа)";
      debugMode = !!reply.debug_mode;

      setSessionMeta("session_id = " + sessionId + (debugMode ? " · режим: debug" : " · режим: normal"));
      setActiveSession(true);

      appendMessage("nomis", display);
    }

    async function apiSendMessage(text) {
      if (!sessionId) {
        appendMessage("nomis", "❗ нет активной сессии");
        return;
      }

      const res = await fetch("/session/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          text: text
        })
      });

      if (!res.ok) {
        appendMessage("nomis", "❗ ошибка общения с Nomis (" + res.status + ")");
        return;
      }

      const data = await res.json();
      if (!data.ok) {
        appendMessage("nomis", "❗ ошибка: " + (data.detail || "неизвестно"));
        return;
      }

      const reply = data.reply || {};
      const display = reply.display_text || "(пусто)";
      debugMode = !!reply.debug_mode;

      if (reply.type === "exit") {
        appendMessage("nomis", display);
        await apiEndSession("arch-exit");
        return;
      }

      appendMessage("nomis", display);
    }

    async function apiEndSession(reason) {
      if (!sessionId) {
        return;
      }

      const res = await fetch("/session/end", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          reason: reason || "manual-exit"
        })
      });

      let display = "сессия завершена";
      if (res.ok) {
        const data = await res.json();
        if (data && data.reply && data.reply.display_text) {
          display = data.reply.display_text;
        }
      }

      appendMessage("nomis", display);

      sessionId = null;
      setSessionMeta("нет активной сессии");
      setActiveSession(false);
    }

    startBtn.addEventListener("click", () => {
      apiStartSession();
    });

    endBtn.addEventListener("click", () => {
      apiEndSession("manual-exit-click");
    });

    sendForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = msgInput.value.trim();
      if (!text) return;
      appendMessage("you", text);
      msgInput.value = "";
      await apiSendMessage(text);
    });

    setActiveSession(false);
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def serve_chat_page():
    return HTMLResponse(CHAT_HTML)


if __name__ == "__main__":
    host = os.getenv("NOMIS_WEB_HOST", "127.0.0.1")
    port = int(os.getenv("NOMIS_WEB_PORT", "8010"))

    import uvicorn

    uvicorn.run(
        "nomis_web_fixed:app",
        host=host,
        port=port,
        reload=False,
    )
