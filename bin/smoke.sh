#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'

read_var() {
  local name="$1"
  local fallback="$2"
  local current="${!name:-}"
  if [[ -n "${current}" ]]; then
    printf '%s' "${current}"
    return
  fi
  if [[ -f .env ]]; then
    local line
    line=$(grep -E "^${name}=" .env | tail -n 1 | cut -d= -f2- || true)
    line=${line%%$'\r'}
    if [[ -n "${line}" ]]; then
      printf '%s' "${line}"
      return
    fi
  fi
  printf '%s' "${fallback}"
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "[smoke] Missing required tool: $1" >&2
    exit 1
  fi
}

require_cmd curl
require_cmd python3

is_wsl_env() {
  if [[ -n "${WSL_DISTRO_NAME:-}" ]]; then
    return 0
  fi
  if grep -qi microsoft /proc/version 2>/dev/null; then
    return 0
  fi
  return 1
}

API_HOST=$(read_var "API_HOST" "0.0.0.0")
API_PORT=$(read_var "API_PORT" "8081")
API_BASE="http://${API_HOST}:${API_PORT}"
SMOKE_ORIGIN=${SMOKE_ORIGIN:-http://localhost:3000}
PROMPT_TEXT="You are Nomis Smoke. When asked 'who are you?' reply exactly: I am Nomis Smoke."
SMOKE_CHAT_ID=""

cleanup_chat() {
  if [[ -n "${SMOKE_CHAT_ID}" ]]; then
    curl -fsS -X DELETE "${API_BASE}/api/chats/${SMOKE_CHAT_ID}" >/dev/null 2>&1 || true
    SMOKE_CHAT_ID=""
  fi
}

trap cleanup_chat EXIT

log() {
  printf '[smoke] %s\n' "$*"
}

fail() {
  printf '[smoke][FAIL] %s\n' "$*" >&2
  exit 1
}

check_cors() {
  log "Checking CORS headers for /api/prompts"
  local headers
  headers=$(curl -sSI -H "Origin: ${SMOKE_ORIGIN}" "${API_BASE}/api/prompts" | tr -d '\r')
  echo "$headers" | grep -qi "Access-Control-Allow-Origin: ${SMOKE_ORIGIN}" || fail "allow-origin header missing"
  echo "$headers" | grep -qi "Access-Control-Allow-Credentials: true" || fail "allow-credentials header missing"
  echo "$headers" | grep -qi '^Vary: .*Origin' || log "Vary header missing (non-fatal)"
}

check_wsl_gateway() {
  if ! is_wsl_env; then
    log "WSL gateway check skipped (non-WSL host)"
    return
  fi
  local url="http://wsl.localhost:${API_PORT}/api/prompts"
  log "Checking browser gateway via ${url}"
  local headers
  headers=$(curl -sSI --connect-timeout 5 -H "Origin: ${SMOKE_ORIGIN}" "${url}" | tr -d '\r') || fail "wsl.localhost:${API_PORT} unreachable"
  echo "$headers" | grep -qi "HTTP/.* 200" || fail "wsl.localhost returned non-200"
  echo "$headers" | grep -qi "Access-Control-Allow-Origin: ${SMOKE_ORIGIN}" || fail "allow-origin missing on wsl.localhost"
  echo "$headers" | grep -qi "Access-Control-Allow-Credentials: true" || fail "allow-credentials missing on wsl.localhost"
}

create_chat() {
  curl -fsS -X POST "${API_BASE}/api/chats" -H 'Content-Type: application/json' -d '{"title":"Smoke Chat"}'
}

patch_system_prompt() {
  local chat_id="$1"
  curl -fsS -X PATCH "${API_BASE}/api/chats/${chat_id}" -H 'Content-Type: application/json' \
    -d "{\"system_prompt\":\"${PROMPT_TEXT}\"}" >/dev/null
}

send_sync() {
  local chat_id="$1"
  curl -fsS -X POST "${API_BASE}/api/chats/${chat_id}/messages?sync=1" -H 'Content-Type: application/json' \
    -d '{"content":"who are you?"}'
}

check_system_prompt() {
  log "Validating system prompt propagation"
  local chat_json chat_id reply content
  chat_json=$(create_chat)
  chat_id=$(python3 - <<'PY'
import json,sys
chat=json.loads(sys.stdin.read())
print(chat['id'])
PY
<<<"${chat_json}")
  SMOKE_CHAT_ID="${chat_id}"
  patch_system_prompt "${chat_id}"
  reply=$(send_sync "${chat_id}")
  content=$(python3 - <<'PY'
import json,sys
resp=json.loads(sys.stdin.read())
print(resp.get('content',''))
PY
<<<"${reply}")
  if [[ "${content}" != "" && "${content}" != null ]]; then
    if [[ "${content}" == "I am Nomis Smoke."* || "${content}" == "I am Nomis Smoke"* ]]; then
      log "system prompt honored: ${content}"
    else
      fail "system prompt not reflected in response: ${content}"
    fi
  else
    fail "empty response from sync message"
  fi
  cleanup_chat
}

check_house() {
  log "Ensuring /api/nomis/house exists in OpenAPI"
  curl -fsS "${API_BASE}/openapi.json" | python3 - <<'PY'
import json,sys
spec=json.load(sys.stdin)
if '/api/nomis/house' not in spec.get('paths', {}):
    raise SystemExit(1)
PY
  curl -fsS "${API_BASE}/api/nomis/house" >/dev/null
}

check_cors
check_wsl_gateway
check_system_prompt
check_house
log "All smoke checks passed"
