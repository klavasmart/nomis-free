#!/bin/bash
# Запуск llama-server через HTTP (порт 5000)
set -e

ROOT="$(dirname "$(realpath "$0")")/.."
MODEL="$ROOT/models/heavy_model/deepseek-llm-7b-base.Q4_K_M.gguf"
BIN="$ROOT/llama.cpp/build/bin/llama-server"
PORT=5000

echo "Запускаем HTTP llama-server на порту $PORT..."
"$BIN" --port $PORT --model "$MODEL" &
LLAMA_PID=$!

sleep 2
echo "llama-server запущен с PID $LLAMA_PID"
echo "Проверка /health..."
curl -s "http://127.0.0.1:$PORT/health" || echo "Не отвечает"
curl -s "http://127.0.0.1:$PORT/ready" || echo "Не готов"

echo "Готово. Для остановки: kill $LLAMA_PID"

