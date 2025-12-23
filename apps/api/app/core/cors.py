"""Helpers for parsing and normalizing CORS origin lists."""

from __future__ import annotations

import json
import logging
from typing import Iterable, Sequence

DEFAULT_CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]

_logger = logging.getLogger(__name__)


def _normalize_origin(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.startswith('"') and cleaned.endswith('"'):
        cleaned = cleaned[1:-1].strip()
    if cleaned.startswith("'") and cleaned.endswith("'"):
        cleaned = cleaned[1:-1].strip()
    cleaned = cleaned.lstrip('[').rstrip(']').strip()
    return cleaned or None


def _collect(origins: Iterable[str | None]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for origin in origins:
        cleaned = _normalize_origin(origin)
        if not cleaned:
            continue
        if cleaned in seen:
            continue
        seen.add(cleaned)
        result.append(cleaned)
    return result


def parse_cors_origins(value: str | Sequence[str] | None) -> list[str]:
    """Parse JSON/CSV/bracket strings into a unique list of origins."""

    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith('['):
            try:
                decoded = json.loads(text)
            except json.JSONDecodeError:
                if text.endswith(']'):
                    _logger.warning("Invalid JSON for CORS origins, reading as CSV list")
                    inner = text[1:-1]
                    return _collect(part.strip() for part in inner.split(','))
                _logger.warning("Invalid CORS origins string, ignoring value")
                return []
            else:
                if isinstance(decoded, list):
                    return _collect(str(item) for item in decoded)
                _logger.warning("CORS origins JSON must be a list, got %s", type(decoded).__name__)
                return []
        if ',' in text:
            return _collect(part.strip() for part in text.split(','))
        return _collect([text])
    if isinstance(value, Sequence):
        return _collect(str(item) for item in value)
    return _collect([str(value)])


def finalize_cors_origins(
    origins: Sequence[str] | str | None,
    *,
    allow_credentials: bool = True,
    default: Sequence[str] | None = DEFAULT_CORS_ORIGINS,
) -> list[str]:
    """Return a sanitized origin list respecting credential rules."""

    parsed = parse_cors_origins(origins)
    if allow_credentials and "*" in parsed:
        _logger.warning("Ignoring '*' in CORS origins because allow_credentials=True")
        parsed = [origin for origin in parsed if origin != "*"]
    if parsed:
        return parsed
    if default is not None:
        return list(default)
    return []
