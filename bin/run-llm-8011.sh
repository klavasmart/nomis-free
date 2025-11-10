#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODEL="${MODEL:-$ROOT/models/deepseek-coder-1.3b-instruct.Q5_K_M.gguf}"
PORT="${PORT:-8011}"
MODEL_ALIAS="${MODEL_ALIAS:-coder}"
LOG_DIR="$ROOT/logs"
LOG="$LOG_DIR/ark-llm.log"
mkdir -p "$LOG_DIR"
pkill -f "llama_cpp.server .* --port $PORT" 2>/dev/null || true
sleep 1

for CTX in 8192 6144 4096; do
  echo ">> starting llama_cpp.server n_ctx=$CTX ..."
  nohup python3 -m llama_cpp.server \
    --model "$MODEL" \
    --model_alias "$MODEL_ALIAS" \
    --chat_format chatml \
    --n_ctx $CTX \
    --n_threads 8 \
    --n_batch 256 \
    --host 127.0.0.1 \
    --port $PORT \
    > "$LOG" 2>&1 &

  sleep 2
  if curl -sf "http://127.0.0.1:$PORT/v1/models" >/dev/null; then
    echo "✅ up on :$PORT (n_ctx=$CTX)"
    exit 0
  fi
  echo "!! failed with n_ctx=$CTX — tail follows:"
  tail -n 40 "$LOG" || true
done

echo "❌ could not start server on :$PORT. See full log: $LOG"
exit 1
