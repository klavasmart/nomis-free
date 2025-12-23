"""Routing configuration for fast vs heavy response paths."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass
class ResponseRoutingConfig:
    fast_path_max_chars: int = 64
    heavy_keywords: list[str] = field(
        default_factory=lambda: ["план", "анализа", "deep", "research"]
    )
    detail_tokens: dict[str, dict[str, int]] = field(
        default_factory=lambda: {
            "auto": {"light": 256, "heavy": 768},
            "manual": {"light": 256, "heavy": 1024},
        }
    )
    forced_heavy_delay_ms: int = 0


def _apply_env_overrides(config: ResponseRoutingConfig) -> None:
    raw = os.getenv("NOMIS_FORCE_HEAVY_DELAY_MS")
    if raw is None:
        return
    try:
        config.forced_heavy_delay_ms = int(raw)
    except ValueError:
        pass


def load_response_config(overrides: Mapping[str, Any] | None = None) -> ResponseRoutingConfig:
    """Return routing config merged with optional overrides and env vars."""

    cfg = ResponseRoutingConfig()
    _apply_env_overrides(cfg)
    if overrides:
        for key, value in overrides.items():
            if hasattr(cfg, key):
                setattr(cfg, key, value)
    return cfg


__all__ = ["ResponseRoutingConfig", "load_response_config"]
