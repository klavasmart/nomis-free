#!/usr/bin/env bash
# ───────────────────────────────
# Nomis launcher: full local stack
# ───────────────────────────────
set -e

echo "🧠  [Nomis Launcher] Initializing local ecosystem..."

# === CONFIG ===
LLM_PORT=8000
NOMIS_PORT=8090
MODEL_PATH="models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf"
VENV="dml-env"

# === CHECK MODEL SERVER ===
ABS_MODEL_PATH="$(readlink -f "$MODEL_PATH")"
if ! sudo lsof -i :$LLM_PORT >/dev/null 2>&1; then
  echo "🚀  Starting LlamaCPP model server on port $LLM_PORT..."
  nohup conda run -n "$VENV" python -m llama_cpp.server \
    --model "$ABS_MODEL_PATH" \
    --port "$LLM_PORT" \
    --chat_format chatml \
    --n_ctx 4096 \
    --n_threads 8 \
    --host 0.0.0.0 \
    > logs/llama_cpp.out.log 2>&1 &
  sleep 5
else
  echo "✅  LlamaCPP already running on :$LLM_PORT"
fi

# === CHECK NOMIS WEB ===
if sudo lsof -i :$NOMIS_PORT >/dev/null 2>&1; then
  echo "⚠️  Port $NOMIS_PORT already in use, killing old Nomis..."
  sudo fuser -k "$NOMIS_PORT"/tcp || true
fi

echo "🌐  Launching Nomis web service..."
export LLM_URL="http://127.0.0.1:${LLM_PORT}/v1"
export NOMIS_MODEL="nomis"
export NOMIS_PORT="$NOMIS_PORT"
conda run -n "$VENV" python -m interfaces.nomis_service > logs/nomis_web.out.log 2>&1 &

# === WAIT AND CHECK STATUS ===
echo "⏳  Waiting for Nomis to initialize..."
sleep 8

echo "🔍  Checking readiness..."
curl -s http://127.0.0.1:${NOMIS_PORT}/ready | jq '.'

echo "✅  If ok=true and degraded=false — your local GPTChat+Memory is alive!"
echo "Use:   curl -s -X POST http://127.0.0.1:${NOMIS_PORT}/process -H 'Content-Type: application/json' -d '{\"text\":\"привет\"}' | jq ."
