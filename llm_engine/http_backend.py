"""HTTP backend for Nomis LLM runner (OpenAI-compatible chat completions)."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import dataclass
from typing import Any

try:  # optional dependency in lightweight environments
    import httpx
except Exception as exc:  # pragma: no cover - surfaced when backend selected
    httpx = None  # type: ignore[assignment]
    _HTTPX_IMPORT_ERROR = exc  # type: ignore[assignment]
else:  # pragma: no cover - avoid mypy warning when httpx missing
    _HTTPX_IMPORT_ERROR = None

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


def build_messages_from_prompt(prompt: str) -> list[dict[str, str]]:
    prompt = prompt.strip()
    if not prompt:
        return [{"role": "user", "content": ""}]

    system_chunk = prompt
    user_chunk = ""
    if PROMPT_USER_MARKER in prompt:
        system_chunk, user_piece = prompt.split(PROMPT_USER_MARKER, 1)
        user_chunk = user_piece
    system_chunk = system_chunk.strip()
    user_chunk = user_chunk.strip()

    focus_hint = ""
    if FOCUS_SENTINEL in user_chunk:
        user_chunk, focus_hint = user_chunk.split(FOCUS_SENTINEL, 1)
        user_chunk = user_chunk.strip()
        focus_hint = focus_hint.strip()

    memory_chunk = ""
    if MEMORY_PREFIX in system_chunk:
        sys_part, mem_part = system_chunk.split(MEMORY_PREFIX, 1)
        system_chunk = sys_part.strip()
        memory_chunk = mem_part.strip()

    messages: list[dict[str, str]] = []
    if system_chunk:
        messages.append({"role": "system", "content": system_chunk})
    if memory_chunk:
        messages.append({"role": "system", "content": f"{MEMORY_PREFIX}\n{memory_chunk}"})
    if focus_hint:
        messages.append({"role": "system", "content": f"{FOCUS_SENTINEL}. {focus_hint}"})
    if user_chunk:
        messages.append({"role": "user", "content": user_chunk})
    else:
        messages.append({"role": "user", "content": system_chunk or prompt})
    return messages


def resolve_http_config() -> _HTTPConfig:
    base_url = _env_str("LLM_URL", "http://127.0.0.1:8088/v1").rstrip("/")
    model = _env_str("NOMIS_MODEL", "nomis")
    return _HTTPConfig(
        base_url=base_url,
        model=model,
        temperature=_env_float("NOMIS_HTTP_TEMPERATURE", 0.7),
        max_tokens=_env_int("NOMIS_HTTP_MAX_TOKENS", 512),
        timeout=_env_float("NOMIS_HTTPX_TIMEOUT", 30.0),
    )


class HTTPBackend:
    """Implements the LLM backend protocol against an OpenAI-compatible endpoint."""

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        async_client_factory: Callable[["httpx.Timeout"], "httpx.AsyncClient"] | None = None,
    ) -> None:
        if httpx is None:
            raise ImportError("httpx is required for HTTPBackend") from _HTTPX_IMPORT_ERROR

        self._config = resolve_http_config()
        self._client = client
        self._async_client_factory = async_client_factory

    def generate(self, prompt: str) -> str:
        messages = build_messages_from_prompt(prompt)
        payload = {
            "model": self._config.model,
            "messages": messages,
            "temperature": self._config.temperature,
            "max_tokens": self._config.max_tokens,
            "stream": False,
        }
        url = f"{self._config.base_url}/chat/completions"
        if self._client is not None:
            response = self._client.post(url, json=payload, timeout=self._config.timeout)
        else:
            assert httpx is not None  # for type-checkers
            with httpx.Client(timeout=self._config.timeout) as client:
                response = client.post(url, json=payload)
        response.raise_for_status()
        try:
            data = response.json()
        except json.JSONDecodeError as exc:  # pragma: no cover - unexpected upstream
            raise RuntimeError("HTTP backend returned invalid JSON") from exc
        message = (data.get("choices") or [{}])[0].get("message", {})
        content = (message.get("content") or "").strip()
        if not content:
            raise RuntimeError("HTTP backend returned empty content")
        return content

    def stream(self, prompt: str) -> Iterable[str]:
        if httpx is None:
            raise ImportError("httpx is required for HTTPBackend") from _HTTPX_IMPORT_ERROR

        messages = build_messages_from_prompt(prompt)
        payload = {
            "model": self._config.model,
            "messages": messages,
            "temperature": self._config.temperature,
            "max_tokens": self._config.max_tokens,
            "stream": True,
        }
        url = f"{self._config.base_url}/chat/completions"
        timeout = httpx.Timeout(self._config.timeout, read=self._config.timeout)
        with httpx.Client(timeout=timeout) as client:
            with client.stream(
                "POST",
                url,
                json=payload,
                headers={"Accept": "text/event-stream"},
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    event = self._parse_stream_line(line)
                    if event is None:
                        continue
                    if event.get("type") == "delta":
                        chunk = event.get("delta")
                        if chunk:
                            yield chunk
                    elif event.get("type") == "done":
                        break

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
        request["stream"] = True

        timeout_value = timeout if timeout is not None else self._config.timeout
        timeout_obj = httpx.Timeout(timeout_value, read=timeout_value)

        if self._async_client_factory is not None:
            client_cm = self._async_client_factory(timeout_obj)
        else:
            assert httpx is not None
            client_cm = httpx.AsyncClient(timeout=timeout_obj)

        async with client_cm as client:
            stream_ctx = client.stream(
                "POST",
                f"{self._config.base_url}/chat/completions",
                json=request,
                headers={"Accept": "text/event-stream"},
            )
            async with stream_ctx as resp:
                resp.raise_for_status()
                if on_open:
                    on_open(resp.status_code)
                async for line in resp.aiter_lines():
                    event = self._parse_stream_line(line)
                    if event is None:
                        continue
                    yield event

    @staticmethod
    def _parse_stream_line(line: str) -> dict[str, str] | None:
        if not line or not line.startswith("data: "):
            return None
        chunk = line[6:].strip()
        if not chunk:
            return None
        if chunk == "[DONE]":
            return {"type": "done"}
        try:
            obj = json.loads(chunk)
        except json.JSONDecodeError:
            return None
        delta = (obj.get("choices") or [{}])[0].get("delta", {}).get("content")
        if not delta:
            return None
        return {"type": "delta", "delta": delta}


__all__ = ["HTTPBackend", "resolve_http_config", "build_messages_from_prompt"]
