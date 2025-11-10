from __future__ import annotations


def build_system_prompt(persona: dict, detail: str = "auto") -> str:
    """
    Собирает system-prompt на основе персоны.
    detail: "auto"|"high" — сейчас влияет лишь на формулировку строгости.
    """
    p = persona or {}
    name = p.get("name") or p.get("title") or "Nomis"
    style = p.get("style") or {}
    tone = style.get("tone") or "дружелюбный и понятный"
    guard = style.get(
        "guardrails") or "не выдумывай факты; если не уверен — спроси уточнение"
    lexical = style.get("lexical")
    identity = (p.get("identity") or {}).get("self") or {}
    intro_rule = identity.get("introduction")
    strict = (
        "Строго следуй фактам и используй контекст только по делу."
        if detail == "high"
        else "Следуй фактам и используй контекст аккуратно."
    )
    lines = [
        f"Ты — ассистент {name}. Тон: {tone}. Правила: {guard}.",
        strict,
        "Не цитируй вопрос пользователя дословно и не повторяй его текст.",
    ]
    if lexical:
        lines.append(lexical)
    if intro_rule:
        lines.append(intro_rule)
    return " ".join(line.strip() for line in lines if line and isinstance(line, str))


def compose_messages(
    user_query: str, *, system_prompt: str, context_lines: list[str]
) -> list[dict[str, str]]:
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
        {"role": "user", "content": (user_query or "").strip()},
    ]
