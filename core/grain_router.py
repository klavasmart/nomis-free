from architect.deepseek_engine import DeepseekEngine
from pathlib import Path

class GrainRouter:
    def __init__(self):
        self.ark = DeepseekEngine(memory_path=Path("memory/architect/"))

    def route(self, grain: str, prompt: str):
        if grain.lower() == "ark":
            return self.ark.ask(prompt)
        else:
            return f"Unknown grain: {grain}"
