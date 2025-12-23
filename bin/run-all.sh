#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
STOP_FIRST=${STOP_FIRST:-1}

log() {
  printf '[run-all] %s\n' "$*"
}

if [[ "${1:-}" == "--no-stop" ]]; then
  STOP_FIRST=0
  shift
fi

if [[ "${STOP_FIRST}" != "0" ]]; then
  log "Stopping previous Nomis processes (if any)"
  if ! "${SCRIPT_DIR}/nomis-down" >/dev/null 2>&1; then
    log "No existing processes to stop"
  fi
fi

log "Starting Nomis stack (LLM + API + Web) via make up"
( cd "${PROJECT_ROOT}" && make up )
log "Nomis stack running; use make down or bin/nomis-down to stop"
