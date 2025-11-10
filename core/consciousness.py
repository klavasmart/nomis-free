"""High-level consciousness orchestration for Nomis."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from .dna import DNAConfig, LayerConfig, load_dna
from .nervous_system import NervousSystem

MemorySnippets = Iterable[dict[str, Any]]
SystemPromptBuilder = Callable[[], str]
ResponseGenerator = Callable[[str, str, MemorySnippets], str]
MemoryProvider = Callable[[], MemorySnippets]


@dataclass
class ConsciousnessResult:
    response: str
    route: dict[str, Any]
    ensembles: dict[str, Any]
    reflection: dict[str, Any]


class StimulusRouter:
    """Simple heuristic router deciding which layer should answer."""

    def __init__(self, dna: DNAConfig) -> None:
        self._dna = dna

    def classify(self, stimulus: str, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        text = (stimulus or "").strip()
        if not text:
            return {
                "layer": "base",
                "tags": ("empty",),
                "archetype_bias": self._dna.archetype_bias(),
            }

        words = len(text.split())
        questions = text.count("?")
        meta_intent = (meta or {}).get("intent", "")
        is_analysis = meta_intent in {"analysis", "diagnostic"}
        has_trigger_word = any(
            token in text.lower() for token in ("проанализируй", "объясни", "разбери")
        )

        layer = "base"
        tags: list[str] = []
        if words > 120 or questions > 1 or is_analysis or has_trigger_word:
            layer = "reflective"
            tags.append("deep-thought")
        else:
            tags.append("fast-path")

        if meta and meta.get("priority") == "high":
            tags.append("priority")

        return {
            "layer": layer,
            "tags": tuple(tags),
            "archetype_bias": self._dna.archetype_bias(),
        }


class ConsciousnessModule:
    """Coordinates routing, ensemble activation, synthesis, and reflection."""

    def __init__(
        self,
        *,
        dna: DNAConfig | None = None,
        memory_provider: MemoryProvider | None = None,
        system_prompt_builder: SystemPromptBuilder | None = None,
        response_generator: ResponseGenerator | None = None,
        nervous_system: NervousSystem | None = None,
    ) -> None:
        self._dna = dna or load_dna()
        self._memory_provider = memory_provider or (lambda: [])
        self._system_prompt_builder = system_prompt_builder or (lambda: "")
        if response_generator is None:
            raise ValueError(
                "ConsciousnessModule requires a response generator callable")
        self._response_generator = response_generator
        self._nervous_system = nervous_system or NervousSystem(self._dna)
        self._router = StimulusRouter(self._dna)

    def process(self, stimulus: str, *, meta: dict[str, Any] | None = None) -> ConsciousnessResult:
        route = self._router.classify(stimulus, meta)
        ensembles = self._activate_ensembles(stimulus, route)
        response = self._synthesize_response(stimulus, route, ensembles)
        reflection = self._reflect_on_process(
            stimulus, response, route, ensembles)
        return ConsciousnessResult(
            response=response, route=route, ensembles=ensembles, reflection=reflection
        )

    # ------------------------------------------------------------------
    def _activate_ensembles(self, stimulus: str, route: dict[str, Any]) -> dict[str, Any]:
        snippets = list(self._memory_provider())
        layer_name = route.get("layer", "base")
        layer_cfg = self._dna.layer(layer_name, default="base")

        if layer_name == "base" and len(snippets) > 3:
            snippets = snippets[-3:]

        return {
            "stimulus": stimulus,
            "memory_snippets": snippets,
            "layer_config": layer_cfg,
            "system_prompt": self._system_prompt_builder(),
            "archetype_bias": route.get("archetype_bias", {}),
        }

    def _synthesize_response(
        self, stimulus: str, route: dict[str, Any], ensembles: dict[str, Any]
    ) -> str:
        layer_cfg: LayerConfig = ensembles["layer_config"]
        style = layer_cfg.style.strip()
        user_prompt = stimulus.strip()
        if style:
            user_prompt = f"{style}\n\n{user_prompt}".strip()

        response = self._response_generator(
            ensembles["system_prompt"],
            user_prompt,
            ensembles["memory_snippets"],
        )
        return response.strip()

    def _reflect_on_process(
        self,
        stimulus: str,
        response: str,
        route: dict[str, Any],
        ensembles: dict[str, Any],
    ) -> dict[str, Any]:
        if not self._dna.self_awareness.enabled:
            return {}

        layer = route.get("layer", "base")
        snippets_used = len(list(ensembles.get("memory_snippets", [])))
        reflection = {
            "layer": layer,
            "snippets_used": snippets_used,
            "archetype_bias": route.get("archetype_bias", {}),
            "stimulus_preview": stimulus[:120],
            "response_preview": response[:160],
        }
        self._nervous_system.emit(
            "reflection.completed",
            payload=reflection,
            tags=(layer,),
        )
        return reflection


__all__ = ["ConsciousnessModule", "ConsciousnessResult", "StimulusRouter"]
