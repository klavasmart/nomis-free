#!/bin/bash
# ask_nomis_memory.sh

QUESTION="$1"

# Получаем последние 3 записи памяти
MEMORY=$(curl -s "http://127.0.0.1:8001/memory?limit=3" | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    for item in data.get('results', []):
        print(item.get('text',''))
except:
    pass
")

# Формируем prompt с контекстом памяти
PROMPT="Используй эти воспоминания: $MEMORY\n\nUser: $QUESTION\nNomis:"

curl -s -X POST "http://127.0.0.1:9000/v1/completions" \
-H "Content-Type: application/json" \
-d "{\"model\":\"deepseek-llm-7b-base.Q4_K_M.gguf\",\"prompt\":\"$PROMPT\",\"max_tokens\":150}" \
| python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    print(data['choices'][0]['text'].strip())
except:
    print('Ошибка: нет ответа от модели')
"
