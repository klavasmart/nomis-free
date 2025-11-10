import time

from core.memory_proxy import ensure_memory_files

# Инициализация памяти
ensure_memory_files()
print("Memory OK")
print("[startup_test] Memory initialization complete")


# Заглушка Orchestrator
class Orchestrator:
    def __init__(self):
        print("[startup_test] Orchestrator запущен")

    def run(self):
        print("[startup_test] Orchestrator работает. Ctrl+C для выхода.")
        try:
            while True:
                time.sleep(5)
        except KeyboardInterrupt:
            print("[startup_test] Orchestrator остановлен")


# Запуск
orch = Orchestrator()
orch.run()
print("[startup_test] Startup complete")
