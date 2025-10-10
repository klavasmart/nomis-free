from __future__ import annotations
import os, time, uuid
from typing import Any, Dict, List, Optional
import requests

DEFAULT_LLM_URL = "http://127.0.0.1:8010/v1"

CONNECT_TO = float(os.getenv("NOMIS_CONNECT_TIMEOUT", "5"))
READ_TO    = float(os.getenv("NOMIS_READ_TIMEOUT",  "10"))

class ModelAdapter:
    """
    Minimal adapter for Orchestrator:
      - complete(messages, ...) -> OpenAI-like dict
      - chat(messages, ...)     -> string (assistant text)  <-- what Orchestrator expects
    """
    def __init__(self, llm_url: Optional[str] = None, model: Optional[str] = None) -> None:
        self.base_url = (llm_url or os.getenv("LLM_URL", DEFAULT_LLM_URL)).rstrip("/")
        self.model    = model or os.getenv("NOMIS_MODEL", "nomis")

    @staticmethod
    def _last_user_text(messages: List[Dict[str, Any]]) -> str:
        for m in reversed(messages or []):
            if (m.get("role") or "").lower() == "user":
                return str(m.get("content") or "")
        return ""

    @staticmethod
    def _extract_text(resp: Dict[str, Any]) -> str:
        try:
            ch0 = (resp.get("choices") or [{}])[0]
            msg = (ch0.get("message") or {}).get("content")
            if not msg:
                msg = ch0.get("text") or ""
            return str(msg or "")
        except Exception:
            return ""

    def _local_fallback_dict(self, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
        content = self._last_user_text(messages).strip() or "ok"
        if len(content) > 300:
            content = content[:300]
        now = int(time.time())
        return {
            "id": f"chatcmpl-{uuid.uuid4()}",
            "object": "chat.completion",
            "created": now,
            "model": self.model,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "logprobs": None,
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 0, "completion_tokens": len(content.split()), "total_tokens": len(content.split())},
        }

    def _endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def complete(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int = 200,
        temperature: float = 0.6,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
        }
        for k, v in kwargs.items():
            if k not in {"model", "messages"}:
                payload[k] = v

        try:
            r = requests.post(self._endpoint(), json=payload, timeout=(CONNECT_TO, READ_TO))
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, dict) or "choices" not in data:
                raise RuntimeError("unexpected response shape")
            return data
        except Exception:
            return self._local_fallback_dict(messages)

    # Orchestrator expects a STRING here
    def chat(self, messages, temperature=0.6, max_tokens=200, **kwargs) -> str:
        data = self.complete(messages, max_tokens=max_tokens, temperature=temperature, **kwargs)
        return self._extract_text(data)

def get_adapter() -> ModelAdapter:
    return ModelAdapter()
