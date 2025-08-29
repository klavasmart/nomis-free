#!/bin/bash
# ask_nomis_direct.sh

QUESTION="$1"

curl -s -X POST "http://127.0.0.1:9000/v1/completions" \
-H "Content-Type: application/json" \
-d "{
  \"model\": \"deepseek-llm-7b-base.Q4_K_M.gguf\",
  \"prompt\": \"$QUESTION\",
  \"max_tokens\": 200
}" | python3 -c "import sys, json; print(json.load(sys.stdin)['choices'][0]['text'])"
