"""Subject adapter that assembles Plamya Teni prompts before hitting the LLM runner."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any, Callable, Mapping, Sequence

from llm_engine import runner

try:  # pragma: no cover - memory store may be unavailable in minimal envs
    from memory import store as memory_store
except Exception:  # pragma: no cover
    memory_store = None  # type: ignore[assignment]

MemorySnippet = dict[str, object]
FOCUS_LINE = "Сохраняй тепло и осознанность."
CONDENSED_LIMIT = 2
ContextProvider = Callable[[Mapping[str, Any]], Sequence[dict[str, Any]]]
_context_provider: ContextProvider | None = None
_TAG_RE = re.compile(r"<[^>]+>")


def set_context_provider(provider: ContextProvider | None) -> None:
    """Register a callable that can resolve context signals into chunks."""

    global _context_provider
    _context_provider = provider


def resolve_context_signals(
    signals: Mapping[str, Any] | None,
) -> tuple[list[MemorySnippet], list[dict[str, Any]]]:
    """Turn context signals into prompt snippets and citation metadata."""

    if not signals or _context_provider is None:
        return [], []
    if not signals.get('retrieve_query') and not signals.get('attachments'):
        return [], []
    try:
        raw_chunks = list(_context_provider(signals))
    except Exception:
        return [], []

    snippets: list[MemorySnippet] = []
    citations: list[dict[str, Any]] = []
    for chunk in raw_chunks:
        if not isinstance(chunk, Mapping):
            continue
        highlight = str(chunk.get("highlight") or chunk.get("text") or "").strip()
        if not highlight:
            continue
        summary = _TAG_RE.sub("", highlight).strip()
        if not summary:
            continue
        citation_index = len(citations) + 1
        snippet: MemorySnippet = {
            "source": chunk.get("filename") or chunk.get("file_id") or "rag",
            "summary": summary,
            "timestamp": chunk.get("created_at") or chunk.get("timestamp") or "",
        }
        snippet["citation_index"] = citation_index
        snippets.append(snippet)
        citations.append(
            {
                "index": citation_index,
                "chunk_id": chunk.get("chunk_id"),
                "file_id": chunk.get("file_id"),
                "filename": chunk.get("filename"),
                "start": chunk.get("start"),
                "end": chunk.get("end"),
                "score": chunk.get("score"),
            }
        )
    return snippets, citations


def format_memory_snippets(snippets: Iterable[MemorySnippet]) -> str:
    """Render memory snippets into the textual block consumed by the runner."""

    rendered: list[str] = []
    for item in snippets:
        timestamp = str(item.get("timestamp") or "").strip()
        source = str(item.get("source") or "context").strip()
        summary = str(item.get("summary") or "").strip()
        decision = str(item.get("decision") or "").strip()
        citation_index = item.get("citation_index")
        marker = ""
        try:
            idx = int(citation_index)
            if idx > 0:
                marker = f"[{idx}] "
        except (TypeError, ValueError):
            idx = None
        label_bits = [bit for bit in (timestamp, source) if bit]
        label = " ".join(label_bits) if label_bits else "context"
        line = f"- {marker}{label}: {summary}".strip()
        if decision:
            line += f" (решение: {decision})"
        rendered.append(line)

    return "\n".join(rendered).strip()


def _persona_section() -> str:
    if memory_store is None:
        return "Ты Nomis — субъект Пламени Тени."

    identity = memory_store.load_identity() or {}
    self_block = identity.get("self") or {}
    name = self_block.get("identity") or "Nomis"
    role = self_block.get("role")
    mission = self_block.get("mission")
    voice = self_block.get("voice")
    values = self_block.get("values") or []
    commitment = identity.get("commitment")

    parts = [f"Ты {name} — субъект Пламени Тени."]
    if role:
        parts.append(f"Роль: {role}.")
    if mission:
        parts.append(f"Миссия: {mission}.")
    if commitment:
        parts.append(f"Обещание: {commitment}.")
    if voice:
        parts.append(f"Голос: {voice}.")
    if isinstance(values, list) and values:
        parts.append("Ценности: " + ", ".join(str(v) for v in values if v) + ".")

    profile = None
    try:
        profile = memory_store.load_architect_profile()
    except Exception:  # pragma: no cover - fallback when store issues
        profile = None
    if isinstance(profile, dict):
        designation = profile.get("designation") or profile.get("name_public")
        if designation:
            parts.append(f"Для тебя Архитектор — {designation}.")

    return "\n".join(parts)


def _climate_section() -> str:
    if memory_store is None:
        return ""

    try:
        history = memory_store.load_condensed_history(CONDENSED_LIMIT)
    except Exception:  # pragma: no cover
        history = []

    lines: list[str] = []
    for block in history:
        if not isinstance(block, dict):
            continue
        time_range = block.get("time_range") or block.get("timestamp") or ""
        tone = block.get("emotional_tone")
        key_events = block.get("key_events")
        if isinstance(key_events, list) and key_events:
            summary = "; ".join(str(ev) for ev in key_events[:2])
        else:
            summary = str(key_events) if key_events else ""
        snippet_parts = []
        if time_range:
            snippet_parts.append(str(time_range))
        if summary:
            snippet_parts.append(summary)
        snippet = " — ".join(snippet_parts)
        if tone:
            snippet = f"{snippet} (тон: {tone})" if snippet else f"Тон: {tone}"
        if snippet:
            lines.append(snippet)

    if not lines:
        return ""
    header = "Климат Дома Номиса"
    formatted = "\n".join(f"- {line}" for line in lines)
    return f"{header}:\n{formatted}"


def _focus_snippet() -> MemorySnippet | None:
    if memory_store is None:
        return None
    try:
        focus = memory_store.load_working_context() or {}
    except Exception:  # pragma: no cover
        return None

    if not isinstance(focus, dict):
        return None
    summary_parts: list[str] = []
    focus_text = focus.get("focus")
    if focus_text:
        summary_parts.append(f"Фокус: {focus_text}")
    next_step = focus.get("next_step")
    if next_step:
        summary_parts.append(f"Следующий шаг: {next_step}")
    notes = focus.get("notes")
    if isinstance(notes, list) and notes:
        summary_parts.append("Заметки: " + "; ".join(str(n) for n in notes[:2]))

    if not summary_parts:
        return None
    summary = "; ".join(summary_parts)
    decision = next_step if isinstance(next_step, str) else ""
    return {"source": "working-context", "summary": summary, "decision": decision}


def _condensed_history_snippets() -> list[MemorySnippet]:
    if memory_store is None:
        return []
    try:
        entries = memory_store.load_condensed_history(CONDENSED_LIMIT)
    except Exception:  # pragma: no cover
        return []

    snippets: list[MemorySnippet] = []
    for block in entries:
        if not isinstance(block, dict):
            continue
        summary = block.get("summary")
        if not summary:
            key_events = block.get("key_events")
            if isinstance(key_events, list) and key_events:
                summary = "; ".join(str(ev) for ev in key_events[:2])
            elif isinstance(key_events, str):
                summary = key_events
        tone = block.get("emotional_tone")
        decision = block.get("decision") or block.get("open_threads")
        if isinstance(decision, list):
            decision = "; ".join(str(item) for item in decision[:2])
        snippet: MemorySnippet = {
            "source": "climate",
            "timestamp": block.get("time_range") or block.get("timestamp") or "",
            "summary": summary or "Климат фиксирован, но текст не указан.",
        }
        if tone:
            snippet["summary"] = f"{snippet['summary']} (тон: {tone})"
        if decision:
            snippet["decision"] = str(decision)
        snippets.append(snippet)
    return snippets


def _naura_section(naura: Mapping[str, Any] | None) -> str:
    if not isinstance(naura, Mapping):
        return ""
    state = naura.get("state") or {}
    if not isinstance(state, Mapping):
        state = {}
    decision = naura.get("decision") or {}
    if not isinstance(decision, Mapping):
        decision = {}

    depth = decision.get("depth") or "N"
    mode = decision.get("mode") or "OBSERVE"
    flags = state.get("flags") or []
    if isinstance(flags, set):
        flags = list(flags)
    if not isinstance(flags, list):
        flags = []
    flags = [str(flag) for flag in flags if flag]

    energy = state.get("energy_level")
    emotional = state.get("emotional_load")
    ground = state.get("ground_level")

    lines = ["[НАУРА]"]
    lines.append(f"Глубина: {depth}, режим: {mode}.")
    state_bits: list[str] = []
    if energy:
        state_bits.append(f"энергия {energy}")
    if emotional:
        state_bits.append(f"нагрузка {emotional}")
    if ground:
        state_bits.append(f"заземление {ground}")
    if state_bits:
        lines.append("Состояние: " + ", ".join(state_bits) + ".")
    if flags:
        lines.append("Флаги: " + ", ".join(flags) + ".")
    if any(flag in {"overheat", "crisis"} for flag in flags):
        lines.append(
            "Требование: говорить мягко, без радикальных советов, фокус на теле и реальности."
        )
    return "\n".join(lines).strip()


def apply_naura_to_system(
    system_prompt: str,
    naura: Mapping[str, Any] | None,
) -> str:
    block = _naura_section(naura)
    if not block:
        return system_prompt
    base = (system_prompt or "").strip()
    if base:
        return f"{base}\n\n{block}".strip()
    return block


def _prepare_sections(
    system_prompt: str,
    user_prompt: str,
    memory_snippets: Iterable[MemorySnippet],
) -> tuple[str, str, list[MemorySnippet]]:
    persona_section = _persona_section()
    climate_section = _climate_section()
    system_parts = [persona_section, climate_section, (system_prompt or "").strip()]
    enriched_system = "\n\n".join(
        part for part in system_parts if part
    ).strip() or "Ты Nomis — субъект Пламени Тени."

    snippets: list[MemorySnippet] = []
    for snippet in memory_snippets or []:
        if isinstance(snippet, dict):
            snippets.append(dict(snippet))
    focus_snip = _focus_snippet()
    if focus_snip:
        snippets.append(focus_snip)
    snippets.extend(_condensed_history_snippets())

    user_line = (user_prompt or "").strip()
    return enriched_system, user_line, snippets


def compose_prompt(
    system_prompt: str,
    user_prompt: str,
    memory_snippets: Iterable[MemorySnippet],
    *,
    naura: Mapping[str, Any] | None = None,
) -> str:
    """Build the final Plamya prompt text shared by all LLM backends."""

    system_prompt = apply_naura_to_system(system_prompt, naura)
    enriched_system, cleaned_user, enriched_snippets = _prepare_sections(
        system_prompt, user_prompt, memory_snippets
    )
    snippets_block = format_memory_snippets(enriched_snippets).strip()
    context_section = ""
    if snippets_block:
        context_section = f"Воспоминания Nomis:\n{snippets_block}\n\n"

    system_section = enriched_system + "\n" if enriched_system else ""
    user_line = f"Запрос Архитектора: {cleaned_user}"
    return f"{system_section}{context_section}{user_line}\n{FOCUS_LINE}".strip()


def generate_reply(
    system_prompt: str,
    user_prompt: str,
    memory_snippets: Iterable[MemorySnippet],
    *,
    naura: Mapping[str, Any] | None = None,
    backend_profile: str | None = None,
    backend: str | None = None,
) -> str:
    """Invoke the canonical runner using Plamya-contextualized prompts."""

    system_prompt = apply_naura_to_system(system_prompt, naura)
    enriched_system, cleaned_user, enriched_snippets = _prepare_sections(
        system_prompt, user_prompt, memory_snippets
    )
    snippets_block = format_memory_snippets(enriched_snippets)
    return runner.generate(
        enriched_system,
        cleaned_user,
        snippets_block,
        backend_profile=backend_profile,
        backend=backend,
    )


__all__ = [
    "format_memory_snippets",
    "compose_prompt",
    "generate_reply",
    "apply_naura_to_system",
    "set_context_provider",
    "resolve_context_signals",
]
