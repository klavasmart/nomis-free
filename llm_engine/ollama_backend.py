"""Ollama HTTP backend for Nomis LLM engine."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import requests


DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "deepseek-coder:1.3b-instruct-q4_K_M"


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value else default


@dataclass
class _OllamaConfig:
    base_url: str
    model: str
    temperature: float
    top_p: float
    timeout: float


class OllamaBackend:
    """LLM backend that proxies prompts to a local Ollama service."""

    def __init__(self, *, session: requests.Session | None = None) -> None:
        self._config = _OllamaConfig(
            base_url=_env_str("OLLAMA_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
            model=_env_str("NOMIS_OLLAMA_MODEL", _env_str("OLLAMA_MODEL", DEFAULT_MODEL)),
            temperature=_env_float("OLLAMA_TEMPERATURE", 0.7),
            top_p=_env_float("OLLAMA_TOP_P", 0.9),
            timeout=_env_float("OLLAMA_TIMEOUT", 60.0),
        )
        self._session = session or requests.Session()

    def generate(self, prompt: str) -> str:
        payload: dict[str, Any] = {
            "model": self._config.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self._config.temperature,
                "top_p": self._config.top_p,
            },
        }
        url = f"{self._config.base_url}/api/generate"
        try:
            resp = self._session.post(url, json=payload, timeout=self._config.timeout)
            resp.raise_for_status()
        except requests.RequestException as exc:  # pragma: no cover - network errors
            raise RuntimeError(f"Ollama request failed: {exc}") from exc

        try:
            data = resp.json()
        except json.JSONDecodeError as exc:  # pragma: no cover - invalid server response
            raise RuntimeError("Ollama returned invalid JSON") from exc

        text = data.get("response") or data.get("output")
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("Ollama response did not contain text")
        return text.strip()

    def stream(self, prompt: str) -> Iterable[str]:
        payload: dict[str, Any] = {
            "model": self._config.model,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": self._config.temperature,
                "top_p": self._config.top_p,
            },
        }
        url = f"{self._config.base_url}/api/generate"
        try:
            resp = self._session.post(
                url,
                json=payload,
                timeout=self._config.timeout,
                stream=True,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:  # pragma: no cover - network errors
            raise RuntimeError(f"Ollama request failed: {exc}") from exc

        try:
            for raw_line in resp.iter_lines():
                if not raw_line:
                    continue
                try:
                    data = json.loads(raw_line.decode("utf-8"))
                except json.JSONDecodeError:
                    continue
                chunk = data.get("response") or data.get("output")
                if isinstance(chunk, str) and chunk:
                    yield chunk
                if data.get("done"):
                    break
        finally:
            resp.close()


__all__ = ["OllamaBackend"]
