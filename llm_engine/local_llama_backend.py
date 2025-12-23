"""HTTP bridge for Nomis when llama_cpp.server is exposed locally."""

from __future__ import annotations

import os
from typing import Iterable, TYPE_CHECKING

if TYPE_CHECKING:
    import httpx


class LocalLlamaBackend:
    """Proxy llama_cpp.server chat completions for Nomis."""

    def __init__(self, model_path: str | None = None, base_url: str | None = None):
        import httpx

        self.model_path = model_path or os.getenv("NOMIS_MODEL_PATH", "models/active/text.gguf")
        self.base_url = base_url or os.getenv("LLM_BASE", "http://127.0.0.1:8010/v1")
        self.model_name = os.getenv("NOMIS_MODEL", "nomis")
        self._client: httpx.Client = httpx.Client(timeout=60.0)

    def generate(self, prompt: str) -> str:
        """Синхронный однопроходный вызов без стрима."""

        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": "You are Nomis, reflective architectural intelligence."},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        }
        try:
            response = self._client.post(f"{self.base_url}/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except Exception as exc:  # pragma: no cover - network failures handled at runtime
            return f"[LocalLlamaBackend error: {exc}]"

    def stream(self, prompt: str) -> Iterable[str]:
        """Потоковая генерация (SSE), возвращает чанки текста."""

        import requests
        import sseclient

        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": "You are Nomis, reflective architectural intelligence."},
                {"role": "user", "content": prompt},
            ],
            "stream": True,
        }
        try:
            with requests.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                stream=True,
                timeout=60,
            ) as resp:
                resp.raise_for_status()
                client = sseclient.SSEClient(resp)
                for event in client.events():
                    if event.data and event.data.strip() != "[DONE]":
                        yield event.data
        except Exception as exc:  # pragma: no cover - network failures handled at runtime
            yield f"[LocalLlamaBackend stream error: {exc}]"


__all__ = ["LocalLlamaBackend"]
