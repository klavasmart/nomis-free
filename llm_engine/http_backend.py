"""HTTP backend for Nomis LLM runner (OpenAI-compatible chat completions)."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from typing import Any, Callable

import asyncio
import aiohttp
import requests

PROMPT_USER_MARKER = "Запрос Архитектора:"
MEMORY_PREFIX = "Воспоминания Nomis:"
FOCUS_SENTINEL = "Сохраняй тепло"


@dataclass
class _HTTPConfig:
    base_url: str
    model: str
    temperature: float
    max_tokens: int
    timeout: float


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value else default


def resolve_http_config() -> _HTTPConfig:
    base_url = (
        os.getenv("NOMIS_LLM_URL")
        or os.getenv("LLM_URL")
        or "http://127.0.0.1:8010/v1"
    ).rstrip("/")
    model = _env_str("NOMIS_MODEL", "nomis")
    timeout_default = _env_float("NOMIS_UPSTREAM_TIMEOUT_SECONDS", 30.0)
    timeout = _env_float("NOMIS_HTTPX_TIMEOUT", timeout_default)
    return _HTTPConfig(
        base_url=base_url,
        model=model,
        temperature=_env_float("NOMIS_HTTP_TEMPERATURE", 0.7),
        max_tokens=_env_int("NOMIS_HTTP_MAX_TOKENS", 512),
        timeout=timeout,
    )


class HTTPBackend:
    """Implements the LLM backend protocol against an OpenAI-compatible endpoint."""

    def __init__(
        self,
        *,
        client: Any | None = None,
        async_client_factory: Callable[[aiohttp.ClientTimeout], Any] | None = None,
    ) -> None:
        self._config = resolve_http_config()
        self._client = client or requests
        self._async_client_factory = async_client_factory

    def generate(self, prompt: str) -> str:
        payload = {
            "model": self._config.model,
            "prompt": prompt,
            "temperature": self._config.temperature,
            "max_tokens": self._config.max_tokens,
            "stream": False,
        }
        url = f"{self._config.base_url}/chat/completions"
        response = self._client.post(url, json=payload, timeout=self._config.timeout)
        response.raise_for_status()
        try:
            data = response.json()
        except json.JSONDecodeError as exc:  # pragma: no cover - unexpected upstream
            raise RuntimeError("HTTP backend returned invalid JSON") from exc
        choice = (data.get("choices") or [{}])[0]
        content = choice.get("text") or ""
        if not content and isinstance(choice.get("message"), dict):
            content = choice["message"].get("content", "")
        content = content.strip()
        if not content:
            raise RuntimeError("HTTP backend returned empty content")
        return content

    def stream(self, prompt: str) -> Iterable[str]:
        payload = {
            "model": self._config.model,
            "prompt": prompt,
            "temperature": self._config.temperature,
            "max_tokens": self._config.max_tokens,
            "stream": True,
        }
        url = f"{self._config.base_url}/chat/completions"
        with self._client.post(
            url,
            json=payload,
            headers={"Accept": "text/event-stream"},
            timeout=self._config.timeout,
            stream=True,
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line:
                    continue
                if line.startswith(b"data: "):
                    data = line[6:]
                    if data.strip() == b"[DONE]":
                        break
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choice = (event.get("choices") or [{}])[0]
                    chunk = choice.get("text")
                    if not chunk and isinstance(choice.get("delta"), dict):
                        chunk = choice["delta"].get("content") or choice["delta"].get("text")
                    if chunk:
                        yield chunk

    async def stream_payload(
        self,
        payload: dict[str, Any],
        *,
        timeout: float | None = None,
        on_open: Callable[[int], None] | None = None,
    ) -> AsyncIterator[dict[str, str]]:
        """Stream chat completions using the provided payload."""

        request = dict(payload)
        request.setdefault("model", self._config.model)
        request.setdefault("prompt", "")
        request["stream"] = True

        timeout_value = timeout if timeout is not None else self._config.timeout
        timeout_obj = aiohttp.ClientTimeout(total=timeout_value)

        def _parse_line(raw_line: str) -> dict[str, str] | None:
            line = raw_line.strip()
            if not line or not line.startswith("data: "):
                return None
            data = line[6:].strip()
            if data == "[DONE]":
                return {"type": "done"}
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                return None
            choice = (obj.get("choices") or [{}])[0]
            text_value = choice.get("text")
            if not text_value and isinstance(choice.get("delta"), dict):
                text_value = choice["delta"].get("content") or choice["delta"].get("text")
            if text_value:
                return {"type": "delta", "delta": text_value}
            return None

        async def _yield_lines(line_iter: AsyncIterator[str]) -> AsyncIterator[dict[str, str]]:
            async for raw_line in line_iter:
                event = _parse_line(raw_line)
                if event:
                    yield event
                    if event.get("type") == "done":
                        return

        client_factory = self._async_client_factory
        if client_factory is not None:
            client = client_factory(timeout_obj)
            async with client as session:
                async with session.stream(
                    "POST",
                    f"{self._config.base_url}/chat/completions",
                    json=request,
                    headers={"Accept": "text/event-stream"},
                ) as resp:
                    resp.raise_for_status()
                    if on_open:
                        status_code = getattr(resp, "status", getattr(resp, "status_code", 200))
                        on_open(status_code)
                    async for event in _yield_lines(resp.aiter_lines()):
                        yield event
            return

        async with aiohttp.ClientSession(timeout=timeout_obj) as session:
            async with session.post(
                f"{self._config.base_url}/chat/completions",
                json=request,
                headers={"Accept": "text/event-stream"},
            ) as resp:
                resp.raise_for_status()
                if on_open:
                    on_open(resp.status)
                buffer = ""
                async for chunk in resp.content.iter_any():
                    buffer += chunk.decode("utf-8", "ignore")
                    while True:
                        idx = buffer.find("\n")
                        if idx == -1:
                            break
                        line, buffer = buffer[:idx], buffer[idx + 1 :]
                        event = _parse_line(line)
                        if event:
                            yield event
                            if event.get("type") == "done":
                                return

__all__ = ["HTTPBackend", "resolve_http_config"]
