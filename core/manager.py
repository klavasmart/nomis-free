"""CoreManager - register and manage grains (architect, assistant, chronicle...)"""

from core.grain_router import GrainRouter


class CoreManager:
    def __init__(self):
        self.router = GrainRouter()

    def register_grain(self, name: str, engine):
        self.router.register(name, engine)

    def ask(self, grain: str, prompt: str, **kwargs):
        return self.router.route(grain, prompt, **kwargs)
