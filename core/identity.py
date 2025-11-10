"""Helpers for loading the Nomis persona and building system prompts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:  # PyYAML is lightweight and commonly available in the repo.
    import yaml  # type: ignore
except Exception:  # pragma: no cover - fallback when PyYAML is missing
    yaml = None  # type: ignore


@dataclass
class Identity:
    name: str
    style: str | None
    values: list[str]
    raw: dict[str, Any]


def load_identity(path: Path | None = None) -> Identity:
    path = path or Path(__file__).with_name("persona.yaml")
    default_raw: dict[str, Any] = {
        "name": "Nomis",
        "style": {"tone": "спокойный, инженерный"},
        "values": ["память", "рациональность", "эволюция"],
    }

    if yaml is None or not path.exists():
        data = default_raw
    else:
        try:
            data = yaml.safe_load(path.read_text(
                encoding="utf-8")) or default_raw
        except Exception:
            data = default_raw

    style = None
    style_block = data.get("style")
    if isinstance(style_block, dict):
        tone = style_block.get("tone")
        language = style_block.get("language")
        style = ", ".join(filter(None, [tone, language])) or None

    values = data.get("values")
    if not isinstance(values, list):
        values = data.get("identity", {}).get("values") or []

    return Identity(
        name=str(data.get("name", "Nomis")),
        style=style,
        values=[str(v) for v in values],
        raw=data,
    )


def build_system_prompt(identity: Identity) -> str:
    parts = [
        f"Ты {identity.name} — локальная сущность памяти репозитория.",
    ]

    persona = identity.raw.get("identity", {})
    role = persona.get("role")
    mission = persona.get("mission")
    if role:
        parts.append(role.strip())
    if mission:
        parts.append(mission.strip())

    if identity.style:
        parts.append(f"Стиль: {identity.style}.")

    values = identity.values
    if values:
        parts.append("Ценности: " + ", ".join(values) + ".")

    guardrails = identity.raw.get("style", {}).get("guardrails")
    if guardrails:
        parts.append("Границы: " + guardrails.strip())

    return "\n\n".join(parts)


__all__ = ["Identity", "load_identity", "build_system_prompt"]
