from __future__ import annotations

import json
import os
import time
import uuid
from collections.abc import Iterable, Iterator
from typing import Any

import requests

DEFAULT_LLM_URL = "http://127.0.0.1:8010/v1"

CONNECT_TO = float(os.getenv("NOMIS_CONNECT_TIMEOUT", "5"))
READ_TO = float(os.getenv("NOMIS_READ_TIMEOUT", "120"))


class ModelAdapter:
    """
    Minimal adapter for Orchestrator:
      - complete(messages, ...) -> OpenAI-like dict
      - chat(messages, ...)     -> string (assistant text)  <-- what Orchestrator expects
    """

    def __init__(self, llm_url: str | None = None, model: str | None = None) -> None:
        self.base_url = (llm_url or os.getenv(
            "LLM_URL", DEFAULT_LLM_URL)).rstrip("/")
        self.model = model or os.getenv("NOMIS_MODEL", "nomis")
        self._availability_cache: tuple[float, bool] | None = None

    @staticmethod
    def _last_user_text(messages: list[dict[str, Any]]) -> str:
        for m in reversed(messages or []):
            if (m.get("role") or "").lower() == "user":
                return str(m.get("content") or "")
        return ""

    @staticmethod
    def _extract_text(resp: dict[str, Any]) -> str:
        try:
            ch0 = (resp.get("choices") or [{}])[0]
            msg = (ch0.get("message") or {}).get("content")
            if not msg:
                msg = ch0.get("text") or ""
            return str(msg or "")
        except Exception:
            return ""

    def _local_fallback_dict(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        content = self._last_user_text(messages).strip() or "ok"
        if len(content) > 300:
            content = content[:300]
        now = int(time.time())
        return {
            "id": f"chatcmpl-{uuid.uuid4()}",
            "object": "chat.completion",
            "created": now,
            "model": self.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "logprobs": None,
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 0,
                "completion_tokens": len(content.split()),
                "total_tokens": len(content.split()),
            },
        }

    def _endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _models_endpoint(self) -> str:
        return f"{self.base_url}/models"

    def _build_payload(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int,
        temperature: float,
        stream: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
        }
        if stream:
            payload["stream"] = True
        for k, v in kwargs.items():
            if k not in {"model", "messages"}:
                payload[k] = v
        return payload

    def complete(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int = 200,
        temperature: float = 0.6,
        **kwargs: Any,
    ) -> dict[str, Any]:
        payload = self._build_payload(
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        try:
            r = requests.post(self._endpoint(), json=payload,
                              timeout=(CONNECT_TO, READ_TO))
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, dict) or "choices" not in data:
                raise RuntimeError("unexpected response shape")
            return data
        except Exception:
            return self._local_fallback_dict(messages)

    # Orchestrator expects a STRING here
    def chat(self, messages, temperature=0.6, max_tokens=200, **kwargs) -> str:
        data = self.complete(messages, max_tokens=max_tokens,
                             temperature=temperature, **kwargs)
        return self._extract_text(data)

    def generate(self, messages, temperature=0.6, max_tokens=200, **kwargs) -> str:
        """Compatibility wrapper for orchestrator scheduler."""
        return self.chat(messages, temperature=temperature, max_tokens=max_tokens, **kwargs)

    def available(self, refresh_after: float = 30.0) -> bool:
        """Best-effort availability probe with a short cache."""
        now = time.time()
        if self._availability_cache is not None:
            ts, ok = self._availability_cache
            if now - ts < refresh_after:
                return ok
        try:
            resp = requests.get(self._models_endpoint(),
                                timeout=(CONNECT_TO, READ_TO))
            ok = resp.status_code < 500
        except Exception:
            ok = False
        self._availability_cache = (now, ok)
        return ok

    def stream(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.6,
        max_tokens: int = 200,
        **kwargs: Any,
    ) -> Iterator[str]:
        payload = self._build_payload(
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
            stream=True,
            **kwargs,
        )

        def _iter() -> Iterator[str]:
            try:
                stream_timeout = (CONNECT_TO, max(READ_TO, 60.0))
                with requests.post(
                    self._endpoint(),
                    json=payload,
                    timeout=stream_timeout,
                    stream=True,
                ) as response:
                    response.raise_for_status()
                    for raw in response.iter_lines(decode_unicode=True):
                        if not raw:
                            continue
                        line = raw.strip()
                        if not line:
                            continue
                        if line.startswith("data:"):
                            line = line[len("data:") :].strip()
                        if not line or line == "[DONE]":
                            continue
                        try:
                            payload_obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        chunk_text = self._extract_stream_text(payload_obj)
                        if chunk_text:
                            yield chunk_text
            except Exception:
                return

        return _iter()

    @staticmethod
    def _extract_stream_text(event: dict[str, Any]) -> str:
        choices: Iterable[dict[str, Any]] = event.get("choices") or []
        for choice in choices:
            delta = choice.get("delta") or {}
            text = delta.get("content")
            if text:
                return str(text)
            text = choice.get("text")
            if text:
                return str(text)
        return ""


def get_adapter() -> ModelAdapter:
    return ModelAdapter()
