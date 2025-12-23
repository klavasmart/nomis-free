#!/usr/bin/env bash
set -euo pipefail

read_var() {
  local name="$1"
  local fallback="$2"
  local current="${!name:-}"
  if [ -n "$current" ]; then
    printf '%s' "$current"
    return
  fi
  if [ -f .env ]; then
    local value
    value=$(grep -E "^${name}=" .env | tail -n 1 | cut -d= -f2- || true)
    value=${value%%$'\r'}
    if [ -n "$value" ]; then
      printf '%s' "$value"
      return
    fi
  fi
  printf '%s' "$fallback"
}

check_uvicorn_shebang() {
  local uvicorn_path=".venv/bin/uvicorn"
  if [[ ! -f "${uvicorn_path}" ]]; then
    return
  fi
  local shebang
  shebang=$(head -n 1 "${uvicorn_path}" 2>/dev/null || true)
  if [[ "${shebang}" == *"/mnt/c/"* ]]; then
    echo "[ERROR] ${uvicorn_path} points to Windows python (${shebang}). Remove .venv and recreate it inside WSL (rm -rf .venv && ./bin/env-sync)." >&2
    exit 1
  fi
}

check_uvicorn_shebang

LLM_PORT=$(read_var "LLM_PORT" "8000")
API_PORT=$(read_var "API_PORT" "8081")
WEB_PORT=$(read_var "WEB_PORT" "3000")
API_HOST=$(read_var "API_HOST" "127.0.0.1")
WEB_HOST=$(read_var "WEB_HOST" "127.0.0.1")
LLM_URL=$(read_var "LLM_URL" "http://127.0.0.1:${LLM_PORT}/v1")
LLM_URL=${LLM_URL//\$\{LLM_PORT:-8010\}/$LLM_PORT}
LLM_URL=${LLM_URL//\$\{LLM_PORT:-8000\}/$LLM_PORT}
LLM_URL=${LLM_URL//\$\{LLM_PORT\}/$LLM_PORT}

LLM_V1=${LLM_URL%/}
API_BASE="http://${API_HOST}:${API_PORT}"
WEB_BASE="http://${WEB_HOST}:${WEB_PORT}"

echo "LLM_URL=${LLM_URL}"
echo "API_BASE=${API_BASE}"
echo "WEB_BASE=${WEB_BASE}"
echo "curl -fsS ${LLM_V1}/models"
echo "curl -fsS ${API_BASE}/api/health/live"
echo "curl -fsS ${API_BASE}/api/nomis/house"

port_diag() {
  local port="$1"
  local label="$2"
  echo "---- ${label} port :${port} ----"
  if command -v ss >/dev/null 2>&1; then
    if ! ss -ltnp 2>/dev/null | grep -F ":${port}"; then
      echo "ss: no listeners"
    fi
  else
    echo "ss: not available"
  fi
  if command -v lsof >/dev/null 2>&1; then
    if ! lsof -nP -i ":${port}" -sTCP:LISTEN 2>/dev/null; then
      echo "lsof: no listeners"
    fi
  else
    echo "lsof: not available"
  fi
  if command -v netstat >/dev/null 2>&1; then
    if ! netstat -ltnp 2>/dev/null | grep -F ":${port}"; then
      echo "netstat: no listeners"
    fi
  else
    echo "netstat: not available"
  fi
  echo
}

port_diag "$LLM_PORT" "LLM"
port_diag "$API_PORT" "API"
port_diag "$WEB_PORT" "WEB"

if command -v curl >/dev/null 2>&1; then
  echo "[LLM]"
  curl -fsS "${LLM_V1}/models" || echo "[WARN] curl-models failed"
  echo "[API]"
  curl -fsS "${API_BASE}/api/health/live" || echo "[WARN] curl-health failed"
  curl -fsS "${API_BASE}/api/nomis/house" || echo "[WARN] curl-house failed"
else
  echo "curl not available"
fi
