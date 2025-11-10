#!/usr/bin/env bash
set -Eeuo pipefail
MODEL="${MODEL:-/root/models/deepseek-coder-1.3b-instruct.Q5_K_M.gguf}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8012}"
N_CTX="${N_CTX:-4096}"
N_THREADS="${N_THREADS:-8}"
LLAMA_SERVER="/root/llama.cpp/build/bin/llama-server"

exec "$LLAMA_SERVER" \
  -m "$MODEL" \
  --host "$HOST" \
  --port "$PORT" \
  --ctx-size "$N_CTX" \
  -t "$N_THREADS" \
  --chat-template chatml \
  --embedding
