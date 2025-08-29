#!/bin/bash
PROMPT="$1"

curl -s -X POST "http://127.0.0.1:9000/v1/completions" \
-H "Content-Type: application/json" \
-d '{
  "model": "deepseek-llm-7b-base.Q4_K_M.gguf",
  "prompt": "You are Nomis, a helpful assistant. Answer in plain text only. DO NOT include code, formulas, examples, or instructions. User question: '"$PROMPT"'",
  "max_tokens": 150,
  "temperature": 0.7
}' | python3 -c "import sys,json,re; r=json.load(sys.stdin); print(re.sub(r'```.*?```','',r['choices'][0]['text'],flags=re.DOTALL).strip())"
