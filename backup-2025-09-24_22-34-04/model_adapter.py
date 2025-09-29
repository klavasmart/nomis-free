from __future__ import annotations
from typing import Any, Dict, Iterator, List, Optional
import logging
import os
import json
import requests

logger = logging.getLogger(__name__)

class ModelAdapter:
    """
    OpenAI-совместимый клиент (llama.cpp server / vLLM / OpenAI).
    Базовый URL нормализуем так, чтобы оканчивался на /v1.
    """
    def __init__(self, service_cfg: Dict[str, Any]) -> None:
        svc = service_cfg.get("service", {}) if isinstance(service_cfg, dict) else {}
        base = (
            os.getenv("LLM_URL")
            or os.getenv("OPENAI_BASE_URL")
            or str(svc.get("llm_url") or "http://127.0.0.1:8010/v1")
        ).strip().rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        self.base = base
        self.model = (
            os.getenv("NOMIS_MODEL")
            or str(svc.get("model_name") or "nomis")
        ).strip()
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.getenv('OPENAI_API_KEY','sk-local')}",
        }

    # ---- HTTP helpers -----------------------------------------------------
    def _post(self, path: str, payload: Dict[str, Any], timeout: float = 30.0) -> Dict[str, Any]:
        url = f"{self.base}{path}"
        r = requests.post(url, headers=self.headers, data=json.dumps(payload), timeout=timeout)
        r.raise_for_status()
        try:
            return r.json()
        except Exception:
            return {"raw": r.text}

    def _get(self, path: str, timeout: float = 8.0) -> Dict[str, Any]:
        url = f"{self.base}{path}"
        r = requests.get(url, headers=self.headers, timeout=timeout)
        r.raise_for_status()
        return r.json()

    def _normalize_messages(self, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
        out: List[Dict[str, str]] = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            if not isinstance(content, str):
                content = str(content)
            out.append({"role": role, "content": content})
        return out

    # ---- public -----------------------------------------------------------
    def available(self) -> bool:
        """
        Пытаемся дернуть /models. Возвращаем True оптимистично, чтобы не блокировать пайплайн.
        """
        try:
            data = self._get("/models")
        except Exception:
            return False
        if isinstance(data, dict) and data.get("data"):
            return True
        if isinstance(data, list) and data:
            return True
        return False

    def generate(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 256,
        stop: Optional[List[str]] = None,
    ) -> str:
        msgs = self._normalize_messages(messages)
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": msgs,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if stop:
            payload["stop"] = stop
        try:
            data = self._post("/chat/completions", payload)
        except Exception:
            return ""
        try:
            ch0 = (data.get("choices") or [{}])[0]
            msg = ch0.get("message") or {}
            if isinstance(msg, dict) and msg.get("content"):
                return str(msg["content"]).strip()
            if ch0.get("text"):
                return str(ch0["text"]).strip()
            return ""
        except Exception:
            return ""

    def stream(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 768,
        stop: Optional[List[str]] = None,
    ) -> Iterator[str]:
        msgs = self._normalize_messages(messages)
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": msgs,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if stop:
            payload["stop"] = stop
        url = f"{self.base}/chat/completions"
        logger.debug(
            "model stream start",
            extra={
                "llm_base": self.base,
                "model": self.model,
                "messages": len(messages),
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
        )

        def generator() -> Iterator[str]:
            chunk_count = 0
            try:
                with requests.post(
                    url,
                    headers=self.headers,
                    data=json.dumps(payload),
                    timeout=120,
                    stream=True,
                ) as r:
                    r.raise_for_status()
                    for line in r.iter_lines(decode_unicode=True):
                        if not line:
                            continue
                        if line.startswith("data:"):
                            line = line[5:].strip()
                        if line.strip() == "[DONE]":
                            break
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        choices = obj.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        content = delta.get("content")
                        if content:
                            chunk = str(content)
                            if chunk:
                                chunk_count += 1
                                logger.debug(
                                    "model stream chunk",
                                    extra={
                                        "model": self.model,
                                        "chunk_index": chunk_count,
                                        "chunk_preview": chunk[:80],
                                    },
                                )
                                yield chunk
            except Exception:
                logger.exception("model stream failure", extra={"model": self.model})
            finally:
                logger.debug(
                    "model stream end",
                    extra={
                        "model": self.model,
                        "chunks": chunk_count,
                    },
                )

        return generator()
