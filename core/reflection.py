from __future__ import annotations

import re
from typing import Any, Dict


class Reflection:
    """Lightweight post-processing for Nomis responses."""

    def __init__(self, persona: Dict[str, Any] | None = None) -> None:
        self.persona = persona or {}

    def clean(self, reply: str, *, query: str = "", route: str = "") -> str:
        text = (reply or "").strip()
        if not text:
            return ""

        text = text.replace("\r\n", "\n")
        text = "\n".join(line.rstrip() for line in text.splitlines())
        text = re.sub(r"\n{3,}", "\n\n", text)

        q = (query or "").strip()
        if q:
            low_q = q.lower()
            low_text = text.lower()
            if low_text == low_q or low_text.startswith(low_q + "\n"):
                hint = "Уточни, какой результат нужен — я предложу конкретные шаги."
                return hint

        text = text.strip("\n ")
        return text


__all__ = ["Reflection"]
