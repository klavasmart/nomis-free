import time

from core.memory_proxy import ensure_memory_files

# Инициализация памяти
ensure_memory_files()
print("Memory OK")
print("[init_memory] Memory initialization complete")

# Держим процесс живым для Supervisor
try:
    while True:
        time.sleep(10)
except KeyboardInterrupt:
    print("[init_memory] Stopped")
