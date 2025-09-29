from __future__ import annotations
from typing import List
import re

def _split_sentences(text: str) -> List[str]:
    parts = re.split(r'(?<=[\.\!\?])\s+', (text or "").strip())
    return [p.strip() for p in parts if p.strip()]

def top_sentences(text: str, max_sentences: int = 4) -> List[str]:
    sents = _split_sentences(text)
    if not sents:
        return []
    scored = []
    for s in sents:
        length = len(s)
        caps = sum(1 for c in s if c.isupper())
        scored.append((length + 0.5 * caps, s))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [s for _, s in scored[:max(1, max_sentences)]]
