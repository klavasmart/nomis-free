#!/bin/bash
# ask_nomis_safe2.sh
# Использование: ./ask_nomis_safe2.sh "Твой вопрос"

QUESTION="$1"

# Получаем последние 5 записей памяти
MEMORY_JSON=$(curl -s "http://127.0.0.1:8001/memory?limit=5")

# Извлекаем текст, если память пустая — ставим сообщение
MEMORY=$(echo "$MEMORY_JSON" | grep -oP '"text":\s*"\K[^"]*' | tr '\n' ' ')
if [ -z "$MEMORY" ]; then
  MEMORY="Нет предыдущих записей памяти."
fi

# Запрос к LLM
RESPONSE=$(curl -s -X POST "http://127.0.0.1:9000/v1/completions" \
-H "Content-Type: application/json" \
-d "{
  \"model\": \"deepseek-llm-7b-base.Q4_K_M.gguf\",
  \"prompt\": \"Используй эти воспоминания: $MEMORY\nВопрос: $QUESTION\",
  \"max_tokens\": 200
}")

# Чистый вывод
echo "$RESPONSE" | sed -e 's/\\n/\n/g' -e 's/\\"/"/g' | grep -oP '"text":\s*"\K.*'
