#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<USAGE
Usage: $0 {pause|resume|spike}
  pause   - send SIGSTOP to running FAISS worker
  resume  - send SIGCONT to worker
  spike   - enqueue sample entries to create temporary FAISS lag
USAGE
  exit 1
}

[ $# -eq 1 ] || usage

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BALLAST_TEXT="faiss-chaos-$(date +%s)"

case "$1" in
  pause)
    pkill -STOP -f "python3 -m core.faiss_worker" || echo "faiss worker not running"
    ;;
  resume)
    pkill -CONT -f "python3 -m core.faiss_worker" || echo "faiss worker not running"
    ;;
  spike)
    python3 - <<'PY'
import httpx, time
base = "http://127.0.0.1:8090"
marker = f"FAISS-CHAOS-{int(time.time())}"
for idx in range(20):
    httpx.post(f"{base}/process", json={"text": f"{marker} #{idx}"}, timeout=10)
print(f"queued {marker}")
PY
    ;;
  *)
    usage
    ;;
esac
