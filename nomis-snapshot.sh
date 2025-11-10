#!/usr/bin/env bash
set -Eeuo pipefail

# =========[ Nomis Snapshot & Audit ]=========
# One-shot аудит экосистемы Nomis/Ark.
# Выходные артефакты: snapshots/eco_<YYYY-mm-dd_HH-MM-SS>.{md,json,log}

# ---- Конфигурация (можно переопределить через ENV) ----
LLM_URL="${LLM_URL:-http://127.0.0.1:8010/v1}"
CODER_URL="${CODER_URL:-http://127.0.0.1:8011/v1}"
NOMIS_PORT="${NOMIS_PORT:-8090}"
NOMIS_URL="http://127.0.0.1:${NOMIS_PORT}"

NOMIS_REPO_ROOT="${NOMIS_REPO_ROOT:-$PWD}"
STORAGE_DIR="${STORAGE_DIR:-${NOMIS_REPO_ROOT}/storage}"
MEMORY_DIR="${MEMORY_DIR:-${NOMIS_REPO_ROOT}/memory}"
LOG_DIR="${LOG_DIR:-${NOMIS_REPO_ROOT}/logs}"
OBS_DIR="${OBS_DIR:-${NOMIS_REPO_ROOT}/observability}"

CODE_MEMORY_SQLITE="${CODE_MEMORY_SQLITE:-${MEMORY_DIR}/code_retrieval.sqlite}"
RETRIEVAL_SQLITE="${RETRIEVAL_SQLITE:-${MEMORY_DIR}/retrieval.sqlite}"

SNAP_DIR="${SNAP_DIR:-${NOMIS_REPO_ROOT}/snapshots}"
TS="$(date +'%Y-%m-%d_%H-%M-%S')"
PREFIX="${SNAP_DIR}/eco_${TS}"
MD="${PREFIX}.md"
JSON="${PREFIX}.json"
RAW="${PREFIX}.log"

mkdir -p "$SNAP_DIR"

# ---- утилы ----
log()   { printf '%s %s\n' "[$(date +'%H:%M:%S')]" "$*" | tee -a "$RAW" ; }
ok()    { printf '✅ %s\n' "$*" | tee -a "$RAW" ; }
warn()  { printf '⚠️  %s\n' "$*" | tee -a "$RAW" ; }
fail()  { printf '❌ %s\n' "$*" | tee -a "$RAW" ; }
jqsafe(){ command -v jq >/dev/null 2>&1 || { warn "jq не найден — JSON-обогащение будет ограничено"; return 1; }; return 0; }

exists() { [[ -e "$1" ]]; }

# ---- сборная шапка ----
{
  echo "# Nomis Snapshot — ${TS}"
  echo
  echo "**Host:** $(hostname)  •  **Kernel:** $(uname -sr)  •  **User:** $(whoami)"
  echo
} > "$MD"

# для JSON
cat > "$JSON" <<'JSON'
{
  "meta": {},
  "env": {},
  "process": {},
  "ports": {},
  "endpoints": {},
  "files": {},
  "sqlite": {},
  "logs": {},
  "system": {}
}
JSON

# ---- META ----
log "Собираю метаданные…"
{
  echo "## Meta"
  echo "- Repo root: \`$NOMIS_REPO_ROOT\`"
  echo "- LLM: \`$LLM_URL\`  •  CODER: \`$CODER_URL\`  •  WEB: \`$NOMIS_URL\`"
  echo "- Storage: \`$STORAGE_DIR\`  •  Memory: \`$MEMORY_DIR\`  •  Logs: \`$LOG_DIR\`"
  echo
} >> "$MD"

# ---- ENV Snapshot (важные переменные) ----
log "ENV-снимок…"
{
  echo "## ENV"
  env | grep -E '^(LLM_URL|CODER_URL|NOMIS_|AGENT_|CODE_MEMORY_|FAISS|OPENAI|CUDA|OMP)=' || true
  echo
} >> "$MD"

# ---- Процессы и порты ----
log "Проверяю процессы и порты…"
SS_CMD="ss -lntp 2>/dev/null || netstat -lntp 2>/dev/null || true"
PORTS=$(bash -lc "$SS_CMD")
{
  echo "## Слушающие порты"
  echo '```'
  echo "$PORTS"
  echo '```'
  echo
} >> "$MD"

# Быстрые проверки портов Nomis
check_port () {
  local hostport="$1"
  if ss -lnt "( sport = :${hostport#*:} )" 2>/dev/null | grep -q "${hostport#*:}"; then
    ok "порт ${hostport} слушает"
    echo "\"${hostport}\": true" >> "${PREFIX}.ports.tmp"
  else
    warn "порт ${hostport} не слушает"
    echo "\"${hostport}\": false" >> "${PREFIX}.ports.tmp"
  fi
}

: > "${PREFIX}.ports.tmp"
check_port "127.0.0.1:8010"
check_port "127.0.0.1:8011"
check_port "127.0.0.1:${NOMIS_PORT}"

# ---- HTTP health ----
log "HTTP эндпоинты…"
curlj () { curl -sS --max-time 3 -H 'Accept: application/json' "$1" || true; }

HEALTH_MODELS=$(curlj "${NOMIS_URL}/models/health")
HEALTH_CORE=$(curlj "${NOMIS_URL}/core/status")
PING=$(curl -sS --max-time 4 -XPOST "${NOMIS_URL}/process" -H 'Content-Type: application/json' -d '{"text":"ping"}' || true)

{
  echo "## Health"
  echo "- \`GET /models/health\` → \`${HEALTH_MODELS}\`"
  echo "- \`GET /core/status\` → \`${HEALTH_CORE}\`"
  echo "- \`POST /process\` (ping) → \`${PING}\`"
  echo
} >> "$MD"

# ---- Файлы/директории (must exist) ----
log "Проверяю файловую карту…"
declare -a MUST_HAVE=(
  "${NOMIS_REPO_ROOT}/core/architect_grain.py"
  "${NOMIS_REPO_ROOT}/core/response_scheduler.py"
  "${NOMIS_REPO_ROOT}/core/deepecho.py"
  "${NOMIS_REPO_ROOT}/core/model_adapter.py"
  "${NOMIS_REPO_ROOT}/core/reflection.py"
  "${NOMIS_REPO_ROOT}/core/agent_loop.py"
  "${NOMIS_REPO_ROOT}/core/agent_tools.py"
  "${NOMIS_REPO_ROOT}/core/code_memory.py"
  "${NOMIS_REPO_ROOT}/interfaces/nomis_service.py"
  "${STORAGE_DIR}/entries.jsonl"
  "${STORAGE_DIR}/agent_events.jsonl"
  "${STORAGE_DIR}/code_entries.jsonl"
  "${RETRIEVAL_SQLITE}"
  "${CODE_MEMORY_SQLITE}"
)

MISS=0
{
  echo "## Файлы и размеры"
  echo ""
  for f in "${MUST_HAVE[@]}"; do
    if exists "$f"; then
      size=$(du -h "$f" 2>/dev/null | awk '{print $1}')
      echo "- ✅ \`$f\` — $size"
    else
      echo "- ❌ \`$f\` — отсутствует"
      ((MISS++)) || true
    fi
  done
  echo
} >> "$MD"

# ---- SQLite аудит ----
sqlite_section () {
  local db="$1"
  local name="$2"

  if ! exists "$db"; then
    warn "$name: файл БД не найден: $db"
    {
      echo "### $name"
      echo "- ❌ БД не найдена: \`$db\`"
      echo
    } >> "$MD"
    return
  fi

  log "SQLite аудит: $name ($db)"
  {
    echo "### $name"
    echo "- Путь: \`$db\`"
    echo
    echo '```'
    sqlite3 "$db" "PRAGMA quick_check;" || true
    echo '```'
    echo
    echo "**Статистика:**"
    echo '```'
    sqlite3 "$db" <<'SQL' || true
.headers off
.mode list
SELECT 'tables', count(*) FROM sqlite_schema WHERE type='table';
SELECT 'entries_count', (SELECT count(*) FROM sqlite_schema WHERE name='entries') IS NOT NULL;
SELECT 'fts_tables', group_concat(name) FROM sqlite_schema WHERE type='table' AND name LIKE '%fts%';
SQL
    echo '```'
  } >> "$MD"

  # Специализированные выборки (мягкие, не валим скрипт)
  if [[ "$name" == "General Memory (retrieval.sqlite)" ]]; then
    {
      echo
      echo "**entries (top-3 recents):**"
      echo '```'
      sqlite3 "$db" "SELECT id, ts, role, substr(text,1,80) FROM entries ORDER BY id DESC LIMIT 3;" || true
      echo '```'
      echo
    } >> "$MD"
  fi
  if [[ "$name" == "Code Memory (code_retrieval.sqlite)" ]]; then
    {
      echo
      echo "**code_entries (top-3 recents):**"
      echo '```'
      sqlite3 "$db" "SELECT id, ts, scope, substr(text,1,80) FROM code_entries ORDER BY id DESC LIMIT 3;" || true
      echo '```'
      echo
    } >> "$MD"
  fi
}

{
  echo "## SQLite"
} >> "$MD"

sqlite_section "$RETRIEVAL_SQLITE" "General Memory (retrieval.sqlite)"
sqlite_section "$CODE_MEMORY_SQLITE" "Code Memory (code_retrieval.sqlite)"

# ---- JSONL размеры и «живые хвосты» ----
log "Размеры JSONL и хвосты…"
tail_safe () { [[ -f "$1" ]] && tail -n 5 "$1" || true; }
{
  echo "## JSONL хвосты"
  for j in "${STORAGE_DIR}/entries.jsonl" "${STORAGE_DIR}/agent_events.jsonl" "${STORAGE_DIR}/code_entries.jsonl"; do
    echo "### $(basename "$j")"
    if [[ -f "$j" ]]; then
      echo "- size: $(du -h "$j" | awk '{print $1}') ; lines: $(wc -l < "$j")"
      echo '```'
      tail_safe "$j"
      echo '```'
    else
      echo "- ❌ нет файла"
    fi
    echo
  done
} >> "$MD"

# ---- Логи ----
log "Снимок логов…"
{
  echo "## Logs"
  for l in "${LOG_DIR}/nomis_web.out.log" "${LOG_DIR}/nomis_web.err.log" "${LOG_DIR}/llama_cpp.server.log"; do
    echo "### $(basename "$l")"
    if [[ -f "$l" ]]; then
      echo "- size: $(du -h "$l" | awk '{print $1}')"
      echo '```'
      tail -n 50 "$l" || true
      echo '```'
    else
      echo "- (нет файла)"
    fi
    echo
  done
} >> "$MD"

# ---- Системное здоровье ----
log "Системное здоровье…"
DISK=$(df -h "${NOMIS_REPO_ROOT}" | awk 'NR==2{print $5" used of "$2", free "$4}')
INODES=$(df -i "${NOMIS_REPO_ROOT}" | awk 'NR==2{print $5" inodes used, free "$4}')
ULIMIT=$(ulimit -a 2>/dev/null || true)
PYV=$(python3 -V 2>/dev/null || true)

{
  echo "## System"
  echo "- Disk: ${DISK}"
  echo "- Inodes: ${INODES}"
  echo "- Python: ${PYV:-n/a}"
  echo
  echo "<details><summary>ulimit</summary>"
  echo
  echo '```'
  echo "$ULIMIT"
  echo '```'
  echo
  echo "</details>"
  echo
} >> "$MD"

# ---- Сводка статусов ----
log "Сводка…"
SUMMARY_MD="${PREFIX}.status.tmp"
: > "$SUMMARY_MD"

# Порты
PORT_OK=$(grep -c ': true' "${PREFIX}.ports.tmp" || true)
PORT_NE=$(grep -c ': false' "${PREFIX}.ports.tmp" || true)

# Health JSON
MODELS_OK=$(printf '%s' "$HEALTH_MODELS" | grep -o '"ok":[ ]*true' | wc -l | tr -d ' ')
CORE_SEEN=$(test -n "$HEALTH_CORE" && echo 1 || echo 0)

{
  echo "## Итог"
  echo "- Порты ок: ${PORT_OK} ; не слушают: ${PORT_NE}"
  echo "- /models/health ok: ${MODELS_OK}"
  echo "- /core/status получен: ${CORE_SEEN}"
  echo "- Пропущенных must-have файлов: ${MISS}"
  echo
  if [[ "$PORT_NE" -gt 0 || "$MISS" -gt 0 || "$MODELS_OK" -eq 0 ]]; then
    echo "### Вердикт: ⚠️ требуется внимание"
  else
    echo "### Вердикт: ✅ базовое здоровье в норме"
  fi
} >> "$MD"

# ---- JSON агрегирование (минимальное, без jq) ----
# Записываем очень кратко ключевые флаги (если есть jq — можно обогатить отдельно)
cat >> "$JSON" <<JSONADD
{
  "meta": {"timestamp": "${TS}"},
  "env": {"NOMIS_REPO_ROOT": "${NOMIS_REPO_ROOT}", "NOMIS_URL": "${NOMIS_URL}", "LLM_URL": "${LLM_URL}", "CODER_URL": "${CODER_URL}"},
  "process": {},
  "ports": {"8010": $(grep -q '"127.0.0.1:8010": true' "${PREFIX}.ports.tmp" && echo true || echo false),
            "8011": $(grep -q '"127.0.0.1:8011": true' "${PREFIX}.ports.tmp" && echo true || echo false),
            "${NOMIS_PORT}": $(grep -q "\"127.0.0.1:${NOMIS_PORT}\": true" "${PREFIX}.ports.tmp" && echo true || echo false)},
  "endpoints": {"models_health_ok": ${MODELS_OK:-0}, "core_status_seen": ${CORE_SEEN:-0}},
  "files": {"missing": ${MISS}},
  "sqlite": {"retrieval_exists": $(exists "$RETRIEVAL_SQLITE" && echo true || echo false),
             "code_exists": $(exists "$CODE_MEMORY_SQLITE" && echo true || echo false)},
  "logs": {},
  "system": {"disk": "$(printf '%s' "$DISK")", "python": "$(printf '%s' "$PYV")"}
}
JSONADD

rm -f "${PREFIX}.ports.tmp" "${SUMMARY_MD}"

ok "Снэпшот готов:"
echo " - ${MD}"
echo " - ${JSON}"
echo " - ${RAW}"
