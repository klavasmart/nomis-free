#!/bin/bash
# ask_nomis_clean_prompt.sh

QUESTION="$1"

PROMPT="Привет, Nomis. Ответь кратко на вопрос: $QUESTION"

curl -s -X POST "http://127.0.0.1:9000/v1/completions" \
-H "Content-Type: application/json" \
-d "{\"model\":\"deepseek-llm-7b-base.Q4_K_M.gguf\",\"prompt\":\"$PROMPT\",\"max_tokens\":150}" \
| python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    print(data['choices'][0]['text'].strip())
except Exception:
    print('Ошибка: нет ответа от модели')
"
