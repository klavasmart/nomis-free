#!/usr/bin/env bash
set -euo pipefail
QUESTION="${1:-}"
[ -z "$QUESTION" ] && { echo "usage: $0 \"ваш вопрос\""; exit 1; }

BASE="${LLM_URL:-http://127.0.0.1:8000/v1}"
MODEL="${NOMIS_MODEL:-nomis}"
BASE="$(bash -lc 'f(){ b="${1%/}"; [[ "$b" == *"/v1" ]] || b="$b/v1"; printf "%s" "$b"; }; f '"$BASE"'' )"

MEMORY="$(curl -fsS "http://127.0.0.1:8001/memory?limit=3" 2>/dev/null | \
  python3 - <<'PY' || true
import sys, json
try:
  j=json.load(sys.stdin); 
  print("\n".join((r.get("text","") or "") for r in j.get("results",[])[:3]))
except Exception: pass
PY
)"
PROMPT="Используй эти воспоминания (если есть): ${MEMORY}\n\nВопрос: ${QUESTION}"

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
