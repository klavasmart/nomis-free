"""Minimal mind-loop shims used by the API layer.

The historical implementation lives in legacy Nomis-Core.  The FastAPI stack
only needs a lightweight observer that enriches `metadata` with predictable
fields so downstream components (continuum logging, pattern_patch injector,
House stats) continue to work.  This module intentionally keeps logic simple
and deterministic — it provides the hooks expected by tests and production
telemetry without depending on heavy organism code.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass
class Observation:
    density: str
    focus: str
    tone: str
    meta_level: bool


@dataclass
class Interpretation:
    frame_name: str
    user_intent: str


@dataclass
class Patch:
    pattern_name: str
    micro_action: Optional[str] = None
    auto_thought: Optional[str] = None
    patch_thought: Optional[str] = None


@dataclass
class MindLoopResult:
    observation: Observation
    interpretation: Interpretation
    patch: Optional[Patch]
    scroll: str

    def to_payload(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "observation": asdict(self.observation),
            "interpretation": asdict(self.interpretation),
            "scroll": self.scroll,
        }
        if self.patch is not None:
            payload["patch"] = asdict(self.patch)
        else:
            payload["patch"] = {}
        return payload


class MindLoop:
    """Heuristic observer used by Nomis-Web."""

    def process(
        self,
        prompt: str | None,
        extras: Dict[str, Any] | None,
        raw_text: str,
    ) -> MindLoopResult:
        lowered = raw_text.lower()
        prompt = (prompt or "").lower()
        words = raw_text.split()
        density = self._detect_density(words)
        focus = self._detect_focus(lowered, density)
        tone = self._detect_tone(lowered)
        meta_level = bool((extras or {}).get("meta_mode")) or self._looks_meta(lowered)

        patch: Optional[Patch] = None
        if density == "dense" and meta_level:
            patch = Patch(
                pattern_name="overdense_meta",
                micro_action="сжать мысль до одного конкретного шага",
                auto_thought="мысли слишком расплывчаты",
            )
        elif self._sounds_over_serious(lowered, prompt):
            patch = Patch(
                pattern_name="over_serious",
                micro_action="подчеркнуть поддержку и ясность",
                auto_thought="напряжение заметно, стоит смягчить",
            )

        observation = Observation(
            density=density,
            focus=focus,
            tone=tone,
            meta_level=meta_level,
        )
        interpretation = Interpretation(
            frame_name=self._select_frame_name(patch, focus),
            user_intent=build_user_intent_from_nomis_extras(extras or {})
            or (prompt or "dialogue"),
        )
        scroll = "мини-свиток участия mind-loop"
        return MindLoopResult(
            observation=observation,
            interpretation=interpretation,
            patch=patch,
            scroll=scroll,
        )

    @staticmethod
    def _detect_density(words: list[str]) -> str:
        length = len(words)
        if length > 120:
            return "dense"
        if length < 20:
            return "light"
        return "normal"

    @staticmethod
    def _detect_focus(lowered: str, density: str) -> str:
        if any(keyword in lowered for keyword in ("код", "функ", "endpoint")):
            return "practical"
        if density == "dense" or "онтолог" in lowered or "мета" in lowered:
            return "meta"
        return "dialogue"

    @staticmethod
    def _detect_tone(lowered: str) -> str:
        if "спокой" in lowered or "мяг" in lowered:
            return "calm"
        if any(token in lowered for token in ("тревож", "тяжел", "паник")):
            return "tense"
        return "neutral"

    @staticmethod
    def _looks_meta(lowered: str) -> bool:
        return (
            "мета" in lowered
            or "онтолог" in lowered
            or "спокой" in lowered
            or "заверша" in lowered
        )

    @staticmethod
    def _sounds_over_serious(lowered: str, prompt: str) -> bool:
        indicators = ("тревож", "тяжел", "паник", "устал")
        return any(x in lowered for x in indicators) or "помоги" in prompt

    @staticmethod
    def _select_frame_name(patch: Optional[Patch], focus: str) -> str:
        if patch and patch.pattern_name == "over_serious":
            return "supportive_clarity"
        if focus == "meta":
            return "meta_reflection"
        if focus == "practical":
            return "practical_guidance"
        return "dialogue_presence"


def build_user_intent_from_nomis_extras(extras: Dict[str, Any] | None) -> str:
    if not extras:
        return ""
    bits: list[str] = []
    intent_pred = extras.get("intent_prediction")
    if isinstance(intent_pred, dict):
        for key in ("actual_intent", "expected_intent"):
            value = intent_pred.get(key)
            if value:
                bits.append(str(value))
    reflection = extras.get("reflection")
    if isinstance(reflection, dict):
        preview = reflection.get("stimulus_preview")
        if preview:
            bits.append(str(preview))
    context = extras.get("context")
    if isinstance(context, dict):
        rag_mode = context.get("rag_mode")
        if rag_mode:
            bits.append(f"rag:{rag_mode}")
    return " | ".join(bits)


def attach_mind_loop_to_metadata(metadata: Dict[str, Any], raw_text: str) -> None:
    if not isinstance(metadata, dict):
        return
    extras = metadata.setdefault("nomis_extras", {})
    if not isinstance(extras, dict):
        extras = {}
        metadata["nomis_extras"] = extras
    loop = MindLoop()
    intent_hint = build_user_intent_from_nomis_extras(extras) or (
        extras.get("intent_prediction", {}) if isinstance(extras, dict) else {}
    )
    if isinstance(intent_hint, dict):
        intent_text = intent_hint.get("expected_intent") or "dialogue"
    else:
        intent_text = intent_hint
    result = loop.process(intent_text, extras, raw_text)
    extras["mind_loop"] = result.to_payload()
    extras.setdefault("confidence", {}).setdefault("mind_loop", 0.7)


__all__ = [
    "MindLoop",
    "MindLoopResult",
    "attach_mind_loop_to_metadata",
    "build_user_intent_from_nomis_extras",
]
