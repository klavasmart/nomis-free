class SharedMemoryBridge:
    """Заглушка: доступ к общей памяти Nomis."""

    def __init__(self):
        self.context = ">>> [Shared Nomis Memory Context]"

    def get_context(self):
        return self.context

    def update_context(self, new_context: str):
        self.context = new_context
