#!/usr/bin/env bash
# setup_ark.sh — создаёт структуру Архитектора Ark внутри Nomis

set -e

echo "Создаём каталоги..."
mkdir -p nomis_project/{architect,core,shared,memory/architect,logs/architect,tests,scripts}

# architect/__init__.py
cat > nomis_project/architect/__init__.py <<'EOF'
"""Ark — архитектурный модуль для Nomis."""
from .deepseek_engine import DeepseekEngine

__all__ = ["DeepseekEngine"]
EOF

# architect/deepseek_engine.py
cat > nomis_project/architect/deepseek_engine.py <<'EOF'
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
EOF

# shared/memory_bridge.py
cat > nomis_project/shared/memory_bridge.py <<'EOF'
from pathlib import Path

def get_nomis_context(max_chars: int = 2000) -> str:
    root = Path("./memory/nomis")
    if not root.exists():
        return ""
    parts = []
    for name in ("README.md", "nomis_notes.txt"):
        f = root / name
        if f.exists():
            try:
                parts.append(f.read_text(encoding="utf-8")[:1000])
            except Exception:
                continue
    j = root / "nomis_entries.jsonl"
    if j.exists():
        try:
            lines = j.read_text(encoding="utf-8").strip().splitlines()
            tail = lines[-5:]
            parts.append("\n".join(tail))
        except Exception:
            pass
    joined = "\n\n".join(parts)
    if len(joined) > max_chars:
        return joined[-max_chars:]
    return joined
EOF

# core/grain_router.py
cat > nomis_project/core/grain_router.py <<'EOF'
from typing import Dict

class GrainRouter:
    def __init__(self):
        self._engines: Dict[str, object] = {}

    def register(self, name: str, engine) -> None:
        self._engines[name] = engine

    def route(self, grain: str, prompt: str, **kwargs):
        engine = self._engines.get(grain)
        if engine is None:
            raise ValueError(f"Unknown grain: {grain}")
        if grain == "architect" and hasattr(engine, "architect_ask"):
            return engine.architect_ask(prompt, **kwargs)
        if hasattr(engine, "ask"):
            return engine.ask(prompt, **kwargs)
        raise ValueError("Engine has no ask/architect_ask method")
EOF

# scripts/architect_cli.py
cat > nomis_project/scripts/architect_cli.py <<'EOF'
#!/usr/bin/env python3
import argparse
from architect.deepseek_engine import DeepseekEngine

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--prompt", required=False, default="Сделай шаблон модуля для nomis_project/agent")
    p.add_argument("--memory", default="./memory/architect")
    p.add_argument("--model", default="/models/deepseek-coder.gguf")
    args = p.parse_args()

    eng = DeepseekEngine(args.model, args.memory)
    out = eng.architect_ask(args.prompt)
    print("--- RESPONSE ---")
    print(out)

if __name__ == '__main__':
    main()
EOF

# memory/architect/architect.yaml
cat > nomis_project/memory/architect/architect.yaml <<'EOF'
name: Ark
description: |
  Архитектор внутри Nomis — генерирует код, архитектурные схемы и планы.
model_path: /models/deepseek-coder.gguf
memory_dir: ./memory/architect
version: 0.1
preferences:
  max_context_chars: 2000
  save_history: true
EOF

# пустой jsonl
touch nomis_project/memory/architect/architect_entries.jsonl

# пустой gitkeep
touch nomis_project/logs/architect/.gitkeep

# tests/test_deepseek_engine.py
cat > nomis_project/tests/test_deepseek_engine.py <<'EOF'
import tempfile
from architect.deepseek_engine import DeepseekEngine

def test_architect_ask_writes_jsonl(tmp_path):
    memory_dir = tmp_path / "memory_arch"
    memory_dir.mkdir()
    eng = DeepseekEngine(model_path="/models/mock", memory_dir=str(memory_dir))
    resp = eng.architect_ask("Прототип: создай README для модуля X")
    jsonl = memory_dir / "architect_entries.jsonl"
    assert jsonl.exists()
    lines = jsonl.read_text(encoding='utf-8').strip().splitlines()
    assert len(lines) >= 1
    print("OK", resp[:60])
EOF

echo "✅ Каркас Архитектора Ark создан в nomis_project/architect. Можете запускать CLI или интегрировать реальный runner."
