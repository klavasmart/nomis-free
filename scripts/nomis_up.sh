exit 0  # disabled by Nomis (temp)
#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGS="$ROOT/logs"; mkdir -p "$LOGS"

LLM_HOST=127.0.0.1; LLM_PORT=8010; LLM_URL="http://$LLM_HOST:$LLM_PORT/v1"
WEB_HOST=127.0.0.1; WEB_PORT=8090; WEB_URL="http://$WEB_HOST:$WEB_PORT"

MODEL_PATH="$ROOT/models/active/current.gguf"
MODEL_ALIAS="nomis"; CHAT_FORMAT="llama-2"

echo ">> compile"; python -m compileall "$ROOT/core" "$ROOT/interfaces" >/dev/null || true

echo ">> kill old listeners (:8010, :8090)"
"$ROOT/scripts/nomis_stop.sh" || true

echo ">> start llama_cpp.server (alias=$MODEL_ALIAS, chat_format=$CHAT_FORMAT)"
nohup python -m llama_cpp.server \
  --model "$MODEL_PATH" \
  --model_alias "$MODEL_ALIAS" \
  --chat_format "$CHAT_FORMAT" \
  --n_ctx 2048 --n_batch 64 --n_ubatch 64 --n_threads "$(nproc)" \
  --host "$LLM_HOST" --port "$LLM_PORT" \
  > "$LOGS/llama_cpp.server.log" 2>&1 &
LLM_PID=$!; echo "LLM PID: $LLM_PID  (logs: $LOGS/llama_cpp.server.log)"

echo ">> wait LLM /v1/models (id=$MODEL_ALIAS)"
for i in {1..240}; do
  if curl -fsS "$LLM_URL/models" | jq -e ".data[]|select(.id==\"$MODEL_ALIAS\")" >/dev/null; then
    echo "LLM is up."
    break
  fi
  sleep 1
  kill -0 "$LLM_PID" 2>/dev/null || { echo "LLM died, tail:"; tail -n 120 "$LOGS/llama_cpp.server.log"; exit 1; }
done

echo ">> start nomis-web (uvicorn) with ENV"
nohup env NOMIS_MODEL="$MODEL_ALIAS" NOMIS_SSE_MIN_EMIT_CHARS=96 NOMIS_SSE_MAX_LATENCY=0.30 \
  uvicorn interfaces.nomis_service:app --host "$WEB_HOST" --port "$WEB_PORT" --workers 1 \
  > "$LOGS/nomis-web.log" 2>&1 &
WEB_PID=$!; echo "WEB PID: $WEB_PID  (logs: $LOGS/nomis-web.log)"

echo ">> wait web /core/status"
for i in {1..60}; do
  if curl -fsS "$WEB_URL/core/status" >/dev/null; then break; fi
  sleep 1
  kill -0 "$WEB_PID" 2>/dev/null || { echo "Web died, tail:"; tail -n 120 "$LOGS/nomis-web.log"; exit 1; }
done

echo ">> negotiated config"; curl -fsS "$WEB_URL/core/status" | jq '.llm'
echo ">> LLM health";        curl -fsS "$WEB_URL/models/health" | jq .
echo ">> SSE smoke (phrases)"; curl -sN "$WEB_URL/process/sse" -H "Accept: text/event-stream" -H "Content-Type: application/json" -d "{\"text\":\"Собери архитектуру Nomis с пайплайном RAG и метриками\"}" | sed -n "1,60p" || true
echo "OK."
