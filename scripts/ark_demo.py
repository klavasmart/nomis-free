#!/usr/bin/env python3
"""
Simple demo: registers DeepseekEngine as 'architect' and runs a sample query.
"""

from core.manager import CoreManager
from architect.deepseek_engine import DeepseekEngine
import sys

sys.path.insert(0, ".")  # ensure local imports work


def main():
    eng = DeepseekEngine(
        model_path="/root/nomis_project/models/fast_model/deepseek-coder-1.3b-instruct.Q3_K_S.gguf",
        memory_dir="/root/nomis_project/memory/architect",
        runner_path="/root/nomis_project/llama.cpp/build/bin/llama-run",
        stream=False,
    )
    core = CoreManager()
    core.register_grain("architect", eng)
    prompt = "Сгенерируй структуру CLI для управления Nomis"
    print("=== Asking architect ===")
    out = core.ask("architect", prompt)
    print("\n=== Response ===\n")
    print(out[:4000])


if __name__ == "__main__":
    main()
