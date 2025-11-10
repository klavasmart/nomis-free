#!/usr/bin/env bash
set -euo pipefail
source bin/nomis-env.sh >/dev/null
LLM_PORT="${LLM_PORT:-8012}"
if ss -lnt 2>/dev/null | grep -q ":$LLM_PORT "; then
  echo "LLM уже слушает порт $LLM_PORT"
  exit 0
fi
if [ -x ./bin/run-llm-8011.sh ]; then
  nohup ./bin/run-llm-8011.sh >> logs/llama_cpp.server.log 2>&1 & echo "run-llm-8011.sh"
elif [ -x ./llama_server_run.sh ]; then
  nohup ./llama_server_run.sh >> logs/llama_cpp.server.log 2>&1 & echo "llama_server_run.sh"
elif [ -x ./run_llama_http.sh ]; then
  nohup ./run_llama_http.sh >> logs/llama_cpp.server.log 2>&1 & echo "run_llama_http.sh"
else
  echo "нет скрипта запуска LLM"; exit 1
fi
