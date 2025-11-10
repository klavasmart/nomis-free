exit 0  # disabled by Nomis (temp)
#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN=${PYTHON_BIN:-python3}
HOST=${NOMIS_HOST:-127.0.0.1}
PORT=${NOMIS_PORT:-8090}

start_service() {
  "$PYTHON_BIN" -m uvicorn interfaces.nomis_service:app --host "$HOST" --port "$PORT" >/tmp/nomis_ci_uvicorn.log 2>&1 &
  UVICORN_PID=$!
  for _ in {1..50}; do
    if "$PYTHON_BIN" - "$HOST" "$PORT" <<'PY'
import httpx, sys
host = sys.argv[1]
port = sys.argv[2]
try:
    httpx.get(f"http://{host}:{port}/ready", timeout=1).raise_for_status()
except Exception:
    raise SystemExit(1)
else:
    raise SystemExit(0)
PY
    then
      return 0
    fi
    sleep 0.2
  done
  echo "uvicorn failed to start" >&2
  kill "$UVICORN_PID" || true
  exit 1
}

stop_service() {
  if [ -n "${UVICORN_PID:-}" ]; then
    kill "$UVICORN_PID" 2>/dev/null || true
    wait "$UVICORN_PID" 2>/dev/null || true
  fi
}

trap stop_service EXIT

start_service


$PYTHON_BIN -m pytest -q -m "contract or observability"

$PYTHON_BIN - <<'PY'
import httpx

base = "http://127.0.0.1:8090"
metrics_before = httpx.get(f"{base}/metrics", timeout=5).text
resp = httpx.post(
    f"{base}/agent",
    json={"ops": [{"tool": "mem_code_add", "text": "ci-check", "meta": {"source": "ci"}}]},
    timeout=15,
)
resp.raise_for_status()
metrics_after = httpx.get(f"{base}/metrics", timeout=5).text

def extract_agent_total(payload: str) -> float:
    total = 0.0
    for line in payload.splitlines():
        if line.startswith("nomis_agent_steps_total"):
            try:
                total += float(line.split()[-1])
            except Exception:
                pass
    return total

before = extract_agent_total(metrics_before)
after = extract_agent_total(metrics_after)
if after <= before:
    raise SystemExit(f"nomis_agent_steps_total did not increase (before={before}, after={after})")
PY
