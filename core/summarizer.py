"""Reflection helpers for the autonomous Nomis brain."""

from __future__ import annotations

import re
from collections.abc import Iterable


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[\.\!\?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def top_sentences(text: str, max_sentences: int = 4) -> list[str]:
    """Legacy helper used by downstream modules: pick prominent sentences."""
    sents = _split_sentences(text)
    if not sents:
        return []
    scored = []
    for s in sents:
        length = len(s)
        caps = sum(1 for c in s if c.isupper())
        scored.append((length + 0.5 * caps, s))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [s for _, s in scored[: max(1, max_sentences)]]


class Summarizer:
    """Produce lightweight self-reflection snippets."""

    def __init__(self, llm: object | None = None) -> None:
        self._llm = llm

    def summarize(self, fragments: Iterable[str], limit: int = 5) -> str:
        collected = [frag.strip()
                                for frag in fragments if frag and frag.strip()]
        if not collected:
            return ""

        preview = collected[:limit]

        if self._llm is None:
            text = "; ".join(preview)
            return (text[:480] + "…") if len(text) > 480 else text

        chat = [
            {"role": "system", "content": "Ты Nomis, делаешь свитки памяти."},
            {
                "role": "user",
                "content": "\n".join(f"- {line}" for line in preview),
            },
        ]

        try:
            response = self._llm.create_chat_completion(  # type: ignore[attr-defined]
                messages=chat,
                temperature=0.2,
                max_tokens=200,
            )
            return response["choices"][0]["message"]["content"].strip()
        except Exception:
            text = "; ".join(preview)
            return (text[:480] + "…") if len(text) > 480 else text


__all__ = ["Summarizer", "top_sentences"]
