# core/model_adapter.py
import os
import time
import json
from typing import Generator, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class ModelTimeoutError(Exception):
    ...


class ModelAdapter:
    def __init__(
        self,
        llm_url: str | dict,
        model_name: str = "nomis",
        connect_timeout: float = 5.0,
        read_timeout: float = 120.0,
        max_retries: int = 2,
        backoff: float = 0.5,
    ):
        """
        llm_url может быть строкой или dict'ом вида:
        {"service": {"llm_url": "...", "model_name": "..."}} (вклады поддержаны до 2 уровней).
        """
        # Поддержка и строки, и dict-конфига
        if isinstance(llm_url, dict):
            svc = llm_url
            # Разворачиваем вложенные {"service": {...}} до 2 уровней
            for _ in range(2):
                if isinstance(svc, dict) and "llm_url" not in svc and "service" in svc:
                    svc = svc["service"]

            llm_url = (
                (svc.get("llm_url") if isinstance(svc, dict) else None)
                or os.getenv("LLM_URL")
                or os.getenv("OPENAI_BASE_URL")
                or "http://127.0.0.1:8010/v1"
            )
            # если во входном dict задано имя модели, используем его (не ломаем дефолт "nomis")
            if isinstance(svc, dict) and svc.get("model_name"):
                model_name = svc.get("model_name") or model_name

        self.llm_url = str(llm_url).rstrip("/")
        self.model_name = model_name
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout

        self.session = requests.Session()
        retry = Retry(
            total=max_retries,
            backoff_factor=backoff,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(["POST"]),
        )
        self.session.mount("http://", HTTPAdapter(max_retries=retry))
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

        # простой circuit breaker
        self._open_until = 0.0

    # --- circuit breaker helpers ---
    def _circuit_open(self) -> bool:
        return time.time() < self._open_until

    def _trip(self, cooldown: float = 5.0):
        self._open_until = time.time() + cooldown

    # --- payload helper ---
    def _payload(self, text: str, system_prompt: Optional[str], route: str, stream: bool):
        return {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt or ""},
                {"role": "user", "content": text},
            ],
            "temperature": 0.7 if route == "fast" else 0.8,
            "stream": stream,
        }

    # --- non-streaming completion ---
    def generate(self, text: str, system_prompt: str = "", route: str = "fast") -> str:
        if self._circuit_open():
            raise ModelTimeoutError("circuit_open")
        try:
            r = self.session.post(
                f"{self.llm_url}/chat/completions",
                json=self._payload(text, system_prompt, route, False),
                timeout=(self.connect_timeout, self.read_timeout),
            )
        except requests.exceptions.ReadTimeout:
            self._trip(5.0)
            raise ModelTimeoutError("read_timeout")
        except requests.exceptions.RequestException:
            self._trip(3.0)
            raise

        if r.status_code >= 500:
            self._trip(3.0)
        r.raise_for_status()

        data = r.json()
        try:
            return data["choices"][0]["message"]["content"]
        except Exception:
            # на всякий: вернуть сырой JSON, не падая
            return json.dumps(data, ensure_ascii=False)

    # --- streaming completion (generator of tokens) ---
    def stream_generate(
        self, text: str, system_prompt: str = "", route: str = "heavy"
    ) -> Generator[str, None, None]:
        if self._circuit_open():
            raise ModelTimeoutError("circuit_open")
        try:
            with self.session.post(
                f"{self.llm_url}/chat/completions",
                json=self._payload(text, system_prompt, route, True),
                timeout=(self.connect_timeout, self.read_timeout),
                stream=True,
            ) as r:
                if r.status_code >= 500:
                    self._trip(3.0)
                r.raise_for_status()
                for line in r.iter_lines(decode_unicode=True):
                    if not line:
                        continue  # keep-alive
                    if line.startswith("data: "):
                        payload = line[6:].strip()
                        if payload == "[DONE]":
                            break
                        try:
                            obj = json.loads(payload)
                            delta = obj["choices"][0].get("delta", {})
                            token = delta.get("content", "")
                            if token:
                                yield token
                        except Exception:
                            # не роняем поток из-за отдельных битых чанков
                            continue
        except requests.exceptions.ReadTimeout:
            self._trip(5.0)
            raise ModelTimeoutError("read_timeout")
        except requests.exceptions.RequestException:
            self._trip(3.0)
            raise

    # --- thin alias for SSE route compatibility ---
    def stream(self, text: str, system_prompt: str = "", route: str = "heavy"):
        """
        Совместимый алиас, чтобы сервер мог вызывать model.stream(...).
        Поведение идентично stream_generate(...).
        """
        return self.stream_generate(text=text, system_prompt=system_prompt, route=route)
