#!/usr/bin/env bash
# ask.sh — простой запрос к Nomis через API

if [ $# -lt 1 ]; then
  echo "Usage: $0 <text> [prompt] [context_csv]"
  exit 1
fi

TEXT="$1"
PROMPT="${2:-}"
CONTEXT_CSV="${3:-}"

# Преобразуем CSV контекст в JSON-массив
IFS=',' read -ra CTX_ARR <<< "$CONTEXT_CSV"
CONTEXT_JSON=$(printf '"%s",' "${CTX_ARR[@]}")
CONTEXT_JSON="[${CONTEXT_JSON%,}]"

# Формируем JSON для POST
JSON=$(jq -n \
  --arg text "$TEXT" \
  --arg prompt "$PROMPT" \
  --argjson context "$CONTEXT_JSON" \
  '{text:$text, prompt:$prompt, context:$context}')

# Выполняем POST-запрос и выводим только answer
curl -s -X POST http://127.0.0.1:8002/ask \
  -H 'Content-Type: application/json' \
  -d "$JSON" | jq -r '.answer'

