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
