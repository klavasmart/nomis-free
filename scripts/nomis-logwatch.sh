#!/usr/bin/env bash
set -euo pipefail
: "${LONG_PROMPT_THRESHOLD:=900}"

mkdir -p /root/nomis_project/logs

# Живой хвост журнала сервиса nomis-llm -> awk-детектор
stdbuf -oL -eL journalctl -u nomis-llm -f -n 0 -o cat | awk -v thr="${LONG_PROMPT_THRESHOLD}" '
BEGIN { thr+=0; lastn=-1 }
{
  if (match($0, /remaining[[:space:]]+([0-9]+)[[:space:]]+prompt tokens to eval/, m)) {
    n = m[1] + 0
    if (n > thr && n != lastn) {
      cmd = "date +%F\\ %T"; cmd | getline ts; close(cmd)
      printf("[WARN][%s] long prompt detected: %d tokens\n", ts, n) >> "/root/nomis_project/logs/long_prompts.warn.log"
      fflush()
      lastn = n
    }
  }
}'
