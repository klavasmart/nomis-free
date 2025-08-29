#!/bin/bash
# ───────────────────────────────
# Скрипт старта Nomis
# ───────────────────────────────

echo "🔹 1️⃣ Завершаем все старые uvicorn процессы..."
pkill -f "uvicorn" 2>/dev/null

echo "🔹 2️⃣ Проверяем и создаём необходимые файлы памяти..."
mkdir -p memory/continuum memory_engine/svitki memory_engine/Identity
touch memory/short_term.json memory/macro_summaries.json memory/retrieval_index.json

echo "🔹 3️⃣ Строим retrieval index..."
python core/retrieval_indexer.py

echo "🔹 4️⃣ Инициализация short-term и macro..."
python core/memory_proxy.py --test
python core/memory_proxy.py --query "Привет, Nomis"

echo "🔹 5️⃣ Запуск Memory Engine..."
uvicorn memory_engine.memory_server:app --host 127.0.0.1 --port 8001 --reload &

echo "🔹 6️⃣ Запуск Agent..."
uvicorn agent.agent_server:app --host 127.0.0.1 --port 8002 --reload &

echo "🔹 7️⃣ Запуск Mini UI..."
uvicorn jan.mini_app:app --host 127.0.0.1 --port 8003 --reload &

echo "🔹 8️⃣ Проверка запущенных uvicorn процессов..."
ps aux | grep uvicorn

echo "✅ Nomis стек поднят и готов к использованию!"
echo "Mini UI: http://127.0.0.1:8003/"
echo "Agent API: http://127.0.0.1:8002/ask"
echo "Memory API: http://127.0.0.1:8001/health"
