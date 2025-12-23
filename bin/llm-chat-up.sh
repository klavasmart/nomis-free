#!/usr/bin/env bash
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
. "$ROOT/bin/nomis-env.sh" >/dev/null
PORT="${LLM_CHAT_PORT:-8012}"
MODEL_PATH="$NOMIS_DIR/models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf"
MODEL="$(readlink -f "$MODEL_PATH" 2>/dev/null || true)"
[ -n "$MODEL" ] && [ -f "$MODEL" ] || { echo "Нет модели: $MODEL_PATH"; exit 2; }
# если порт занят — выходим тихо
if ss -lnt 2>/dev/null | grep -q ":$PORT "; then
  echo "LLM-chat уже слушает :$PORT"
  exit 0
fi
mkdir -p "$NOMIS_DIR/logs"
# Вариант А: llama_cpp.server (python)
if python3 - <<'PY' >/dev/null 2>&1; then
import importlib,sys; sys.exit(0 if importlib.util.find_spec("llama_cpp") else 1)
PY
then
  nohup python3 -m llama_cpp.server \
    --model "$MODEL" \
    --host 127.0.0.1 --port "$PORT" \
    --model_alias chat \
    --n_ctx 8192 \
    --n_threads "$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)" \
    >> "$NOMIS_DIR/logs/llama_cpp.chat.$PORT.log" 2>&1 &
  echo "→ llama_cpp.server(chat) @:$PORT"
# Вариант Б: llama.cpp C++ server (llama-server)
elif command -v llama-server >/dev/null 2>&1; then
  nohup llama-server -m "$MODEL" \
    -ngl 0 -c 8192 -t "$(nproc 2>/dev/null || echo 4)" \
    -a 127.0.0.1 -p "$PORT" \
    >> "$NOMIS_DIR/logs/llama_cpp.chat.$PORT.log" 2>&1 &
  echo "→ llama-server(chat) @:$PORT"
else
  echo "✗ Не найден ни python llama_cpp.server, ни llama-server"
  exit 3
fi

# Ожидание готовности /v1/models (до ~60с)
for i in $(seq 1 30); do
  curl -sSf "http://127.0.0.1:$PORT/v1/models" >/dev/null && { echo "✓ HTTP $PORT готов"; exit 0; }
  sleep 2
done
echo "✗ HTTP $PORT не ответил"
exit 4
