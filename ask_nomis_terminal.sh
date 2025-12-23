#!/usr/bin/env bash
set -euo pipefail
PROMPT="${1:-}"
[ -z "$PROMPT" ] && { echo "usage: $0 \"ваш вопрос\""; exit 1; }

BASE="${LLM_URL:-http://127.0.0.1:8000/v1}"
MODEL="${NOMIS_MODEL:-nomis}"
BASE="$(bash -lc 'f(){ b="${1%/}"; [[ "$b" == *"/v1" ]] || b="$b/v1"; printf "%s" "$b"; }; f '"$BASE"'' )"

curl -sS -X POST "${BASE}/chat/completions" \
  -H "Content-Type: application/json" \
  -d "$(jq -n --arg m "$MODEL" --arg p "$PROMPT" \
        '{model:$m, messages:[{role:"user", content:$p}], max_tokens:256, temperature:0.3}')" \
| python3 - <<'PY'
import sys, json
try:
  r=json.load(sys.stdin)
  print(r["choices"][0]["message"]["content"].strip())
except Exception as e:
  sys.stdout.write(sys.stdin.read() or f"[parse error] {e}\n")
PY
