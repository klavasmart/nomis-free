"""Utilities for loading and working with the organism DNA configuration."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:  # Optional dependency, but present in full Nomis environment
    import yaml  # type: ignore
except Exception as exc:  # pragma: no cover - allow running without PyYAML
    raise ImportError("PyYAML is required to load organism DNA") from exc


ROOT = Path(__file__).resolve().parents[1]
DNA_PATH = ROOT / "config" / "organism_dna.yaml"


@dataclass(frozen=True)
class MutationPolicy:
    allow: tuple[str, ...] = ("routing_thresholds",
                              "retriever_weights", "prompt_templates")
    deny: tuple[str, ...] = (
        "secrets", "network_policy", "data_retention_days")

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> MutationPolicy:
        if not payload:
            return cls()
        allow_iter = payload.get("allow") or []
        deny_iter = payload.get("deny") or []
        allow = tuple(str(item) for item in allow_iter if str(item).strip())
        deny = tuple(str(item) for item in deny_iter if str(item).strip())
        return cls(allow=allow or cls().allow, deny=deny or cls().deny)


@dataclass(frozen=True)
class RolloutPolicy:
    canary_percent: int = 10
    abort_on: tuple[str, ...] = (
        "fitness_drop_gt_10pct", "memory_incoherence_gt_15pct")

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> RolloutPolicy:
        if not payload:
            return cls()
        canary = int(payload.get("canary_percent") or cls().canary_percent)
        abort_iter = payload.get("abort_on") or []
        abort_on = tuple(str(item) for item in abort_iter if str(item).strip())
        return cls(canary_percent=max(canary, 0), abort_on=abort_on or cls().abort_on)


@dataclass(frozen=True)
class GeneticCode:
    learning_rate: str = "adaptive"
    memory_consolidation: str = "continuous"
    architecture_mutation: str = "gated"
    mutation_policy: MutationPolicy = field(default_factory=MutationPolicy)
    rollout: RolloutPolicy = field(default_factory=RolloutPolicy)

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> GeneticCode:
        if not payload:
            return cls()
        return cls(
            learning_rate=str(payload.get("learning_rate")
                              or cls().learning_rate),
            memory_consolidation=str(
                payload.get("memory_consolidation") or cls(
                ).memory_consolidation
            ),
            architecture_mutation=str(
                payload.get("architecture_mutation") or cls(
                ).architecture_mutation
            ),
            mutation_policy=MutationPolicy.from_mapping(
                payload.get("mutation_policy")),
            rollout=RolloutPolicy.from_mapping(payload.get("rollout")),
        )


@dataclass(frozen=True)
class SelfAwareness:
    enabled: bool = True
    proxies: tuple[str, ...] = (
        "consistency_score", "memory_coherence", "review_depth")

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> SelfAwareness:
        if not payload:
            return cls()
        enabled = bool(payload.get("enabled", cls().enabled))
        proxies_iter = payload.get("proxies") or []
        proxies = tuple(str(item)
                        for item in proxies_iter if str(item).strip())
        return cls(enabled=enabled, proxies=proxies or cls().proxies)


@dataclass(frozen=True)
class LayerConfig:
    temperature: float = 0.6
    max_tokens: int = 512
    summary_interval: int = 6
    style: str = ""

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> LayerConfig:
        if not payload:
            return cls()
        temperature = float(payload.get("temperature") or cls().temperature)
        max_tokens = int(payload.get("max_tokens") or cls().max_tokens)
        summary_interval = int(payload.get(
            "summary_interval") or cls().summary_interval)
        style = str(payload.get("style") or cls().style)
        return cls(
            temperature=temperature,
            max_tokens=max_tokens,
            summary_interval=max(summary_interval, 0),
            style=style,
        )


@dataclass(frozen=True)
class NervousSystemConfig:
    event_buffer: int = 128
    default_listeners: tuple[str, ...] = (
        "reflection.completed", "mutation.applied")

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> NervousSystemConfig:
        if not payload:
            return cls()
        event_buffer = int(payload.get("event_buffer") or cls().event_buffer)
        listeners_iter = payload.get("default_listeners") or []
        listeners = tuple(str(item)
                          for item in listeners_iter if str(item).strip())
        return cls(
            event_buffer=max(event_buffer, 0),
            default_listeners=listeners or cls().default_listeners,
        )


@dataclass(frozen=True)
class MetaConfig:
    lineage_log: str = "memory/lineage.jsonl"
    health_report_dir: str = "logs/health"

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> MetaConfig:
        if not payload:
            return cls()
        lineage_log = str(payload.get("lineage_log") or cls().lineage_log)
        health_dir = str(payload.get("health_report_dir")
                         or cls().health_report_dir)
        return cls(lineage_log=lineage_log, health_report_dir=health_dir)

    def lineage_path(self) -> Path:
        return (ROOT / self.lineage_log).resolve()

    def health_path(self) -> Path:
        return (ROOT / self.health_report_dir).resolve()


@dataclass(frozen=True)
class DNAConfig:
    genetic_code: GeneticCode
    self_awareness: SelfAwareness
    archetype_weights: dict[str, float]
    layers: dict[str, LayerConfig]
    meta: MetaConfig
    nervous_system: NervousSystemConfig

    def layer(self, name: str, default: str | None = None) -> LayerConfig:
        if name in self.layers:
            return self.layers[name]
        if default and default in self.layers:
            return self.layers[default]
        return LayerConfig()

    def archetype_bias(self) -> dict[str, float]:
        return dict(self.archetype_weights)

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> DNAConfig:
        payload = payload or {}
        genetic_code = GeneticCode.from_mapping(payload.get("genetic_code"))
        self_awareness = SelfAwareness.from_mapping(
            payload.get("self_awareness"))
        archetype_raw = payload.get("archetype_weights") or {}
        archetype_weights = {
            str(name): float(value)
            for name, value in archetype_raw.items()
            if isinstance(value, (int, float))
        }
        if not archetype_weights:
            archetype_weights = {"nomis": 0.6, "loki": 0.2, "coder": 0.2}

        layers_raw = payload.get("layers") or {}
        layers = {str(name): LayerConfig.from_mapping(data)
                      for name, data in layers_raw.items()}
        if not layers:
            layers = {"base": LayerConfig(), "reflective": LayerConfig(
                summary_interval=3)}

        meta = MetaConfig.from_mapping(payload.get("meta"))
        nervous_system = NervousSystemConfig.from_mapping(
            payload.get("nervous_system"))

        return cls(
            genetic_code=genetic_code,
            self_awareness=self_awareness,
            archetype_weights=archetype_weights,
            layers=layers,
            meta=meta,
            nervous_system=nervous_system,
        )


_DNA_CACHE: DNAConfig | None = None


def _load_yaml(path: Path) -> Mapping[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    data = yaml.safe_load(raw)
    return data or {}


def load_dna(*, force_reload: bool = False, path: Path | None = None) -> DNAConfig:
    """Return the parsed DNA configuration (cached by default)."""

    global _DNA_CACHE
    if _DNA_CACHE is not None and not force_reload and path is None:
        return _DNA_CACHE

    cfg_path = path or DNA_PATH
    mapping = _load_yaml(cfg_path)
    dna = DNAConfig.from_mapping(mapping)
    if path is None:
        _DNA_CACHE = dna
    return dna


def lineage_path() -> Path:
    """Return the configured path for the lineage log."""

    dna = load_dna()
    path = dna.meta.lineage_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("", encoding="utf-8")
    return path


def health_report_dir() -> Path:
    """Directory where health snapshots should be stored."""

    dna = load_dna()
    path = dna.meta.health_path()
    path.mkdir(parents=True, exist_ok=True)
    return path


__all__ = [
    "DNAConfig",
    "GeneticCode",
    "SelfAwareness",
    "LayerConfig",
    "MutationPolicy",
    "RolloutPolicy",
    "NervousSystemConfig",
    "MetaConfig",
    "load_dna",
    "lineage_path",
    "health_report_dir",
]
