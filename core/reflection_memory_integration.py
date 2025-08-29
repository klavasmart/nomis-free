"""
Attach relevant memory to prompts for the Nomis response flow.
"""
from typing import List
from core import memory_maintainer as mem

def get_relevant_memory(query: str, top_k: int = 5):
    try:
        return mem.semantic_search(query, top_k)
    except Exception:
        return mem.search_text(query, limit=top_k)

def format_memory_block(entries: List[dict], max_chars: int = 1200) -> str:
    if not entries:
        return ""
    parts = []
    total = 0
    for e in entries:
        text = e.get("text", "").strip()
        snippet = text.replace("\n", " ")
        if len(snippet) > 400:
            snippet = snippet[:397] + "..."
        line = f"[mem#{e.get('id')}] {snippet}"
        if total + len(line) > max_chars:
            break
        parts.append(line)
        total += len(line)
    block = "\n".join(parts)
    return f"---\nRelevant memories:\n{block}\n---\n"

def attach_memory_to_prompt(prompt: str, user_query: str, top_k: int = 5, max_chars: int = 1200) -> str:
    mems = get_relevant_memory(user_query, top_k=top_k)
    block = format_memory_block(mems, max_chars=max_chars)
    if not block:
        return prompt
    # Prepend memory so LLM sees it as context
    return block + "\n" + prompt
