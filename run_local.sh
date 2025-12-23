#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export PYTHONPATH="$ROOT${PYTHONPATH:+":$PYTHONPATH"}"

export LLM_PORT="${LLM_PORT:-8000}"
export LLM_BIND_HOST="${LLM_BIND_HOST:-0.0.0.0}"
export LLM_HOST="${LLM_HOST:-127.0.0.1}"
export NOMIS_MODEL="${NOMIS_MODEL:-nomis}"
export LLM_URL="${LLM_URL:-http://$LLM_HOST:$LLM_PORT/v1}"
export NOMIS_LLM_BACKEND="${NOMIS_LLM_BACKEND:-llm_engine.local_llama_backend.LocalLlamaBackend}"
USE_LOCAL_BACKEND=0
if [[ "$NOMIS_LLM_BACKEND" == "llm_engine.local_llama_backend.LocalLlamaBackend" ]]; then
    USE_LOCAL_BACKEND=1
fi

LLM_MODEL_PATH="${NOMIS_LOCAL_MODEL_PATH:-$ROOT/models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf}"
if LLM_MODEL_PATH="$(readlink -f "$LLM_MODEL_PATH" 2>/dev/null)"; then
    :
else
    echo "[nomis] unable to resolve absolute path for model" >&2
    exit 1
fi
LLM_CHAT_FORMAT="${NOMIS_LLM_CHAT_FORMAT:-chatml}"
LLM_CTX="${NOMIS_LLM_CTX:-4096}"
LLM_THREADS="${NOMIS_LLM_THREADS:-8}"
LLM_GPU_LAYERS="${NOMIS_LLM_GPU_LAYERS:-0}"
LLM_LOG="${NOMIS_LLM_LOG:-$ROOT/logs/llama_cpp.server.log}"
mkdir -p "$ROOT/logs"

check_llm() {
    python3 - <<'PY'
import http.client, os, sys
host = os.getenv("LLM_HOST", "127.0.0.1")
port = int(os.getenv("LLM_PORT", "8000"))
try:
    conn = http.client.HTTPConnection(host, port, timeout=2)
    conn.request("GET", "/v1/models")
    resp = conn.getresponse()
    sys.exit(0 if resp.status == 200 else 1)
except Exception:
    sys.exit(1)
PY
}

start_llm() {
    if [[ ! -f "$LLM_MODEL_PATH" ]]; then
        echo "[nomis] model file not found at $LLM_MODEL_PATH" >&2
        echo "        Set NOMIS_LOCAL_MODEL_PATH to your GGUF file." >&2
        return 1
    fi
    echo "[nomis] starting local llama_cpp.server on $LLM_BIND_HOST:$LLM_PORT"
    echo "        model: $LLM_MODEL_PATH"
    local cmd=(python3 -m llama_cpp.server
        --model "$LLM_MODEL_PATH"
        --model_alias "$NOMIS_MODEL"
        --host "$LLM_BIND_HOST"
        --port "$LLM_PORT"
        --chat_format "$LLM_CHAT_FORMAT"
        --n_ctx "$LLM_CTX"
        --n_threads "$LLM_THREADS")
    if [[ "$LLM_GPU_LAYERS" -gt 0 ]]; then
        cmd+=(--n_gpu_layers "$LLM_GPU_LAYERS")
    fi
    "${cmd[@]}" >"$LLM_LOG" 2>&1 &
    NOMIS_LLM_PID=$!
    echo "[nomis] waiting for llama server to become ready..."
    for _ in {1..180}; do
        if check_llm; then
            echo "[nomis] llama server is ready"
            return 0
        fi
        sleep 1
    done
    echo "[nomis] llama server did not become ready in time" >&2
    return 1
}

if [[ "$USE_LOCAL_BACKEND" -eq 0 ]]; then
    if ! check_llm; then
        if [[ "${NOMIS_AUTOSTART_LLM:-1}" == "1" ]]; then
            start_llm || echo "[nomis] continuing without auto-started LLM" >&2
        else
            echo "[nomis] llama server not reachable on $LLM_URL" >&2
            echo "        Start it manually or set NOMIS_AUTOSTART_LLM=1" >&2
        fi
    else
        echo "[nomis] detected running llama server at $LLM_URL"
    fi
else
    echo "[nomis] using local llama backend ($NOMIS_LLM_BACKEND), skipping HTTP checks"
fi

echo "[nomis] launching lightweight HTTP service"
python3 "$ROOT/interfaces/service.py" "$@"
status=$?
if [[ -n "${NOMIS_LLM_PID:-}" ]]; then
    kill "$NOMIS_LLM_PID" 2>/dev/null || true
fi
exit $status
