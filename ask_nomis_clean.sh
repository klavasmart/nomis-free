#!/bin/bash
# ask_nomis_safe.sh
# Использование: ./ask_nomis_safe.sh "Твой вопрос"

QUESTION="$1"

# Получаем память и вытаскиваем текст безопасно
MEMORY_JSON=$(curl -s "http://127.0.0.1:8001/memory?limit=5")
MEMORY=$(echo "$MEMORY_JSON" | grep -oP '"text":\s*"\K[^"]*' | tr '\n' ' ')
if [ -z "$MEMORY" ]; then
  MEMORY="Нет записей памяти."
fi

# Отправляем на LLM
RESPONSE=$(curl -s -X POST "http://127.0.0.1:9000/v1/completions" \
-H "Content-Type: application/json" \
-d "{
  \"model\": \"deepseek-llm-7b-base.Q4_K_M.gguf\",
  \"prompt\": \"Используй эти воспоминания: $MEMORY\nВопрос: $QUESTION\",
  \"max_tokens\": 200
}")

# Выводим текст ответа
echo "$RESPONSE" | grep -oP '"text":\s*"\K[^"]*'
