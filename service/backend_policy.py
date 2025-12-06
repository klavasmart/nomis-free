"""Naura-aware backend policy loader and selector."""

from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from typing import Any

from core.config import load_model_routing

logger = logging.getLogger(__name__)
_POLICY_ENV = "NOMIS_NAURA_BACKEND_POLICY"


def _coerce_label(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_section(raw: Any, *, transform_key) -> dict[str, str]:
    normalized: dict[str, str] = {}
    if not isinstance(raw, dict):
        return normalized
    for key, value in raw.items():
        label = _coerce_label(value)
        if not label:
            continue
        key_text = _coerce_label(key)
        if not key_text:
            continue
        normalized[transform_key(key_text)] = label
    return normalized


def _normalize_policy(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    policy = {
        "default": _coerce_label(raw.get("default")),
        "mode": _normalize_section(raw.get("mode"), transform_key=lambda x: x.lower()),
        "depth": _normalize_section(raw.get("depth"), transform_key=lambda x: x.upper()),
    }
    if not any(policy.values()):
        return {}
    return policy


@lru_cache(maxsize=1)
def _load_policy() -> dict[str, Any]:
    env_payload = os.getenv(_POLICY_ENV)
    if env_payload:
        try:
            parsed = json.loads(env_payload)
        except json.JSONDecodeError as exc:  # pragma: no cover - defensive logging
            logger.warning("Invalid %s JSON: %s", _POLICY_ENV, exc)
        else:
            policy = _normalize_policy(parsed)
            if policy:
                return policy

    routing = load_model_routing()
    policy = _normalize_policy(routing.get("naura_backend_policy"))
    return policy


def select_backend_for_naura(mode: str | None, depth: str | None) -> str | None:
    """Return backend label for the given Naura mode/depth, or ``None`` when unset."""

    policy = _load_policy()
    if not policy:
        return None

    if mode:
        label = policy["mode"].get(str(mode).strip().lower())
        if label:
            return label

    if depth:
        label = policy["depth"].get(str(depth).strip().upper())
        if label:
            return label

    return policy.get("default")


def _reset_policy_cache_for_tests() -> None:  # pragma: no cover - test helper
    _load_policy.cache_clear()


__all__ = [
    "select_backend_for_naura",
]
