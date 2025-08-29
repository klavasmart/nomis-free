import os
import json
import time
import logging
from pathlib import Path
from typing import Optional, Callable, Dict, Any

class DeepseekEngine:
    def __init__(self, model_path: str, memory_dir: str, runner: Optional[Callable[[str], str]] = None,
                 logger: Optional[logging.Logger] = None):
        self.model_path = str(model_path)
        self.memory_dir = Path(memory_dir)
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = self.memory_dir / "architect_entries.jsonl"

        self.runner = runner or self._mock_runner
        self.logger = logger or logging.getLogger("DeepseekEngine")
        if not self.logger.handlers:
            ch = logging.StreamHandler()
            ch.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            self.logger.addHandler(ch)
            self.logger.setLevel(logging.INFO)

    def ask(self, prompt: str, role: str = "general", metadata: Optional[Dict[str, Any]] = None) -> str:
        metadata = metadata or {}
        self.logger.info("ask(role=%s) — prompt len=%d", role, len(prompt))
        start = time.time()
        try:
            response = self.runner(prompt)
        except Exception as e:
            self.logger.exception("LLM runner failed: %s", e)
            response = f"<error: {e}>"
        elapsed = time.time() - start
        entry = {
            "ts": int(time.time()),
            "role": role,
            "prompt": prompt,
            "response": response,
            "elapsed": elapsed,
            "meta": metadata,
        }
        try:
            self._append_jsonl(entry)
        except Exception:
            self.logger.exception("Не удалось записать JSONL entry")
        return response

    def architect_ask(self, prompt: str, include_shared: bool = True) -> str:
        context = self._load_architect_context(include_shared=include_shared)
        full_prompt = f"[ARCHITECT CONTEXT]\n{context}\n\n{prompt}"
        return self.ask(full_prompt, role="architect")

    def _load_architect_context(self, include_shared: bool = True, max_chars: int = 2000) -> str:
        parts = []
        cfg = self.memory_dir / "architect.yaml"
        if cfg.exists():
            try:
                parts.append(f"# architect.yaml:\n{cfg.read_text(encoding='utf-8')}")
            except Exception:
                self.logger.exception("Ошибка чтения architect.yaml")
        if self.jsonl_path.exists():
            try:
                lines = self.jsonl_path.read_text(encoding='utf-8').strip().splitlines()
                tail = lines[-10:] if lines else []
                parts.append("# recent entries:\n" + "\n".join(tail))
            except Exception:
                self.logger.exception("Ошибка чтения architect_entries.jsonl")
        if include_shared:
            try:
                from shared.memory_bridge import get_nomis_context
                shared_ctx = get_nomis_context(max_chars=max_chars)
                if shared_ctx:
                    parts.append("# shared_nomis_context:\n" + shared_ctx)
            except Exception:
                self.logger.debug("shared.memory_bridge недоступен или упал при импорте")
        joined = "\n\n".join(parts)
        if len(joined) > max_chars:
            return joined[-max_chars:]
        return joined or "# architect: no context available"

    def _append_jsonl(self, entry: dict) -> None:
        line = json.dumps(entry, ensure_ascii=False)
        with open(self.jsonl_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def _mock_runner(self, prompt: str) -> str:
        return f"MOCK-RESPONSE (len={len(prompt)}):\n" + prompt[:1000]

    def set_runner(self, runner: Callable[[str], str]):
        self.runner = runner
