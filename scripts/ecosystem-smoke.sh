#!/bin/sh
# Nomis ecosystem smoke-check: restarts services, probes HTTP endpoints,
# exercises memory search, and runs targeted pytest suites.

set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
NOMISCTL_CMD="$PYTHON_BIN bin/nomisctl"
HOST="${NOMIS_HOST:-127.0.0.1}"
PORT="${NOMIS_PORT:-8090}"
LOG_DIR="$ROOT/logs"
RESULT=0

log() {
    printf '%s\n' "$*"
}

run_step() {
    desc="$1"
    shift
    log "[step] $desc"
    if "$@"; then
        log "[ok]   $desc"
    else
        code=$?
        log "[fail] $desc (exit $code)"
        RESULT=1
    fi
    log ""
}

check_port() {
    host="$1"
    port="$2"
    if command -v ss >/dev/null 2>&1; then
        ss -ltn | grep -q "${host}:${port} "
        return $?
    fi
    if command -v netstat >/dev/null 2>&1; then
        netstat -ltn | grep -q "${host}:${port}"
        return $?
    fi
    log "[warn] Neither ss nor netstat is available; assuming port ready."
    return 0
}

wait_for_port() {
    host="$1"
    port="$2"
    attempts=40
    while [ "$attempts" -gt 0 ]; do
        if check_port "$host" "$port"; then
            return 0
        fi
        attempts=$((attempts - 1))
        sleep 1
    done
    return 1
}

mkdir -p "$LOG_DIR"
log "Nomis ecosystem smoke-check (host=$HOST port=$PORT)"
log "Using PYTHON_BIN=$PYTHON_BIN"
log ""

run_step "Restart nomis-web" sh -c "$NOMISCTL_CMD restart"
run_step "Wait for port $HOST:$PORT" wait_for_port "$HOST" "$PORT"

run_step "Probe /models/health" curl -sS "http://$HOST:$PORT/models/health" -H 'content-type: application/json'
run_step "Probe /process ping" curl -sS -X POST "http://$HOST:$PORT/process" -H 'content-type: application/json' -d '{"text":"ping"}'
run_step "Probe /process SSE" curl -sS -N -X POST "http://$HOST:$PORT/process/sse" -H 'content-type: application/json' -d '{"text":"ping"}'
run_step "Memory search alpha OR gamma" curl -sS "http://$HOST:$PORT/memory/search?q=alpha%20OR%20gamma&k=3"
run_step "Memory search \"ARCHITECTURE\"" curl -sS "http://$HOST:$PORT/memory/search?q=%22ARCHITECTURE%22&k=5"

run_step "Targeted pytest API/memory" sh -c "$PYTHON_BIN -m pytest -q \
  tests/test_api.py::test_process_and_memory \
  tests/test_api.py::test_process_idempotent \
  tests/test_api.py::test_process_sse \
  tests/test_api.py::test_fts5_search \
  tests/test_codememory.py::test_phrase_search_architecture \
  tests/test_codememory_roundtrip.py::test_add_and_phrase_search"

run_step "Extended pytest hits/phrase/contract" sh -c "$PYTHON_BIN -m pytest -q \
  tests/test_hits_normalize.py \
  tests/test_phrase_tolerant.py \
  tests/test_process_contract.py"

if [ "$RESULT" -eq 0 ]; then
    log "All smoke-check steps completed successfully."
else
    log "Smoke-check completed with failures. See output above."
fi

exit "$RESULT"
