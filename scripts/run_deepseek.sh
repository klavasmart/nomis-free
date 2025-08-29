#!/usr/bin/env bash
# Wrapper that emits explicit markers and logs raw output.
PROMPT="$1"
shift || true

LLAMA_CLI="${PROJECT_LLAMA_CLI:-$HOME/nomis_project/models/heavy_model/llama.cpp/build/bin/llama-cli}"
MODEL_PATH="${PROJECT_MODEL_PATH:-$HOME/nomis_project/models/heavy_model/deepseek-llm-7b-base.Q4_K_M.gguf}"

THREADS="${PROJECT_THREADS:-4}"
MAX_TOKENS="${PROJECT_MAX_TOKENS:-256}"
TEMP="${PROJECT_TEMP:-0.7}"
TOP_P="${PROJECT_TOP_P:-0.9}"
TOP_K="${PROJECT_TOP_K:-50}"

LOG_DIR="${PROJECT_LOG_DIR:-$HOME/nomis_project/logs}"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/heavy.log"

if [ ! -x "$LLAMA_CLI" ]; then
  echo "[run_deepseek] ERROR: llama-cli not found or not executable: $LLAMA_CLI" >&2
  exit 2
fi

# Run llama-cli, surround output with markers, tee to log, and propagate rc of llama-cli
( echo "__LLAMA_START__"
  "$LLAMA_CLI" -m "$MODEL_PATH" -p "$PROMPT" --threads "$THREADS" --temp "$TEMP" --top_k "$TOP_K" --top_p "$TOP_P" --n_predict "$MAX_TOKENS"
  RC=$?
  echo "__LLAMA_END__"
  exit $RC
) 2>&1 | tee -a "$LOG_FILE"

# propagate pipeline first command exit status (bash-specific)
if [ ${PIPESTATUS[0]:-0} -ne 0 ]; then
  exit ${PIPESTATUS[0]}
fi

exit 0
