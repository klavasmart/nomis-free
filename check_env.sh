#!/usr/bin/env bash
# check_env.sh — проверяет окружение для nomis_project и пишет отчёт в logs/
# Usage: ./check_env.sh
# Outputs:
#   logs/env_check_report.json
#   logs/env_check_report.txt

set -euo pipefail

OUT_DIR="logs"
JSON_REPORT="$OUT_DIR/env_check_report.json"
TXT_REPORT="$OUT_DIR/env_check_report.txt"
mkdir -p "$OUT_DIR"

timestamp() { date -u +"%Y-%m-%dT%H:%M:%SZ"; }

# Helper: append JSON entry
json_start() { echo "{" > "$JSON_REPORT"; }
json_end() { echo "\"checked_at\":\"$(timestamp)\"}" >> "$JSON_REPORT"; }

# We'll accumulate lines and then build JSON properly
declare -A results_status
declare -A results_msg

set_result() {
  local key="$1"; local status="$2"; local msg="$3"
  results_status["$key"]="$status"
  results_msg["$key"]="$msg"
}

# ---------- Hardware & OS ----------
check_hw_os() {
  # RAM
  if [ -r /proc/meminfo ]; then
    mem_kb=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
    mem_gb=$(( (mem_kb + 524288) / 1048576 ))
    msg="Total RAM: ${mem_gb} GiB"
    if [ "$mem_gb" -ge 16 ]; then
      if [ "$mem_gb" -ge 32 ]; then
        set_result "hw.ram" "OK" "$msg (>=32 GiB recommended)"
      else
        set_result "hw.ram" "WARN" "$msg (>=32 GiB recommended for local LLMs)"
      fi
    else
      set_result "hw.ram" "MISSING" "$msg — <16 GiB (Not enough)"
    fi
  else
    set_result "hw.ram" "MISSING" "Cannot read /proc/meminfo"
  fi

  # NVMe / Disk type
  nvme_found="no"
  if command -v lsblk >/dev/null 2>&1; then
    if lsblk -d -o NAME,TRAN | grep -qi nvme 2>/dev/null; then
      nvme_found="yes"
    fi
  fi
  if [ "$nvme_found" = "yes" ]; then
    set_result "hw.nvme" "OK" "NVMe device found"
  else
    set_result "hw.nvme" "WARN" "NVMe not detected. Check storage performance (SSD/HDD)."
  fi

  # Disk free space (root)
  dfinfo=$(df -h / --output=pcent,size,avail | tail -n1 | tr -s ' ')
  pcent=$(echo "$dfinfo" | awk '{print $1}' | tr -d '%')
  avail=$(echo "$dfinfo" | awk '{print $3}')
  size=$(echo "$dfinfo" | awk '{print $2}')
  msg="Root FS size ${size}, avail ${avail} (${pcent}% used)"
  # recommended to keep at least 30% free => used <= 70
  if [ "$pcent" -le 70 ]; then
    set_result "hw.disk" "OK" "$msg"
  else
    set_result "hw.disk" "WARN" "$msg — less than recommended free space (keep >=30% free)"
  fi

  # CPU flags / SIMD
  if [ -r /proc/cpuinfo ]; then
    flags=$(awk -F: '/flags/ {print $2; exit}' /proc/cpuinfo | tr ' ' '\n' | tr -d '\r' | tr '\n' ' ')
    # check for avx2 or avx
    if echo "$flags" | grep -qw avx2; then
      set_result "hw.simd" "OK" "CPU supports AVX2"
    elif echo "$flags" | grep -qw avx; then
      set_result "hw.simd" "WARN" "CPU supports AVX but not AVX2 (performance may be lower)"
    else
      set_result "hw.simd" "WARN" "No AVX/AVX2 flags detected — some LLM runtimes will be slow"
    fi
  else
    set_result "hw.simd" "MISSING" "Cannot read /proc/cpuinfo"
  fi

  # GPU (NVIDIA)
  if command -v nvidia-smi >/dev/null 2>&1; then
    gpuinfo=$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | head -n1)
    set_result "hw.gpu" "OK" "NVIDIA GPU found: $gpuinfo"
  else
    set_result "hw.gpu" "WARN" "NVIDIA GPU / nvidia-smi not detected (optional)"
  fi

  # OS check
  if [ -r /etc/os-release ]; then
    . /etc/os-release
    osname="$NAME"
    osver="$VERSION_ID"
    if echo "$NAME" | grep -qi ubuntu && { [ "$VERSION_ID" = "22.04" ] || [ "$VERSION_ID" = "24.04" ]; }; then
      set_result "os" "OK" "OS: $osname $osver"
    elif echo "$OSTYPE" | grep -qi microsoft || grep -qi microsoft /proc/version 2>/dev/null; then
      set_result "os" "WARN" "WSL/Windows detected. Recommend Ubuntu 22.04/24.04 native or WSL2+Ubuntu"
    else
      set_result "os" "WARN" "OS: $osname $osver — recommended Ubuntu 22.04/24.04"
    fi
  else
    set_result "os" "MISSING" "Cannot read /etc/os-release"
  fi

  # Backup device detection (external)
  # check for removable mounts (usb)
  if lsblk -o NAME,TRAN,MOUNTPOINT | grep -iE 'usb|sd' | grep -q '/media\|/run/media\|/mnt'; then
    set_result "hw.backup_device" "OK" "Removable/external mount detected (possible backup target)"
  else
    set_result "hw.backup_device" "WARN" "No external backup device detected (SHOULD have external disk/NAS)"
  fi
}

# ---------- System packages & commands ----------
check_commands() {
  cmds=(git curl wget unzip tar jq yq gcc g++ make cmake python3 python3.11 python3.12 ffmpeg sox gpg openssl docker docker-compose rsync cron systemctl)
  for c in "${cmds[@]}"; do
    if command -v "$c" >/dev/null 2>&1; then
      set_result "cmd.$c" "OK" "Found: $c"
    else
      # special-case docker-compose alias 'docker compose'
      if [ "$c" = "docker-compose" ] && docker compose version >/dev/null 2>&1; then
        set_result "cmd.docker-compose" "OK" "Found: docker compose"
      else
        set_result "cmd.$c" "MISSING" "Command not found: $c"
      fi
    fi
  done
  # build-essential / packages check: ensure gcc and make covered above
}

# ---------- Python environment & modules ----------
check_python_modules() {
  # Use python3 from PATH (prefer python3.11/3.12)
  PY=python3
  if command -v python3.12 >/dev/null 2>&1; then PY=python3.12; elif command -v python3.11 >/dev/null 2>&1; then PY=python3.11; fi

  # check python version
  if command -v "$PY" >/dev/null 2>&1; then
    pyver=$("$PY" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')
    set_result "py.version" "OK" "Python $pyver ($PY)"
  else
    set_result "py.version" "MISSING" "No python3 interpreter (expected python3.11/3.12)"
    return
  fi

  # modules to check — try common import names; some libs have different package/import names
  declare -A pymods
  pymods=(
    [fastapi]=fastapi
    [uvicorn]=uvicorn
    [pydantic]=pydantic
    [httpx]=httpx
    [sqlalchemy]=sqlalchemy
    [alembic]=alembic
    [redis]=redis
    [pytest]=pytest
    [pytest_asyncio]=pytest_asyncio
    [faiss]=faiss
    [hnswlib]=hnswlib
    [annoy]=annoy
    [sentence_transformers]=sentence_transformers
    [transformers]=transformers
    [llama_cpp]=llama_cpp
    [sounddevice]=sounddevice
    [soundfile]=soundfile
    [pyaudio]=pyaudio
    [prometheus_client]=prometheus_client
    [opentelemetry]=opentelemetry
    [structlog]=structlog
    [loguru]=loguru
    [requests]=requests
    [dotenv]=dotenv
    [cryptography]=cryptography
  )

  for key in "${!pymods[@]}"; do
    mod="${pymods[$key]}"
    # try import in selected PY
    if "$PY" -c "import importlib,sys; importlib.import_module('$mod')" >/dev/null 2>&1; then
      set_result "py.$key" "OK" "Python module import ok: $mod"
    else
      # some fallbacks for common name mismatches
      fallback_ok=false
      if [ "$mod" = "faiss" ]; then
        if "$PY" -c "import importlib; importlib.import_module('faiss_cpu')" >/dev/null 2>&1 || "$PY" -c "import importlib; importlib.import_module('faiss')" >/dev/null 2>&1; then
          fallback_ok=true
        fi
      fi
      if [ "$fallback_ok" = true ]; then
        set_result "py.$key" "OK" "Python module import ok (fallback) for $mod"
      else
        set_result "py.$key" "MISSING" "Python module cannot be imported: $mod"
      fi
    fi
  done

  # pip, venv, pre-commit, black, ruff, isort, mypy presence
  extras=(pip venv pre-commit black ruff isort mypy)
  for ex in "${extras[@]}"; do
    if command -v "$ex" >/dev/null 2>&1; then
      set_result "tool.$ex" "OK" "Found: $ex"
    else
      set_result "tool.$ex" "MISSING" "Not found: $ex (dev tool)"
    fi
  done
}

# ---------- Repo structure & files ----------
check_repo_structure() {
  # expected dirs/files
  expected_dirs=(core cli ui interfaces infra media tests ci tools chronicles observability governance security plugins docs translation_engine models memory)
  for d in "${expected_dirs[@]}"; do
    if [ -d "$d" ]; then
      set_result "repo.dir.$d" "OK" "Exists: $d"
    else
      set_result "repo.dir.$d" "MISSING" "Missing directory: $d"
    fi
  done

  # key files
  files=(README.md bootstrap.sh env-check.sh setup.sh prepare_models.sh post_install.sh config/bootstrap.yaml config/service_config.yaml config/thresholds.yaml cli/nomisctl infra/backup/backup.sh infra/backup/restore.sh)
  for f in "${files[@]}"; do
    if [ -e "$f" ]; then
      set_result "repo.file.$f" "OK" "Exists: $f"
    else
      set_result "repo.file.$f" "MISSING" "Missing file: $f"
    fi
  done

  # models directory checks
  if [ -d "models" ]; then
    count_models=$(find models -maxdepth 2 -type f | wc -l || true)
    if [ "$count_models" -gt 0 ]; then
      set_result "repo.models" "OK" "models/ exists and contains files ($count_models files)"
    else
      set_result "repo.models" "WARN" "models/ exists but empty; add LLM/ASR/TTS models in models/"
    fi
  fi

  # memory indices
  if [ -d "memory" ]; then
    if ls memory/*.faiss >/dev/null 2>&1 || ls memory/*.index >/dev/null 2>&1 2>/dev/null; then
      set_result "repo.memory.index" "OK" "FAISS/index files found in memory/"
    else
      set_result "repo.memory.index" "WARN" "No FAISS/index files detected in memory/"
    fi
  fi
}

# ---------- Services & processes ----------
check_services() {
  # check docker daemon
  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    set_result "svc.docker" "OK" "Docker daemon running"
  else
    set_result "svc.docker" "MISSING" "Docker daemon not available or not running"
  fi

  # check systemd (for linux)
  if command -v systemctl >/dev/null 2>&1; then
    set_result "svc.systemd" "OK" "systemd/systemctl available"
  else
    set_result "svc.systemd" "WARN" "systemctl not present; you may use supervisord or alternate process manager"
  fi

  # quick process checks for expected services (llm-engine / memory-engine / api)
  # presence of binaries or systemd units is best-effort: check for files or running processes
  if pgrep -f "llm" >/dev/null 2>&1 || [ -x "./llm-engine" ] || ls llama* 2>/dev/null | grep -q "llama"; then
    set_result "svc.llm_engine" "OK" "llm-engine-like process/binary found"
  else
    set_result "svc.llm_engine" "WARN" "No llm-engine process or binary detected (MUST)"
  fi

  if pgrep -f "memory" >/dev/null 2>&1 || [ -d "memory" ]; then
    set_result "svc.memory_engine" "OK" "memory engine or memory dir present"
  else
    set_result "svc.memory_engine" "WARN" "memory-engine not running / memory directory missing"
  fi

  if pgrep -f "uvicorn" >/dev/null 2>&1 || [ -f "cli/nomisctl" ]; then
    set_result "svc.api" "WARN" "API service (uvicorn/FastAPI) not detected running — check deployment"
  else
    set_result "svc.api" "WARN" "API service not detected"
  fi

  # watchdog / cron
  if crontab -l >/dev/null 2>&1; then
    set_result "svc.cron" "OK" "cron available (crontab present)"
  else
    set_result "svc.cron" "WARN" "cron may be not configured or not available"
  fi
}

# ---------- Models & artifacts ----------
check_models_artifacts() {
  # Check presence of models dir and approximate sizes
  if [ -d "models" ]; then
    total_models_size=$(du -sh models 2>/dev/null | awk '{print $1}')
    set_result "art.models_dir" "OK" "models/ exists size: $total_models_size"
  else
    set_result "art.models_dir" "MISSING" "models/ directory missing (MUST)"
  fi

  # check asr/tts subdirs
  for sub in models/asr models/tts; do
    if [ -d "$sub" ]; then
      set_result "art.$sub" "OK" "Exists: $sub"
    else
      set_result "art.$sub" "WARN" "Missing optional dir: $sub"
    fi
  done

  # embeddings/index
  if ls memory/*.faiss >/dev/null 2>&1 || ls memory/*.index >/dev/null 2>&1 2>/dev/null; then
    set_result "art.embeddings" "OK" "Embeddings/index files present"
  else
    set_result "art.embeddings" "WARN" "No embeddings/index files found (create memory index)"
  fi
}

# ---------- CI / DevOps checks ----------
check_ci_devops() {
  if [ -d ".github" ] || [ -d "ci" ]; then
    set_result "ci.config" "OK" ".github/ or ci/ present"
  else
    set_result "ci.config" "WARN" "No CI config detected (SHOULD add GitHub Actions/GitLab CI templates)"
  fi

  if [ -f "Makefile" ]; then
    set_result "ci.makefile" "OK" "Makefile present"
  else
    set_result "ci.makefile" "WARN" "No Makefile found"
  fi

  if [ -f ".pre-commit-config.yaml" ]; then
    set_result "ci.precommit" "OK" "pre-commit config found"
  else
    set_result "ci.precommit" "WARN" "No pre-commit config"
  fi
}

# ---------- Security & secrets ----------
check_security() {
  if [ -f ".env" ]; then
    set_result "sec.env" "WARN" ".env found in repo root (ensure it's in .gitignore and does not contain secrets)"
  else
    set_result "sec.env" "OK" ".env not present in repo root"
  fi

  if [ -f "security/backups_keys.json" ]; then
    set_result "sec.backups_keys" "MISSING" "security/backups_keys.json exists in repo — sensitive! Should be encrypted (.gpg) and not in VCS"
  else
    set_result "sec.backups_keys" "OK" "No backups_keys.json in repo (good)"
  fi

  if command -v gpg >/dev/null 2>&1; then
    set_result "sec.gpg" "OK" "gpg available"
  else
    set_result "sec.gpg" "MISSING" "gpg not installed"
  fi
}

# ---------- Logging & observability ----------
check_observability() {
  if [ -f "observability/metrics_exporter.py" ]; then
    set_result "obs.metrics_exporter" "OK" "metrics_exporter.py present"
  else
    set_result "obs.metrics_exporter" "WARN" "metrics_exporter.py missing"
  fi

  if [ -d "observability/grafana" ]; then
    set_result "obs.grafana" "OK" "observability/grafana exists"
  else
    set_result "obs.grafana" "WARN" "Grafana dashboard dir missing"
  fi
}

# Run checks
check_hw_os
check_commands
check_python_modules
check_repo_structure
check_services
check_models_artifacts
check_ci_devops
check_security
check_observability

# Build JSON
echo "{" > "$JSON_REPORT"
first=true
for k in "${!results_status[@]}"; do
  status=${results_status[$k]}
  msg=${results_msg[$k]}
  # escape quotes in msg
  esc_msg=$(echo "$msg" | sed 's/\\/\\\\/g' | sed 's/"/\\"/g')
  if [ "$first" = true ]; then
    first=false
  else
    echo "," >> "$JSON_REPORT"
  fi
  echo -n "  \"${k}\": {\"status\": \"${status}\", \"message\": \"${esc_msg}\"}" >> "$JSON_REPORT"
done
echo "" >> "$JSON_REPORT"
echo ", \"summary_checked_at\": \"$(timestamp)\"" >> "$JSON_REPORT"
echo "}" >> "$JSON_REPORT"

# Build TXT report
{
  echo "Nomis environment check — report"
  echo "Checked at: $(timestamp)"
  echo "----------------------------------------"
  ok_count=0; warn_count=0; miss_count=0
  for k in $(printf "%s\n" "${!results_status[@]}" | sort); do
    s=${results_status[$k]}
    m=${results_msg[$k]}
    printf "%-40s : %s\n" "$k" "$s"
    printf "    %s\n" "$m"
    case "$s" in
      OK) ok_count=$((ok_count+1));;
      WARN) warn_count=$((warn_count+1));;
      MISSING) miss_count=$((miss_count+1));;
    esac
  done
  echo "----------------------------------------"
  echo "SUMMARY: OK=$ok_count WARN=$warn_count MISSING=$miss_count"
  echo "JSON report: $JSON_REPORT"
} > "$TXT_REPORT"

# Print short summary to stdout
echo "Done. Report written to $TXT_REPORT and $JSON_REPORT"
echo "Summary: OK=$(grep -c '\"status\": \"OK\"' $JSON_REPORT || true) WARN=$(grep -c '\"status\": \"WARN\"' $JSON_REPORT || true) MISSING=$(grep -c '\"status\": \"MISSING\"' $JSON_REPORT || true)"

exit 0
