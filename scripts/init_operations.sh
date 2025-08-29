#!/bin/bash
# init_operations.sh — создаёт OPERATIONS.md и открывает в nano

FILE="$HOME/nomis_project/OPERATIONS.md"

# Проверка, существует ли папка проекта
if [ ! -d "$HOME/nomis_project" ]; then
  echo "Ошибка: папка ~/nomis_project не найдена."
  exit 1
fi

# Создание файла с шаблоном OPERATIONS.md
cat > "$FILE" <<'EOF'
# Nomis / Naura — OPERATIONS (мини-карта, актуализация)

**Проект:** ~/nomis_project  
**Система:** WSL2 / Ubuntu (локально)  
**Ветка:** локально / WSL2 Ubuntu  

---

## 1. Краткая сводка — что уже реализовано

- **Сборка llama.cpp:** бинарь находится в  
  `~/nomis_project/llama.cpp/build/bin/llama-run`  
- **Модель (quantized):**  
  `~/nomis_project/models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf`  
- **Memory Engine (FastAPI):** `~/nomis_project/memory_engine/memory_server.py` — порт **8001**  
- **Agent (FastAPI):** `~/nomis_project/agent/agent_server.py` — порт **8002**  
- **Mini Web UI (dev):** `~/nomis_project/jan/mini_app.py` — порт **1337** (частично)  
- **Supervisor:** конфиг в `/etc/supervisor/conf.d/nomis.conf`  
- **Watchdog:** `~/nomis_project/scripts/watchdog_systemd.py`  
- **Логи:** `~/nomis_project/logs/`  

...

## 12. Что лучше добавить / сделать дальше (приоритеты)

1. Реализовать `/health` и `/ready` во всех сервисах.  
2. Сделать `env.example` и вынести все пути в одно место.  
3. Реализовать `scripts/summarize_continuum.py` и cron-job для свитков.  
4. Подключение FAISS/Chroma для RAG.  
5. Web UI — закончить страницу и подключить POST к Agent.  
6. Голосовой модуль (STT/TTS).  
7. Persistent LLM — переключить agent на `llama-server`.  
8. HTTPS + nginx при необходимости.  
9. Документация: `ARCHITECTURE.md` и `OPERATIONS.md`.  
EOF

# Открытие файла в nano
nano "$FILE"
