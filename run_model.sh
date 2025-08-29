#!/usr/bin/env bash
# run_model.sh — запуск модели Mistral через llama-run

MODEL_PATH="$HOME/nomis_project/models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf"
PROMPT="$1"

if [ -z "$PROMPT" ]; then
    echo "Usage: $0 \"your prompt here\""
    exit 1
fi

# Запуск модели с настройками по умолчанию
~/nomis_project/llama.cpp/build/bin/llama-run -t 8 --temp 0.7 "$MODEL_PATH" "$PROMPT"
