#!/bin/bash

PROMPT="$1"

curl -s -X POST "http://127.0.0.1:9000/v1/completions" \
-H "Content-Type: application/json" \
-d "{
  \"model\": \"deepseek-llm-7b-base.Q4_K_M.gguf\",
  \"prompt\": \"$PROMPT\",
  \"max_tokens\": 200,
  \"temperature\": 0.7
}" | python3 -c "import sys, json; r=json.load(sys.stdin); print(r['choices'][0]['text'].strip())"
