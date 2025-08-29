#!/usr/bin/env bash
# check_nomis_system.sh
# Проверка наличия ключевых компонентов Nomis/Naura (Свиток №8)
# Usage:
#   chmod +x check_nomis_system.sh
#   ./check_nomis_system.sh [PROJECT_DIR]
#
# По умолчанию PROJECT_DIR=~/nomis_project

set -euo pipefail

# -----------------------
# Настройки
# -----------------------
PROJECT_DIR="${1:-$HOME/nomis_project}"
CHECK_DIR="$PROJECT_DIR/checks"
mkdir -p "$CHECK_DIR"
OUT="$CHECK_DIR/checklist.txt"

# Color helpers (fallback to plain text)
if command -v tput >/dev/null 2>&1; then
  RED="$(tput setaf 1)"
  GREEN="$(tput setaf 2)"
  YELLOW="$(tput setaf 3)"
  BOLD="$(tput bold)"
  RESET="$(tput sgr0)"
else
  RED=""
  GREEN=""
  YELLOW=""
  BOLD=""
  RESET=""
fi

ok() { printf "%-60s : ${GREEN}PASS${RESET}\n" "$1"; echo "[PASS] $1" >> "$OUT"; }
warn() { printf "%-60s : ${YELLOW}WARN${RESET}\n" "$1"; echo "[WARN] $1" >> "$OUT"; }
fail() { printf "%-60s : ${RED}MISSING${RESET}\n" "$1"; echo "[MISSING] $1" >> "$OUT"; }

# Start report
echo "Nomis System Checklist - generated: $(date -u +"%Y-%m-%d %H:%M:%SZ")" > "$OUT"
echo "Project dir: $PROJECT_DIR" >> "$OUT"
echo "" >> "$OUT"

echo
echo "${BOLD}Checking Nomis / Naura project structure and key components...${RESET}"
echo

# -----------------------
# Checks
# -----------------------

# 1. Project root
if [ -d "$PROJECT_DIR" ]; then ok "Project directory: $PROJECT_DIR"; else fail "Project directory: $PROJECT_DIR"; fi

# 2. core/
if [ -d "$PROJECT_DIR/core" ]; then
  ok "core/ directory"
  # key core files
  [ -f "$PROJECT_DIR/core/persona.txt" ] && ok "core/persona.txt" || warn "core/persona.txt (suggested)"
  [ -f "$PROJECT_DIR/core/orchestrator.py" ] && ok "core/orchestrator.py" || warn "core/orchestrator.py"
  [ -f "$PROJECT_DIR/core/memory_proxy.py" ] && ok "core/memory_proxy.py" || warn "core/memory_proxy.py"
  [ -f "$PROJECT_DIR/core/reflection.py" ] && ok "core/reflection.py" || warn "core/reflection.py"
else
  fail "core/ directory"
fi

# 3. models/
if [ -d "$PROJECT_DIR/models" ]; then ok "models/ directory"; else fail "models/ directory"; fi

# 3a. fast_model (DeepSeek-Coder)
if [ -d "$PROJECT_DIR/models/fast_model" ]; then
  ok "models/fast_model/ (DeepSeek-Coder)"
  if [ "$(find "$PROJECT_DIR/models/fast_model" -maxdepth 1 -type f | wc -l)" -gt 0 ]; then ok "models/fast_model has files"; else warn "models/fast_model is empty"
  fi
else
  warn "models/fast_model/ (fast model)"
fi

# 3b. heavy_model (DeepSeek-LLM 7B)
if [ -d "$PROJECT_DIR/models/heavy_model" ]; then
  ok "models/heavy_model/"
  # check for GGUF file (look for deepseek or *.gguf)
  gguf_count=$(find "$PROJECT_DIR/models/heavy_model" -maxdepth 1 -type f -iname "*.gguf" -print | wc -l)
  if [ "$gguf_count" -gt 0 ]; then
    ok "GGUF model file(s) in models/heavy_model (count: $gguf_count)"
    # list main candidate
    model_path=$(find "$PROJECT_DIR/models/heavy_model" -maxdepth 1 -type f -iname "*deepseek*7*b*.gguf" -print | head -n1 || true)
    if [ -z "$model_path" ]; then
      model_path=$(find "$PROJECT_DIR/models/heavy_model" -maxdepth 1 -type f -iname "*.gguf" -print | head -n1)
    fi
    echo "Model found: $model_path" >> "$OUT"
  else
    warn "No .gguf files found in models/heavy_model/"
  fi
else
  fail "models/heavy_model/"
fi

# 4. llama.cpp build / binaries
LLAMA_BUILD_DIR="$PROJECT_DIR/models/heavy_model/llama.cpp/build/bin"
if [ -d "$LLAMA_BUILD_DIR" ]; then
  ok "llama.cpp build bin directory: $LLAMA_BUILD_DIR"
  # check for typical executables
  for exe in llama-cli llama-run llama-server llama-gguf llama-cli; do
    if [ -x "$LLAMA_BUILD_DIR/$exe" ]; then ok "executable: $exe"; else warn "executable: $exe (not found or not executable)"; fi
  done
else
  warn "llama.cpp build bin directory missing: $LLAMA_BUILD_DIR"
fi

# 5. memory/
if [ -d "$PROJECT_DIR/memory" ]; then
  ok "memory/ directory"
  [ -f "$PROJECT_DIR/memory/short_term.json" ] && ok "memory/short_term.json" || warn "memory/short_term.json"
  [ -f "$PROJECT_DIR/memory/macro_summaries.json" ] && ok "memory/macro_summaries.json" || warn "memory/macro_summaries.json"
  [ -f "$PROJECT_DIR/memory/retrieval_index.faiss" ] && ok "memory/retrieval_index.faiss" || warn "memory/retrieval_index.faiss"
  [ -d "$PROJECT_DIR/memory/continuum" ] && ok "memory/continuum/" || warn "memory/continuum/"
else
  warn "memory/ directory"
fi

# 6. lora/
if [ -d "$PROJECT_DIR/lora" ]; then
  ok "lora/ directory"
  [ -d "$PROJECT_DIR/lora/adapters" ] && ok "lora/adapters/" || warn "lora/adapters/ (suggested)"
  [ -f "$PROJECT_DIR/lora/train_lora.py" ] && ok "lora/train_lora.py" || warn "lora/train_lora.py"
  [ -f "$PROJECT_DIR/lora/config.json" ] && ok "lora/config.json" || warn "lora/config.json"
else
  warn "lora/ directory"
fi

# 7. cli/
if [ -d "$PROJECT_DIR/cli" ]; then
  ok "cli/ directory"
  [ -f "$PROJECT_DIR/cli/nomisctl" ] && ok "cli/nomisctl" || warn "cli/nomisctl"
  [ -d "$PROJECT_DIR/cli/commands" ] && ok "cli/commands/" || warn "cli/commands/"
  # key CLI commands
  [ -f "$PROJECT_DIR/cli/commands/talk.py" ] && ok "cli/commands/talk.py" || warn "cli/commands/talk.py"
  [ -f "$PROJECT_DIR/cli/commands/reflect.py" ] && ok "cli/commands/reflect.py" || warn "cli/commands/reflect.py"
  [ -f "$PROJECT_DIR/cli/commands/train.py" ] && ok "cli/commands/train.py" || warn "cli/commands/train.py"
  [ -f "$PROJECT_DIR/cli/commands/recall.py" ] && ok "cli/commands/recall.py" || warn "cli/commands/recall.py"
else
  warn "cli/ directory"
fi

# 8. config/
if [ -d "$PROJECT_DIR/config" ]; then
  ok "config/ directory"
  [ -f "$PROJECT_DIR/config/supervisord.conf" ] && ok "config/supervisord.conf" || warn "config/supervisord.conf"
  [ -f "$PROJECT_DIR/config/settings.json" ] && ok "config/settings.json" || warn "config/settings.json"
  [ -f "$PROJECT_DIR/config/paths.env" ] && ok "config/paths.env" || warn "config/paths.env"
else
  warn "config/ directory"
fi

# 9. tests/
if [ -d "$PROJECT_DIR/tests" ]; then
  ok "tests/ directory"
  [ -f "$PROJECT_DIR/tests/test_memory.py" ] && ok "tests/test_memory.py" || warn "tests/test_memory.py"
else
  warn "tests/ directory"
fi

# 10. Свиток №8 (проверка на текстовый файл svitok8)
if [ -f "$PROJECT_DIR/memory/continuum/Svitok_08_SystemPrompt_Architect_Nomis.txt" ] || \
   [ -f "$PROJECT_DIR/memory/continuum/svitok8.txt" ] || \
   [ -f "$PROJECT_DIR/CONTINUUM/svitok8.md" ]; then
  ok "Svitok №8 exists in continuum (one of common names)"
else
  warn "Svitok №8 not found in standard continuum locations (consider saving it in memory/continuum/)"
fi

# 11. Hugging Face token (cache) - common locations
if [ -f "$HOME/.cache/huggingface/token" ] || [ -f "/root/.cache/huggingface/token" ]; then
  ok "Hugging Face token cached"
else
  warn "Hugging Face token not found in common cache locations (~/.cache/huggingface/token)"
fi

# 12. Model quick sanity: file size (if model_path set)
if [ -n "${model_path:-}" ] && [ -f "$model_path" ]; then
  size=$(du -h "$model_path" | cut -f1)
  ok "Model file present: $(basename "$model_path") (size: $size)"
else
  warn "Model file not detected earlier"
fi

# 13. Check for supervisord / systemd service files hints
if [ -f "$PROJECT_DIR/config/supervisord.conf" ]; then
  grep -E "nomis-fast|nomis-heavy|nomis-memory" "$PROJECT_DIR/config/supervisord.conf" >/dev/null 2>&1 && ok "supervisord entries for nomis-fast/nomis-heavy/nomis-memory" || warn "supervisord.conf present but no nomis entries detected"
fi

# 14. Nomis proxy / orchestrator quick lint (presence)
[ -f "$PROJECT_DIR/core/orchestrator.py" ] && ok "core/orchestrator.py (exists)" || warn "core/orchestrator.py (missing)"

# 15. Summarize
echo "" >> "$OUT"
echo "Summary generated at: $(date -u +"%Y-%m-%d %H:%M:%SZ")" >> "$OUT"

echo
echo "${BOLD}Checklist saved to:${RESET} $OUT"
echo
echo "Quick summary (console):"
echo "------------------------"
# print just the checklist file to console
sed -n '1,200p' "$OUT"
echo "------------------------"
echo
echo "${GREEN}Completed checks.${RESET}"
echo "If something is MISSING, tell me — я автоматически сгенерирую шаги поправки (скрипты/команды) для каждого пункта."
