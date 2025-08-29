#!/bin/bash

QUESTION="$1"

# Получаем последние 5 записей памяти
MEMORY=$(curl -s "http://127.0.0.1:8001/memory?limit=5" | jq -r '.results[].text' | tr '\n' ' ')

# Формируем JSON для LLM
JSON=$(jq -n --arg prompt "Используй эти воспоминания: $MEMORY \n\n$QUESTION" \
         --arg model "deepseek-llm-7b-base.Q4_K_M.gguf" \
         '{model: $model, prompt: $prompt, max_tokens: 200}')

# Отправляем запрос к LLM и получаем только чистый текст ответа
RESPONSE=$(curl -s -X POST "http://127.0.0.1:9000/v1/completions" \
     -H "Content-Type: application/json" \
     -d "$JSON" | jq -r '.choices[0].text' | sed 's/\\n/\n/g' | sed '/^memory:/d' | sed '/^user:/d')

# Показываем ответ
echo -e "$RESPONSE"

# Сохраняем ответ в память Nomis
MEMORY_JSON=$(jq -n --arg title "Ответ Nomis" --arg text "$RESPONSE" '{title: $title, text: $text}')
curl -s -X POST "http://127.0.0.1:8001/memory" -H "Content-Type: application/json" -d "$MEMORY_JSON" > /dev/null
