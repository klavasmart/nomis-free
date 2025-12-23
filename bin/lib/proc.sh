#!/usr/bin/env bash
set -Eeuo pipefail

PROC_ROOT="${PROC_ROOT:-${ROOT:-$(pwd)}}"
PROC_RUN_DIR="${PROC_RUN_DIR:-${PROC_ROOT}/.run}"

proc::run_dir() {
  mkdir -p "${PROC_RUN_DIR}"
  printf '%s\n' "${PROC_RUN_DIR}"
}

proc::pidfile() {
  local name="$1"
  printf '%s/%s.pid\n' "$(proc::run_dir)" "$name"
}

proc::logfile() {
  local name="$1"
  printf '%s/%s.log\n' "$(proc::run_dir)" "$name"
}

proc::read_pid() {
  local name="$1" file
  file="$(proc::pidfile "$name")"
  [[ -s "${file}" ]] && cat "${file}"
}

proc::write_pid() {
  local name="$1" pid="$2" file
  file="$(proc::pidfile "$name")"
  mkdir -p "$(dirname "$file")"
  printf '%s\n' "${pid}" >"${file}"
}

proc::clear_pid() {
  local name="$1" file
  file="$(proc::pidfile "$name")"
  rm -f "${file}"
}

proc::alive() {
  local pid="$1"
  [[ -n "${pid}" ]] && kill -0 "${pid}" >/dev/null 2>&1
}

proc::kill_grace() {
  local pid="$1" timeout="${2:-5}"
  [[ -z "${pid}" ]] && return 0
  kill -TERM "${pid}" >/dev/null 2>&1 || true
  for ((i=0; i<timeout; i++)); do
    if ! kill -0 "${pid}" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  kill -KILL "${pid}" >/dev/null 2>&1 || true
  for ((i=0; i<timeout; i++)); do
    if ! kill -0 "${pid}" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 0
}

proc::port_pids() {
  local port="$1" pids=""
  if command -v lsof >/dev/null 2>&1; then
    pids=$(lsof -t -iTCP:"${port}" -sTCP:LISTEN 2>/dev/null | tr '\n' ' ')
  elif command -v ss >/dev/null 2>&1; then
    local ss_out
    ss_out=$(ss -ltnp 2>/dev/null || true)
    if [[ -n "${ss_out}" ]]; then
      pids=$(awk -v p=":${port}" '$4 ~ p {print $NF}' <<<"${ss_out}" | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | tr '\n' ' ')
    fi
  fi
  echo "${pids}" | xargs 2>/dev/null || true
}

proc::cmdline() {
  local pid="$1"
  ps -p "${pid}" -o args= 2>/dev/null || true
}

proc::adopt_if_matches() {
  local name="$1" port="$2" regex="$3"
  local current
  current=$(proc::read_pid "$name" || true)
  if [[ -n "${current}" ]] && proc::alive "${current}"; then
    echo "${current}"
    return 0
  fi
  proc::clear_pid "$name"
  local pids
  pids=$(proc::port_pids "$port")
  for pid in ${pids}; do
    [[ -z "${pid}" ]] && continue
    local cmd
    cmd=$(proc::cmdline "${pid}")
    if [[ -n "${cmd}" && "${cmd}" =~ ${regex} ]]; then
      proc::write_pid "$name" "$pid"
      echo "${pid}"
      return 0
    fi
  done
  return 1
}
