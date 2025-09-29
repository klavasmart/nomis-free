#!/usr/bin/env bash
set -euo pipefail

BASE_DEFAULT="http://127.0.0.1:8010/v1"
MODEL_DEFAULT="nomis"

ensure_v1() {
  local b="${1%/}"
  [[ "$b" == *"/v1" ]] || b="$b/v1"
  printf "%s" "$b"
}

mk_generic() {
  cat <<'GEN'
#!/usr/bin/env bash
set -euo pipefail
PROMPT="${1:-}"
[ -z "$PROMPT" ] && { echo "usage: $0 \"ваш вопрос\""; exit 1; }

BASE="${LLM_URL:-__BASE__}"
MODEL="${NOMIS_MODEL:-__MODEL__}"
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
GEN
}

mk_memory() {
  cat <<'MEM'
#!/usr/bin/env bash
set -euo pipefail
QUESTION="${1:-}"
[ -z "$QUESTION" ] && { echo "usage: $0 \"ваш вопрос\""; exit 1; }

BASE="${LLM_URL:-__BASE__}"
MODEL="${NOMIS_MODEL:-__MODEL__}"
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
MEM
}

# --- файлы к ретаргету ---
files=( \
  "./ask_nomis.sh"
  "./ask_nomis_chat.sh"
  "./ask_nomis_clean.sh"
  "./ask_nomis_clean_prompt.sh"
  "./ask_nomis_cleaner.sh"
  "./ask_nomis_direct.sh"
  "./ask_nomis_safe.sh"
  "./ask_nomis_safe2.sh"
  "./ask_nomis_simple.sh"
  "./ask_nomis_terminal.sh"
)

for f in "${files[@]}"; do
  if [[ -f "$f" ]]; then
    mk_generic | sed -e "s|__BASE__|$BASE_DEFAULT|g" -e "s|__MODEL__|$MODEL_DEFAULT|g" > "$f"
    chmod +x "$f"
    echo "[ok] rewrote $f -> chat/completions @ ${BASE_DEFAULT}, model=${MODEL_DEFAULT}"
  fi
done

# отдельный — память
if [[ -f "./ask_nomis_memory.sh" ]]; then
  mk_memory | sed -e "s|__BASE__|$BASE_DEFAULT|g" -e "s|__MODEL__|$MODEL_DEFAULT|g" > "./ask_nomis_memory.sh"
  chmod +x "./ask_nomis_memory.sh"
  echo "[ok] rewrote ./ask_nomis_memory.sh (memory-aware)"
fi

# починка путей к service_config.yaml в двух python-скриптах
if grep -q ' / "service_config.yaml"' scripts/insert_llm_helpers.py 2>/dev/null; then
  sed -i 's|/ "service_config.yaml"|/ "config" / "service_config.yaml"|g' scripts/insert_llm_helpers.py
  echo "[ok] fixed path in scripts/insert_llm_helpers.py"
fi
if grep -q ' / "service_config.yaml"' scripts/patch_models_health.py 2>/dev/null; then
  sed -i 's|/ "service_config.yaml"|/ "config" / "service_config.yaml"|g' scripts/patch_models_health.py
  echo "[ok] fixed path in scripts/patch_models_health.py"
fi

echo
echo "Done. Test examples:"
echo "  ./ask_nomis.sh \"ping\""
echo "  NOMIS_MODEL=nomis LLM_URL=http://127.0.0.1:8010/v1 ./ask_nomis_memory.sh \"кратко опиши архитектуру\""
