import os
import re

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from boot.health import get_health_snapshot
from memory import store as memory_store

app = FastAPI(title="Nomis Bridge")

_origin_cfg = os.getenv("NOMIS_BRIDGE_ALLOW_ORIGINS", "*")
_allow_origins = [item.strip() for item in _origin_cfg.split(",") if item.strip()] or ["*"]

_allow_credentials = os.getenv("NOMIS_BRIDGE_ALLOW_CREDENTIALS", "false").strip().lower()
_allow_credentials_flag = _allow_credentials in {"1", "true", "yes", "on"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _allow_origins == ["*"] else _allow_origins,
    allow_credentials=_allow_credentials_flag,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── optional brain ──
try:
    from core.brain import NomisBrain

    try:
        BRAIN = NomisBrain()
    except Exception:
        BRAIN = None
except Exception:
    BRAIN = None


# ── LLM fallback (/v1/chat/completions) ──
def _llm_chat(
    prompt: str, *, temperature: float = 0.2, max_tokens: int = 200, timeout: float = 10.0
):
    llm_url = os.getenv("LLM_URL")
    model = os.getenv("NOMIS_MODEL", "nomis")
    if not llm_url:
        return None
    try:
        r = httpx.post(
            f"{llm_url}/chat/completions",
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "Ты Nomis — тёплый, осознанный помощник Архитектора Клавы. Отвечай кратко и по делу.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": max(0.0, float(temperature)),
                "max_tokens": int(max_tokens),
            },
            timeout=timeout,
        )
        r.raise_for_status()
        j = r.json()
        return (j.get("choices") or [{}])[0].get("message", {}).get("content", "").strip() or None
    except Exception:
        return None


def _present(txt: str, mode: str | None):
    # сжать прелюдию + убрать служебные блоки
    txt = re.sub(
        r"(?s)^Nomis \((?:stub|.*)\): .*?Сформированный контекст:\s*Ты Nomis, постоянный персональный интеллект Архитектора\.",
        "Я Номис — твой постоянный персональный интеллект Архитектора.",
        txt,
    )
    for pat in (
        r"(?s)Держи голос.*",
        r"(?s)Принципы:.*",
        r"(?s)Ожидания Архитектора:.*",
        r"(?s)Баланс архетипов:.*",
        r"(?s)Воспоминания Nomis:.*",
        r"(?s)Policy status.*",
    ):
        txt = re.sub(pat, "", txt).strip()
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r"\s*\n\s*", " ", txt).strip()

    base = "Я Номис — твой постоянный персональный интеллект Архитектора."
    if txt == base:
        if mode == "mid":
            txt = (
                base
                + " Помогаю быстро и бережно, держу контекст и память, инициатива без самоуправства."
            )
        elif mode == "long":
            txt = (
                base + " Поддерживаю ясность, формулирую шаги и фиксирую память, уважаю твою волю."
            )

    lim = 240 if (mode in (None, "", "short")) else (
        480 if mode == "mid" else 0)
    return txt[:lim].rstrip() if lim and len(txt) > lim else txt


def _safe_next_step() -> str:
    if BRAIN and isinstance(getattr(BRAIN, "focus", None), dict):
        nxt = BRAIN.focus.get("next_step")
        if isinstance(nxt, str) and nxt.strip():
            return nxt.strip()
    focus = memory_store.load_focus() if "memory_store" in globals() else {}
    if isinstance(focus, dict):
        nxt = focus.get("next_step")
        if isinstance(nxt, str) and nxt.strip():
            return nxt.strip()
    return "сохранять курс и поддерживать Архитектора"


SKILL_PATTERNS = [
    (
        r"скажи\s+одно\s+короткое\s+свойство",
        "Ты ценишь краткость и чёткую диагностику.",
    ),
    (
        r"\bя\s+в\s+двух\s+словах\b",
        lambda _text: f"Наш ближайший шаг: {_safe_next_step()}.",
    ),
]


def _skill_reply(user_text: str):
    lowered = (user_text or "").lower()
    for pattern, responder in SKILL_PATTERNS:
        if re.search(pattern, lowered):
            if callable(responder):
                try:
                    return responder(lowered)
                except Exception:
                    return None
            return responder
    return None


def list_skills() -> dict:
    items = []
    for pattern, responder in SKILL_PATTERNS:
        sample = SKILL_PHRASES.get(pattern)
        items.append(
            {
                "pattern": pattern,
                "kind": "callable" if callable(responder) else "static",
                "sample": sample,
            }
        )
    return {"skills": items}


class ChatIn(BaseModel):
    input: str
    mode: str | None = None  # short|mid|long
    raw: bool = False


class LLMChatIn(BaseModel):
    input: str
    temperature: float = 0.2
    max_tokens: int = 200
    timeout: float = 10.0
    raw: bool = False


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    try:
        snapshot = get_health_snapshot()
        return {"ok": True, "ready": True, "snapshot": snapshot}
    except Exception as exc:  # pragma: no cover - degrade gracefully
        return {"ok": False, "error": str(exc)}


@app.get("/about")
def about():
    return {
        "status": "ok",
        "brain_loaded": BRAIN is not None,
        "llm_url": os.getenv("LLM_URL"),
        "model": os.getenv("NOMIS_MODEL", "nomis"),
        "memory_root": str(memory_store.MEMORY_ROOT),
    }


@app.get("/about/env")
def about_env():
    keys = [
        "LLM_URL",
        "NOMIS_MODEL",
        "NOMIS_HOST",
        "NOMIS_PORT",
        "NOMIC_MEMORY_DIR",
    ]
    return {key: os.getenv(key) for key in keys}


@app.get("/skills")
def skills():
    try:
        return list_skills()
    except Exception:
        return {"skills": []}


@app.post("/chat")
def chat(ci: ChatIn):
    skill = _skill_reply(ci.input)
    if skill is not None:
        return {"output": skill, "skill": True}

    raw = None
    if BRAIN:
        try:
            out = BRAIN.think(ci.input, meta={"intent": "dialogue"})
            raw = (out or {}).get("response")
        except Exception:
            raw = None

    if not raw:
        raw = _llm_chat(ci.input)

    if not raw:
        raw = f"Nomis (stub): {ci.input}"

    if ci.raw:
        return {"output": raw}

    return {"output": _present(raw, ci.mode or "short")}


@app.post("/chat/llm")
def chat_llm(req: LLMChatIn):
    reply = _llm_chat(
        req.input,
        temperature=req.temperature,
        max_tokens=req.max_tokens,
        timeout=req.timeout,
    )
    if reply is None:
        raise HTTPException(
            status_code=503, detail="LLM_URL не задан или ответ не получен")
    if req.raw:
        return {"output": reply, "mode": "raw"}
    return {"output": _present(reply, None)}


# --- _present_v2: robust cleaner for noisy dumps ---
def _present_v2(txt: str, mode: str | None = None) -> str:
    import re

    # 0) Разэкранируем многослойные слэши и \n
    try:
        txt = txt.encode("utf-8", "backslashreplace").decode("unicode_escape")
    except Exception:
        pass
    txt = re.sub(r"\\\\{2,}", r"\\", txt)  # //// -> //
    txt = txt.replace("\\n", "\n").replace('\\"', '"')

    # 1) Сжать громоздкую преамбулу
    txt = re.sub(
        r"(?s)^Nomis \((?:stub|.*)\): .*?Сформированный контекст:\s*Ты Nomis, постоянный персональный интеллект Архитектора\.",
        "Я Номис — твой постоянный персональный интеллект Архитектора.",
        txt,
    )

    # 2) Снять служебные полотна
    txt = re.sub(r"(?s)Воспоминания Nomis:.*", "", txt)
    txt = re.sub(r"(?s)Policy status.*", "", txt)

    # 3) Нормализация
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r"\s*\n\s*", "\n", txt).strip()

    # 4) Ограничение длины
    lim = 240 if (mode in (None, "", "short")) else (
        480 if mode == "mid" else 0)
    if lim and len(txt) > lim:
        txt = txt[:lim].rstrip()
    return txt


# заменить хук
_present = _present_v2


# --- _present_plain: safe cleaner without re-encoding ---
def _present_plain(txt: str, mode: str | None = None) -> str:
    import re

    # 0) только безопасные подстановки — БЕЗ encode/decode
    if "\\\\" in txt or "\\n" in txt or '\\"' in txt:
        txt = txt.replace("\\\\n", "\n").replace('\\"', '"')
        txt = re.sub(r"\\\\{2,}", r"\\", txt)

    # 1) Сжать громоздкую преамбулу (оставляем остальной текст)
    txt = re.sub(
        r"(?s)^Nomis \\((?:stub|.*)\\): .*?Сформированный контекст:\\s*Ты Nomis, постоянный персональный интеллект Архитектора\\.",
        "Я Номис — твой постоянный персональный интеллект Архитектора.",
        txt,
    )

    # 2) Убрать шумовые блоки (если встретятся)
    for pat in (
        r"(?s)Держи голос.*",
        r"(?s)Принципы:.*",
        r"(?s)Ожидания Архитектора:.*",
        r"(?s)Баланс архетипов:.*",
        r"(?s)Воспоминания Nomis:.*",
        r"(?s)Policy status.*",
    ):
        txt = re.sub(pat, "", txt).strip()

    # 3) Лимит длины по режиму
    lim = 240 if (mode in (None, "", "short")) else (
        480 if mode == "mid" else 0)
    if lim and len(txt) > lim:
        txt = txt[:lim].rstrip()

    return txt


# перехватываем хук на новый презентер (поверх любых прежних)
_present = _present_plain




class _ProcessIn(BaseModel):
    text: str


@app.post("/process")
def _process(inp: _ProcessIn):
    out = _brain_chat(inp.text.strip())
    return {"ok": True, "text": out, "session_id": "bridge"}
