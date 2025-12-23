#!/usr/bin/env bash
# Shared helpers for Nomis bootstrap scripts.

if [[ -n "${NOMIS_COMMON_SOURCED:-}" ]]; then
  return
fi
NOMIS_COMMON_SOURCED=1

NOMIS_SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NOMIS_REPO_ROOT="$(cd "${NOMIS_SELF_DIR}/.." && pwd)"
NOMIS_ENV_FILE="${NOMIS_ENV_FILE:-/etc/nomis.env}"
NOMIS_SCRIPT_NAME="${NOMIS_SCRIPT_NAME:-nomis}"

nomis::log() {
  printf '[%s] %s\n' "${NOMIS_SCRIPT_NAME}" "$*"
}

nomis::warn() {
  >&2 printf '[%s] %s\n' "${NOMIS_SCRIPT_NAME}" "$*"
}

nomis::die() {
  nomis::warn "$*"
  exit 1
}

nomis::require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    nomis::die "Missing command '$1'. Install it and retry."
  fi
}

nomis::ensure_no_conda() {
  if [[ -n "${CONDA_PREFIX:-}" ]]; then
    nomis::die "Detected active Conda environment (${CONDA_PREFIX}). Run 'conda deactivate' before starting Nomis (stack uses ${PROJECT_ROOT}/.venv)."
  fi
}

nomis::load_env() {
  if [[ ! -f "${NOMIS_ENV_FILE}" ]]; then
    nomis::die "Environment file ${NOMIS_ENV_FILE} is missing. Run ./bin/env-sync first."
  fi
  set -a
  # shellcheck disable=SC1090
  source "${NOMIS_ENV_FILE}"
  set +a
  PROJECT_ROOT="${PROJECT_ROOT:-${NOMIS_REPO_ROOT}}"
  STORAGE_DIR="${STORAGE_DIR:-${PROJECT_ROOT}/storage}"
  FILES_DIR="${FILES_DIR:-${STORAGE_DIR}/files}"
  LOGS_DIR="${LOGS_DIR:-${PROJECT_ROOT}/logs}"
  MODE="${MODE:-proxy}"
  MODE="$(printf '%s' "${MODE}" | tr '[:upper:]' '[:lower:]')"
  mkdir -p "${LOGS_DIR}" "${STORAGE_DIR}" "${FILES_DIR}"
  local loopback_list="127.0.0.1,localhost,::1"
  if [[ -n "${NO_PROXY:-}" ]]; then
    case ",${NO_PROXY}," in
      *",127.0.0.1,"*) ;;
      *) NO_PROXY="${NO_PROXY},${loopback_list}" ;;
    esac
  else
    NO_PROXY="${loopback_list}"
  fi
  export NO_PROXY
  if [[ -n "${no_proxy:-}" ]]; then
    case ",${no_proxy}," in
      *",127.0.0.1,"*) ;;
      *) no_proxy="${no_proxy},${loopback_list}" ;;
    esac
  else
    no_proxy="${loopback_list}"
  fi
  export no_proxy
}

nomis::abspath() {
  local path="$1"
  if [[ -z "${path}" ]]; then
    return 1
  fi
  if [[ "${path}" == /* ]]; then
    printf '%s\n' "${path}"
  else
    printf '%s\n' "${PROJECT_ROOT}/${path}"
  fi
}

nomis::pid_running() {
  local pid_file="$1"
  if [[ ! -s "${pid_file}" ]]; then
    return 1
  fi
  local pid
  pid="$(cat "${pid_file}")"
  if kill -0 "${pid}" >/dev/null 2>&1; then
    printf '%s\n' "${pid}"
    return 0
  fi
  rm -f "${pid_file}"
  return 1
}

nomis::write_pid() {
  local pid="$1"
  local pid_file="$2"
  printf '%s\n' "${pid}" >"${pid_file}"
}

nomis::stop_pid_file() {
  local name="$1"
  local pid_file="$2"
  local graceful="${3:-TERM}"
  if [[ ! -s "${pid_file}" ]]; then
    nomis::log "${name} already stopped"
    return 0
  fi
  local pid
  pid="$(cat "${pid_file}")"
  if ! kill -0 "${pid}" >/dev/null 2>&1; then
    rm -f "${pid_file}"
    nomis::log "${name} pid ${pid} already gone"
    return 0
  fi
  nomis::log "Stopping ${name} (pid ${pid})"
  kill -s "${graceful}" "${pid}" >/dev/null 2>&1 || true
  for _ in {1..30}; do
    if ! kill -0 "${pid}" >/dev/null 2>&1; then
      rm -f "${pid_file}"
      nomis::log "${name} stopped"
      return 0
    fi
    sleep 1
  done
  nomis::warn "${name} still running, sending SIGKILL"
  kill -9 "${pid}" >/dev/null 2>&1 || true
  rm -f "${pid_file}"
}

nomis::describe_port() {
  local port="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -ltnp | grep -E ":${port}\s" || true
  elif command -v lsof >/dev/null 2>&1; then
    lsof -Pan -i ":${port}" || true
  else
    nomis::warn "Neither ss nor lsof is available to inspect port ${port}."
  fi
}

nomis::wait_for_http() {
  local url="$1"
  local timeout="$2"
  local step=1
  for ((i=0; i<timeout; i+=step)); do
    if curl -fsS --noproxy '*' --max-time 2 "${url}" >/dev/null 2>&1; then
      return 0
    fi
    sleep "${step}"
  done
  return 1
}
