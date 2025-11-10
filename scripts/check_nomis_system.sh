#!/usr/bin/env bash
# Nomis ecosystem checklist
# Usage: ./scripts/check_nomis_system.sh [PATH_TO_REPO]

set -euo pipefail

ROOT_ARG="${1:-}"
if [[ -n "$ROOT_ARG" ]]; then
  ROOT="$(cd "$ROOT_ARG" && pwd)"
else
  ROOT="$(cd "$(dirname "$0")/.." && pwd)"
fi

PASS=0
WARN=0
FAIL=0

print_status() {
  local level="$1"; shift
  local message="$*"
  case "$level" in
    PASS) PASS=$((PASS + 1)); printf "%-55s : PASS\n" "$message" ;;
    WARN) WARN=$((WARN + 1)); printf "%-55s : WARN\n" "$message" ;;
    FAIL) FAIL=$((FAIL + 1)); printf "%-55s : FAIL\n" "$message" ;;
  esac
}

check_path() {
  local label="$1"; shift
  local path="$1"; shift
  local mode="${1:-file}"

  if [[ "$mode" == "dir" && -d "$path" ]]; then
    print_status PASS "$label"
  elif [[ "$mode" == "file" && -f "$path" ]]; then
    print_status PASS "$label"
  else
    print_status FAIL "$label"
  fi
}

check_optional_path() {
  local label="$1"; shift
  local path="$1"
  if [[ -e "$path" ]]; then
    print_status PASS "$label"
  else
    print_status WARN "$label"
  fi
}

check_port() {
  local label="$1"; shift
  local host_port="$1"
  if command -v ss >/dev/null 2>&1 && ss -ltn | grep -q "$host_port"; then
    print_status PASS "$label"
    return
  fi
  if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"${host_port##*:}" -sTCP:LISTEN >/dev/null 2>&1; then
    print_status PASS "$label"
    return
  fi
  print_status WARN "$label"
}

log_file="$ROOT/logs/check_nomis_system.log"
mkdir -p "$(dirname "$log_file")"
{
  echo "Nomis system check — $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  echo "Repository root: $ROOT"
} > "$log_file"

echo "Nomis system checklist (root=$ROOT)"

check_path "core/ directory" "$ROOT/core" dir
check_path "core/architect_grain.py" "$ROOT/core/architect_grain.py"
check_path "core/response_scheduler.py" "$ROOT/core/response_scheduler.py"
check_path "core/agent_loop.py" "$ROOT/core/agent_loop.py"
check_path "interfaces/ directory" "$ROOT/interfaces" dir
check_path "interfaces/nomis_service.py" "$ROOT/interfaces/nomis_service.py"
check_path "interfaces/shim.py" "$ROOT/interfaces/shim.py"
check_path "memory/ directory" "$ROOT/memory" dir
check_optional_path "memory/retrieval.sqlite" "$ROOT/memory/retrieval.sqlite"
check_optional_path "memory/retrieval_index.faiss" "$ROOT/memory/retrieval_index.faiss"
check_path "storage/ directory" "$ROOT/storage" dir
check_optional_path "storage/entries.jsonl" "$ROOT/storage/entries.jsonl"
check_optional_path "storage/agent_events.jsonl" "$ROOT/storage/agent_events.jsonl"
check_path "models/ directory" "$ROOT/models" dir
check_optional_path "models/ active checkpoint" "$ROOT/models/active/current.gguf"
check_path "bin/nomisctl" "$ROOT/bin/nomisctl"
check_path "scripts/ecosystem-smoke.sh" "$ROOT/scripts/ecosystem-smoke.sh"
check_path "AGENTS.md" "$ROOT/AGENTS.md"
check_optional_path "docs/ARCHITECTURE.md" "$ROOT/docs/ARCHITECTURE.md"

check_port "nomis-llm listening on 127.0.0.1:8010" "127.0.0.1:8010"
check_port "coder-llm listening on 127.0.0.1:8011" "127.0.0.1:8011"
check_port "nomis-web listening on 127.0.0.1:8090" "127.0.0.1:8090"

echo
printf "Totals — PASS:%d WARN:%d FAIL:%d\n" "$PASS" "$WARN" "$FAIL"
echo "PASS=$PASS" >> "$log_file"
echo "WARN=$WARN" >> "$log_file"
echo "FAIL=$FAIL" >> "$log_file"

if [[ "$FAIL" -eq 0 ]]; then
  echo "Checklist complete."
else
  echo "Checklist finished with FAIL items." >&2
fi
