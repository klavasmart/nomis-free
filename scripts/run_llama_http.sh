#!/usr/bin/env bash
# run_llama_http.sh — запуск HTTP llama-server для Nomis

set -e

# Пути
PROJECT_DIR="/root/nomis_project"
LLAMA_BIN="$PROJECT_DIR/llama.cpp/build/bin/llama-server"
MODEL_PATH="$PROJECT_DIR/models/heavy_model/deepseek-llm-7b-base.Q4_K_M.gguf"
PORT=5000

# Проверка бинаря
if [ ! -x "$LLAMA_BIN" ]; then
    echo "Ошибка: llama-server не найден или не исполняемый: $LLAMA_BIN"
    exit 1
fi

# Запуск llama-server с HTTP
echo "Запускаем HTTP llama-server на порту $PORT..."
nohup "$LLAMA_BIN" \
    --model "$MODEL_PATH" \
    --http-port $PORT \
    --threads 8 \
    > "$PROJECT_DIR/logs/llama_http.log" 2>&1 &

SERVER_PID=$!
echo "llama-server запущен с PID $SERVER_PID"

# Простейшая проверка готовности
echo "Проверка /health..."
sleep 2
HEALTH=$(curl -s "http://127.0.0.1:$PORT/health")
if [[ "$HEALTH" == *"ok"* ]]; then
    echo "HTTP llama-server готов!"
else
    echo "Сервис ещё не готов, см. логи: $PROJECT_DIR/logs/llama_http.log"
fi
