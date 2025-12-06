"""Autonomous brain orchestrating Nomis reasoning, memory, and reflection."""

from __future__ import annotations

import importlib
import json
import logging
import os
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import subject_adapter
from .consciousness import ConsciousnessModule, ConsciousnessResult
from .dna import DNAConfig, load_dna
from .identity import build_system_prompt, load_identity
from .memory import Memory, MemoryItem
from .nervous_system import NervousSystem
from .summarizer import Summarizer


def _safe_int(value: str | None, *, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _safe_bool(value: str | None, *, default: bool | None = None) -> bool | None:
    if value is None or value == "":
        return default
    lowered = value.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    return default


try:  # optional HTTP client for remote LLM fallbacks
    import httpx  # type: ignore
except Exception:  # pragma: no cover - deploys may omit httpx
    httpx = None  # type: ignore

try:  # Optional runtime dependency for simplified Nomis brain
    from memory import store as memory_store
except Exception:  # pragma: no cover - keep legacy brain usable without new store
    memory_store = None  # type: ignore

try:
    from llm_engine.runner import generate as llm_generate
except Exception:  # pragma: no cover - allow operation without LLM runner
    llm_generate = None  # type: ignore

try:
    from llama_cpp import Llama  # type: ignore
except Exception:  # pragma: no cover - llama_cpp may be absent in lightweight envs
    Llama = None  # type: ignore

try:
    from core.tools.linguist_hook import linguist_on_user_message
except Exception:  # pragma: no cover - linguist facets are optional in some bundles
    linguist_on_user_message = None  # type: ignore


_LOG = logging.getLogger(__name__)
_LOGGER = logging.getLogger("nomis.brain")


class Brain:
    """Reasoning loop that binds the active LLM with long-term memory."""

    def __init__(
        self,
        model_path: str | Path | None = None,
        *,
        memory: Memory | None = None,
        summary_interval: int | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        layer: str = "base",
    ) -> None:
        self.model_path = Path(model_path or "models/active/current.gguf")
        self.memory = memory or Memory()
        self.identity = load_identity()
        self.dna: DNAConfig = load_dna()
        layer_cfg = self.dna.layer(layer, default="base")

        self.temperature = temperature if temperature is not None else layer_cfg.temperature
        self.max_tokens = max_tokens if max_tokens is not None else layer_cfg.max_tokens
        self.summary_interval = (
            summary_interval if summary_interval is not None else layer_cfg.summary_interval
        )
        self.layer = layer
        self._interaction_counter = 0
        self._active_context_signals: Mapping[str, Any] | None = None
        self._active_context_snippets: list[dict[str, Any]] = []
        self._active_context_citations: list[dict[str, Any]] = []
        self._active_context_overview: dict[str, Any] | None = None

        self._llm = self._load_model()
        self._system_prompt = build_system_prompt(self.identity)
        self._summarizer = Summarizer(self._llm)

    # ------------------------------------------------------------------
    # Public API
    def ask(self, query: str, *, meta: dict[str, str] | None = None) -> str:
        query = (query or "").strip()
        if not query:
            raise ValueError("Query must be a non-empty string")

        _LOG.debug("Brain.ask: %s", query)

        try:
            self.memory.add("user", query, meta)
        except RuntimeError as exc:
            _LOG.warning("Memory write failed (read-only mode?): %s", exc)

        context = self.memory.search(query, top_k=5)
        answer = self._generate_response(query, context)

        try:
            self.memory.add("assistant", answer)
        except RuntimeError as exc:
            _LOG.warning("Memory write failed (read-only mode?): %s", exc)

        self._after_interaction()
        return answer

    def stream(self, query: str, *, meta: dict[str, str] | None = None) -> Iterator[str]:
        query = (query or "").strip()
        if not query:
            raise ValueError("Query must be a non-empty string")

        _LOG.debug("Brain.stream: %s", query)

        try:
            self.memory.add("user", query, meta)
        except RuntimeError as exc:
            _LOG.warning("Memory write failed (read-only mode?): %s", exc)

        context = self.memory.search(query, top_k=5)
        context_block = self._format_context(context)
        buffer: list[str] = []

        for chunk in self._stream_generate(query, context_block):
            if not chunk:
                continue
            buffer.append(chunk)
            yield chunk

        answer = "".join(buffer).strip()
        if not answer:
            answer = self._fallback_answer(query, context_block)

        try:
            self.memory.add("assistant", answer)
        except RuntimeError as exc:
            _LOG.warning("Memory write failed (read-only mode?): %s", exc)

        self._after_interaction()

    # ------------------------------------------------------------------
    # Internal helpers
    def _after_interaction(self) -> None:
        self._interaction_counter += 1
        if self.summary_interval and self._interaction_counter % self.summary_interval == 0:
            self._reflect()

    def _generate_response(self, query: str, context: Iterable[MemoryItem]) -> str:
        context_block = self._format_context(context)

        if self._llm is None:
            return self._fallback_answer(query, context_block)

        user_prompt = self._build_user_prompt(query, context_block)
        messages = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        try:
            response = self._llm.create_chat_completion(  # type: ignore[attr-defined]
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            answer = response["choices"][0]["message"]["content"].strip()
            if not answer:
                raise ValueError("empty model answer")
            return answer
        except Exception as exc:
            _LOG.exception(
                "LLM call failed, falling back to heuristic response: %s", exc)
            return self._fallback_answer(query, context_block)

    def _stream_generate(self, query: str, context_block: str) -> Iterator[str]:
        if self._llm is None:
            yield self._fallback_answer(query, context_block)
            return

        user_prompt = self._build_user_prompt(query, context_block)
        messages = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        try:
            stream = self._llm.create_chat_completion(  # type: ignore[attr-defined]
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                stream=True,
            )
            for chunk in stream:
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                content = delta.get("content")
                if content:
                    yield content
        except Exception as exc:
            _LOG.exception("LLM streaming failed, using fallback: %s", exc)
            yield self._fallback_answer(query, context_block)

    def _fallback_answer(self, query: str, context_block: str) -> str:
        if context_block:
            return (
                "[off-line] У меня нет доступа к модели, но я помню следующее: "
                f"{context_block}\n\nВопрос: {query}"
            )
        return (
            "[off-line] Модель недоступна. Зафиксировала вопрос и сохраню его для"
            " последующей обработки."
        )

    def _format_context(self, context: Iterable[MemoryItem]) -> str:
        lines = []
        for item in context:
            meta_src = item.meta.get("source") if item.meta else None
            prefix = f"{item.role}"
            if meta_src:
                prefix += f"[{meta_src}]"
            lines.append(f"{prefix}: {item.text}")
        return "\n".join(lines)

    def _build_user_prompt(self, query: str, context_block: str) -> str:
        if not context_block:
            return query
        return (
            f"Контекст из памяти:\n{context_block}\n\nОтветь коротко и по делу.\n\nЗапрос: {query}"
        )

    def _reflect(self) -> None:
        recent = self.memory.recent(limit=20)
        fragments = [item.text for item in recent if item.role != "summary"]
        summary = self._summarizer.summarize(fragments)
        if summary:
            try:
                self.memory.add("summary", summary, {"source": "reflection"})
            except RuntimeError as exc:
                _LOG.warning("Memory write failed during reflection: %s", exc)

    def _load_model(self):
        if Llama is None:
            _LOG.warning("llama_cpp not available; operating in fallback mode")
            return None

        if not self.model_path.exists():
            _LOG.warning(
                "Model path %s does not exist; fallback mode", self.model_path)
            return None

        ctx = _safe_int(os.getenv("NOMIS_LLAMA_CTX")
                        or os.getenv("NOMIS_MODEL_CTX"), default=4096)
        batch = _safe_int(os.getenv("NOMIS_LLAMA_BATCH"), default=512)
        threads = _safe_int(os.getenv("NOMIS_LLAMA_THREADS"))
        use_mmap = _safe_bool(os.getenv("NOMIS_LLAMA_MMAP"), default=True)
        use_mlock = _safe_bool(os.getenv("NOMIS_LLAMA_MLOCK"))
        gpu_layers = _safe_int(os.getenv("NOMIS_LLAMA_GPU_LAYERS"))

        llama_kwargs = {
            "model_path": str(self.model_path),
            "n_ctx": ctx,
            "n_batch": batch,
            "use_mmap": use_mmap,
        }

        if threads is not None:
            llama_kwargs["n_threads"] = threads
        if use_mlock is not None:
            llama_kwargs["use_mlock"] = use_mlock
        if gpu_layers is not None:
            llama_kwargs["n_gpu_layers"] = gpu_layers

        try:
            return Llama(**llama_kwargs)
        except Exception as exc:
            _LOG.exception("Failed to load llama model: %s", exc)
            return None


class NomisBrain:
    """Lightweight brain that couples memory persistence with LLM generation."""

    def __init__(self) -> None:
        if memory_store is None:
            raise ImportError("memory.store module is required for NomisBrain")

        memory_store.ensure_memory_files()
        self.dna: DNAConfig = load_dna()
        limit_cfg = _safe_int(os.getenv("NOMIS_CONTINUUM_CACHE_LIMIT"), default=0)
        self._continuum_limit: int | None = (
            limit_cfg if limit_cfg and limit_cfg > 0 else None
        )
        focus_limit = _safe_int(os.getenv("NOMIS_FOCUS_MAX_BYTES"), default=1_000_000)
        self._focus_max_bytes: int | None = (
            focus_limit if focus_limit and focus_limit > 0 else None
        )
        self.nervous_system = NervousSystem(self.dna)

        self.persona = memory_store.load_identity()
        self.architect_profile = memory_store.load_architect_profile()
        self.focus = self._load_focus_snapshot()
        self.continuum = (
            memory_store.load_continuum(limit=self._continuum_limit)
            if self._continuum_limit
            else []
        )
        self.condensed_history = self._load_condensed_history()

        self._style_hint: str = ""

        self._rebuild_consciousness()
        self.naura_context: dict[str, Any] | None = None
        self.backend_profile_hint: str | None = None
        self.backend_label_override: str | None = None

    def reload_memory(self) -> None:
        """Refresh cached memory snapshots from disk."""

        self.persona = memory_store.load_identity()
        self.architect_profile = memory_store.load_architect_profile()
        self.focus = self._load_focus_snapshot()
        self.continuum = (
            memory_store.load_continuum(limit=self._continuum_limit)
            if self._continuum_limit
            else []
        )
        self.condensed_history = self._load_condensed_history()

        updated_dna = load_dna(force_reload=True)
        if updated_dna != self.dna:
            self.dna = updated_dna
            self.nervous_system = NervousSystem(self.dna)
        self._rebuild_consciousness()

    def _generate_reply_httpx(
        self,
        system_prompt: str,
        user_prompt: str,
        memory_snippets: Iterable[dict[str, Any]],
        naura: dict[str, Any] | None = None,
    ) -> str:
        """Call an OpenAI-compatible `/chat/completions` endpoint via httpx."""

        if httpx is None:
            raise RuntimeError(
                "httpx client is not available for remote LLM calls")

        url = os.getenv("LLM_URL", "http://127.0.0.1:8088/v1").rstrip("/")
        model = os.getenv("NOMIS_MODEL", "nomis")

        snippets = self._prepare_snippets(memory_snippets)
        snippets_text = self._format_snippets(snippets)

        user_message = user_prompt
        if snippets_text:
            user_message = f"(Контекст:\n{snippets_text})\n\n{user_prompt}".strip(
            )

        if naura:
            system_prompt = subject_adapter.apply_naura_to_system(system_prompt, naura)

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "temperature": getattr(self, "temperature", 0.7),
            "max_tokens": getattr(self, "max_tokens", 512),
            "stream": False,
        }

        timeout = float(os.getenv("NOMIS_HTTPX_TIMEOUT", "30"))
        with httpx.Client(timeout=timeout) as client:
            response = client.post(f"{url}/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()
            message = (data.get("choices") or [{}])[0].get("message", {})
            content = (message.get("content") or "").strip()
            if not content:
                raise RuntimeError("empty content returned from remote LLM")
            return content

    def _rebuild_consciousness(self) -> None:
        self.consciousness = ConsciousnessModule(
            dna=self.dna,
            memory_provider=self._select_memory_snippets,
            system_prompt_builder=self._build_system_prompt,
            response_generator=lambda system_prompt,
            user_prompt,
            memory_snippets: self._generate_reply2(
                system_prompt,
                user_prompt,
                memory_snippets,
            ),
            nervous_system=self.nervous_system,
        )

    def think(self, prompt: str, *, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        """Generate a Nomis-styled reply and draft continuum entry."""

        prompt = (prompt or "").strip()
        if not prompt:
            raise ValueError("Prompt must not be empty")

        self.reload_memory()
        meta_payload = dict(meta or {})
        intent = meta_payload.get("intent", "dialogue")
        self._prepare_context_from_meta(meta_payload)

        self._style_hint = self._compute_style_hint(prompt, meta_payload)

        result: ConsciousnessResult = self.consciousness.process(
            prompt, meta=meta_payload)
        try:
            _LOGGER.info(
                "nomis_event",
                extra={
                    "event": "brain.route",
                    "route": result.route,
                    "reflection": result.reflection,
                    "layer": result.route.get("layer") if isinstance(result.route, dict) else None,
                },
            )
        except Exception:
            pass
        reply = result.response

        continuum_entry = {
            "source": "Nomis",
            "summary": reply,
            "intent": intent,
            "decision": self._derive_decision(reply),
            "meta": {
                "route": result.route,
                "ensembles": {
                    "layer": result.route.get("layer"),
                    "snippets": result.ensembles.get("memory_snippets", []),
                },
                "reflection": result.reflection,
            },
        }
        context_meta = None
        if self._active_context_overview or self._active_context_citations:
            context_meta = dict(self._active_context_overview or {})
            context_meta["citations"] = list(self._active_context_citations)
            continuum_entry["meta"]["context"] = context_meta

        return {
            "text": reply,
            "response": reply,
            "continuum_entry": continuum_entry,
            "route": result.route,
            "reflection": result.reflection,
            "context": context_meta,
        }

    def __call__(self, text: str, trace: bool = False):
        return self.think(text, meta={"intent": "dialogue", "trace": bool(trace)})

    def chat(self, text: str, trace: bool = False):
        return self.think(text, meta={"intent": "dialogue", "trace": bool(trace)})

    def converse(self, text: str, trace: bool = False):
        return self.think(text, meta={"intent": "dialogue", "trace": bool(trace)})

    def reflect(self) -> dict[str, Any]:
        """Produce a self-reflection summary ready for the continuum."""

        self.reload_memory()
        focus = self.focus if isinstance(self.focus, dict) else {}
        last_decision = self.continuum[-1] if self.continuum else (self._focus_entry() or {})

        reflection_prompt = (
            "Сформулируй короткую рефлексию от лица Nomis: какая моя текущая роль,"  # noqa: E501
            " соответствует ли поведение целям, что стоит удерживать в фокусе."
        )

        system_prompt = self._build_system_prompt()
        snippets = [last_decision] if last_decision else []
        narrative = self._generate_reply(
            system_prompt, reflection_prompt, snippets)

        continuum_entry = {
            "source": "Nomis",
            "summary": narrative,
            "intent": "self-reflection",
            "decision": focus.get("next_step"),
        }

        return {"reflection": narrative, "continuum_entry": continuum_entry}

    def _select_memory_snippets(self) -> list[dict[str, Any]]:
        snippets: list[dict[str, Any]] = []

        for block in self.condensed_history[-2:]:
            summary = self._format_condensed_block(block)
            snippets.append(
                {
                    "source": "condensed",
                    "summary": summary,
                    "intent": "condensed-memory",
                    "decision": ", ".join(block.get("open_threads", []))
                    if isinstance(block.get("open_threads"), list)
                    else "",
                    "timestamp": block.get("timestamp") or block.get("condensed_at"),
                }
            )

        tail = self.continuum[-5:] if self.continuum else []
        focus_entry = self._focus_entry()
        if focus_entry:
            tail = tail + [focus_entry]
        context = list(self._active_context_snippets)
        return snippets + context + tail

    def _prepare_context_from_meta(self, meta: Mapping[str, Any]) -> None:
        signals = meta.get("context")
        if not signals:
            self._active_context_signals = None
            self._active_context_snippets = []
            self._active_context_citations = []
            self._active_context_overview = None
            return
        snippets, citations = subject_adapter.resolve_context_signals(signals)
        self._active_context_signals = signals
        self._active_context_snippets = snippets
        self._active_context_citations = citations
        self._active_context_overview = self._summarize_context(signals, snippets, citations)

    def _summarize_context(
        self,
        signals: Mapping[str, Any],
        snippets: Sequence[dict[str, Any]],
        citations: Sequence[dict[str, Any]],
    ) -> dict[str, Any]:
        summary: dict[str, Any] = {}
        retrieve_query = str(signals.get("retrieve_query") or "").strip()
        if retrieve_query:
            summary["retrieve_query"] = retrieve_query
        rag_mode = str(signals.get("rag_mode") or "auto").strip().lower()
        summary["rag_mode"] = rag_mode
        if signals.get("rag_limit") is not None:
            try:
                summary["rag_limit"] = int(signals.get("rag_limit"))
            except (TypeError, ValueError):
                pass
        attachments = [att for att in signals.get("attachments") or [] if isinstance(att, Mapping)]
        if attachments:
            summary["attachments"] = len(attachments)

        sources = Counter()
        for snippet in snippets:
            source = str(snippet.get("source") or "context").lower()
            if source.startswith("working") or source == "focus":
                sources["working_context"] += 1
            elif source.startswith("condensed"):
                sources["condensed_history"] += 1
            elif source.startswith("rag"):
                sources["files"] += 1
            else:
                sources["other"] += 1
        if citations:
            sources["files"] += len(citations)
        summary["sources"] = dict(sources)
        summary["total_chunks"] = sum(sources.values())
        if citations:
            summary["chunks"] = [
                {
                    "index": ref.get("index"),
                    "chunk_id": ref.get("chunk_id"),
                    "file_id": ref.get("file_id"),
                    "filename": ref.get("filename"),
                    "score": ref.get("score"),
                }
                for ref in citations
            ]
        return summary

    def _load_condensed_history(self, limit: int = 2) -> list[dict[str, Any]]:
        if memory_store is None:
            return []
        path = memory_store.MEMORY_ROOT / "condensed_history.jsonl"
        if not path.exists():
            return []
        records: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return records[-limit:]

    def _focus_entry(self) -> dict[str, Any] | None:
        if isinstance(self.focus, dict) and self.focus:
            return {
                "source": "focus",
                "summary": json.dumps(self.focus, ensure_ascii=False),
                "intent": "working-context",
                "decision": self.focus.get("next_step"),
            }
        return None

    def _load_focus_snapshot(self) -> dict[str, Any]:
        if self._focus_max_bytes:
            try:
                size = memory_store.WORKING_CONTEXT_PATH.stat().st_size
            except FileNotFoundError:
                size = 0
            except OSError as exc:
                _LOGGER.warning("Failed to stat working_context.json: %s", exc)
                size = 0
            if size > self._focus_max_bytes:
                mb = size / (1024 * 1024)
                _LOGGER.warning(
                    "working_context.json is %.1f MiB (> limit %s); returning placeholder",
                    mb,
                    self._focus_max_bytes,
                )
                return {
                    "focus": f"Контекст переполнен (≈{mb:.1f} MiB).",
                    "next_step": (
                        "Очисти memory/working_context.json или пересохрани фокус,"
                        " чтобы вернуть нормальную работу."
                    ),
                }
        return memory_store.load_working_context()

    @staticmethod
    def _format_condensed_block(block: dict[str, Any]) -> str:
        time_range = block.get("time_range") or "неизвестный период"
        key_events = block.get("key_events") or []
        tone = block.get("emotional_tone") or "тон не указан"
        threads = block.get("open_threads") or []
        key_line = "; ".join(key_events[:3]) if isinstance(
            key_events, list) else str(key_events)
        thread_line = "; ".join(threads[:3]) if isinstance(
            threads, list) else str(threads)
        return (
            f"Конденсат {time_range}. События: {key_line}. Тон: {tone}."
            f" Открытые нити: {thread_line}."
        )

    def _build_system_prompt(self) -> str:
        persona = self.persona.get("self", {})
        identity = persona.get("identity", "Nomis")
        role = persona.get("role", "персональный помощник")
        values = persona.get("values") or []
        voice = persona.get("voice", "тёплый и осознанный")
        principles = ", ".join(values) if isinstance(values, list) else values

        architect = self.architect_profile or {}
        designation = architect.get("designation", "Архитектор")
        name_public = architect.get("name_public")
        status = architect.get("status_for_nomis", "")
        protocol = architect.get("protocol_of_address") or []
        expectations = architect.get("core_expectations") or []

        architect_line = f"Перед тобой {designation}"
        if name_public:
            architect_line += f" {name_public}"
        architect_line += "."
        if status:
            architect_line += f" {status}."

        address_line = f"Обращайся: {', '.join(protocol)}." if protocol else ""
        expectation_line = (
            "Ожидания Архитектора: " + \
                "; ".join(expectations) + "." if expectations else ""
        )

        bias_line = ""
        try:
            weights = self.dna.archetype_bias()
            if weights:
                formatted = ", ".join(
                    f"{name}: {weight:.2f}" for name, weight in weights.items())
                bias_line = f"Баланс архетипов: {formatted}."
        except Exception:
            bias_line = ""

        style_line = getattr(self, "_style_hint", "").strip()

        return " ".join(
            part
            for part in [
                f"Ты {identity}, {role}. Держи голос {voice}.",
                f"Принципы: {principles}." if principles else "",
                architect_line,
                address_line,
                expectation_line,
                "Поддерживай непрерывность личности и память.",
                bias_line,
                style_line,
            ]
            if part
        )

    def _default_user_label(self) -> str:
        profile = self.architect_profile or {}
        if isinstance(profile, dict):
            name = profile.get("name_public") or profile.get("designation")
            if name:
                return str(name)
        return "architect"

    def _compute_style_hint(self, user_text: str, meta: dict[str, Any]) -> str:
        text = (user_text or "").strip()
        if not text or linguist_on_user_message is None:
            return ""

        user_id = meta.get("user_id")
        if user_id is None or str(user_id).strip() == "":
            user_id = self._default_user_label()
        else:
            user_id = str(user_id).strip()

        if not user_id:
            return ""

        try:
            hint = linguist_on_user_message(user_id, text)
        except Exception as exc:  # pragma: no cover - heuristics should not fail request
            _LOGGER.warning("linguist_on_user_message failed: %s", exc)
            return ""
        return (hint or "").strip()

    def _prepare_snippets(
        self, memory_snippets: Iterable[dict[str, Any]] | None, *, limit: int = 6
    ) -> list[dict[str, Any]]:
        """Normalize and trim memory snippets for prompt construction."""

        snippets: list[dict[str, Any]] = []
        for raw in memory_snippets or []:
            if not isinstance(raw, dict):
                snippets.append({"source": "context", "summary": str(raw)})
                continue

            summary = str(raw.get("summary", ""))
            summary = summary.replace("\\n", "\n").replace("\\\\", "\\")
            if len(summary) > 320:
                summary = summary[:320].rstrip() + "…"

            snippet = {
                "timestamp": raw.get("timestamp") or raw.get("created_at") or "",
                "source": raw.get("source") or raw.get("role") or "context",
                "summary": summary,
            }
            decision = raw.get("decision") or raw.get("intent")
            if isinstance(decision, str) and decision.strip():
                snippet["decision"] = decision.strip()
            snippets.append(snippet)

            if len(snippets) >= limit:
                break

        return snippets

    def _format_snippets(self, snippets: Iterable[dict[str, Any]]) -> str:
        return subject_adapter.format_memory_snippets(snippets)

    @staticmethod
    def _ensure_runner_backend() -> str | None:
        backend = os.getenv("NOMIS_LLM_BACKEND")
        if backend:
            return backend

        http_backend = "llm_engine.http_backend.HTTPBackend"
        module_path, _, class_name = http_backend.rpartition(".")
        try:
            module = importlib.import_module(module_path)
            getattr(module, class_name)
        except Exception:
            return None

        os.environ["NOMIS_LLM_BACKEND"] = http_backend
        return http_backend


    def _generate_reply(
        self,
        system_prompt: str,
        user_prompt: str,
        memory_snippets: Iterable[dict[str, Any]],
    ) -> str:
        snippets = self._prepare_snippets(memory_snippets)
        naura_ctx = getattr(self, "naura_context", None)

        try:
            runner_backend = self._ensure_runner_backend()
            if runner_backend and llm_generate:
                try:
                    return subject_adapter.generate_reply(
                        system_prompt,
                        user_prompt,
                        snippets,
                        naura=naura_ctx,
                        backend_profile=getattr(self, "backend_profile_hint", None),
                        backend=getattr(self, "backend_label_override", None),
                    )
                except Exception as exc:  # pragma: no cover - logging only
                    _LOG.debug(
                        "subject_adapter runner call failed: %s", exc, exc_info=True
                    )

            if httpx is not None:
                try:
                    return self._generate_reply_httpx(
                        system_prompt, user_prompt, snippets, naura_ctx
                    )
                except Exception as exc:  # pragma: no cover - logging only
                    _LOG.debug("HTTP fallback failed: %s", exc, exc_info=True)

            snippets_text = self._format_snippets(snippets)
            return (
                f"(Контекст: {snippets_text or 'нет значимых записей'}). "
                f"Nomis отвечает осознанно: {user_prompt.strip()}"
            )
        finally:
            self.naura_context = None
            self.backend_label_override = None

    def _generate_reply2(
        self,
        system_prompt: str,
        user_prompt: str,
        memory_snippets: Iterable[dict[str, Any]],
    ) -> str:
        """Compatibility alias delegating to ``_generate_reply``."""

        return self._generate_reply(system_prompt, user_prompt, memory_snippets)

    @staticmethod
    def _derive_decision(reply: str) -> str:
        if "следующий шаг" in reply.lower():
            return reply
        return "сохранять курс и поддерживать архитектора"


__all__ = ["Brain", "NomisBrain"]
