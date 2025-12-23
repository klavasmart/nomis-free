#!/bin/bash
# --------------------------------------------
# Nomis / Naura — запуск LLaMA-сервера
# Автоматический выбор модели, правильный путь к бинарю
# --------------------------------------------

# Настройки
PORT=8000
BIN_PATH="$HOME/nomis_project/llama.cpp/build/bin/llama-server"

# Проверяем наличие бинаря
if [ ! -f "$BIN_PATH" ]; then
    echo "Ошибка: бинарь llama-server не найден по пути $BIN_PATH"
    exit 1
fi

# Выбор модели (приоритет: heavy_model > mistral-7b)
if [ -f "$HOME/nomis_project/models/heavy_model/deepseek-llm-7b-base.Q4_K_M.gguf" ]; then
    MODEL="$HOME/nomis_project/models/heavy_model/deepseek-llm-7b-base.Q4_K_M.gguf"
elif [ -f "$HOME/nomis_project/models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf" ]; then
    MODEL="$HOME/nomis_project/models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf"
else
    echo "Ошибка: ни одна модель не найдена!"
    exit 1
fi

echo "Запуск LLaMA-сервера..."
echo "Бинарь: $BIN_PATH"
echo "Модель: $MODEL"
echo "Порт: $PORT"

# Запуск сервера
ABS_MODEL="$(readlink -f "$MODEL")"
"$BIN_PATH" --port "$PORT" --model "$ABS_MODEL"
