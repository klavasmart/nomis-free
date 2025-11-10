from __future__ import annotations
from typing import Dict, List

def build_system_prompt(persona: Dict, detail: str = "auto") -> str:
    """
    Собирает system-prompt на основе персоны.
    detail: "auto"|"high" — сейчас влияет лишь на формулировку строгости.
    """
    name  = (persona or {}).get("name") or (persona or {}).get("title") or "Nomis"
    style = (persona or {}).get("style") or {}
    tone  = style.get("tone") or "дружелюбный и понятный"
    guard = style.get("guardrails") or "не выдумывай факты; если не уверен — спроси уточнение"
    strict = "Строго следуй фактам и используй контекст только по делу." if detail == "high" else "Следуй фактам и используй контекст аккуратно."
    return (
        f"Ты — ассистент {name}. Тон: {tone}. Правила: {guard}. "
        f"{strict} Не цитируй вопрос пользователя дословно и не повторяй его текст."
    )

def compose_messages(user_query: str, *, system_prompt: str, context_lines: List[str]) -> List[Dict[str, str]]:
    """
    Возвращает список сообщений для Chat Completions:
      - один system с кратким блоком CONTEXT,
      - один user с исходным запросом.
    """
    ctx = ""
    if context_lines:
        # ограничим контекст ~800-1000 символами, чтобы не распухал prompt
        joined = "\n".join(x.strip() for x in context_lines if x and x.strip())
        ctx = joined[:1000]
        if len(joined) > 1000:
            ctx += "\n…"

    sys_text = system_prompt
    if ctx:
        sys_text += "\n\n[CONTEXT]\n" + ctx

    return [
        {"role": "system", "content": sys_text},
        {"role": "user",   "content": (user_query or "").strip()},
    ]
