#!/usr/bin/env bash
# test_system.sh — проверка Nomis: llama-server, agent, memory, запись в БД
set -uo pipefail

ROOT="$HOME/nomis_project"
MEM_API="http://127.0.0.1:8001"
AGENT_API="http://127.0.0.1:8002/ask"
LLAMA_URL="http://127.0.0.1:5000"
DB="$ROOT/memory_engine/storage.db"

# colors
GREEN="\033[32m"; YELLOW="\033[33m"; RED="\033[31m"; RESET="\033[0m"

echo -e "${YELLOW}=== Nomis quick system check ===${RESET}"
date
echo

echo -e "${YELLOW}1) Processes & ports${RESET}"
ps aux | grep -E 'llama-server|llama-run' | grep -v grep || true
ss -ltnp | grep -E ':5000|:8001|:8002|:1337' || true
echo

echo -e "${YELLOW}2) Health endpoints${RESET}"
printf "llama-server (HTTP root): "
code=$(curl -s -o /dev/null -w "%{http_code}" "$LLAMA_URL/" || echo "000")
echo -e "HTTP ${code}"
printf "memory /health: "
curl -fsS "$MEM_API/health" 2>/dev/null || echo "memory down"
printf "\nagent /health: "
curl -fsS "http://127.0.0.1:8002/health" 2>/dev/null || echo "agent down"
echo; echo

echo -e "${YELLOW}3) Test llama-server (prompt)${RESET}"
resp=$(curl -sS -X POST "$LLAMA_URL/" -H "Content-Type: application/json" -d '{"prompt":"Hello test from Nomis health check. Say ok in one word."}' 2>/dev/null || true)
if [ -n "$resp" ]; then
  echo "llama-server replied (trimmed):"
  echo "$resp" | sed -n '1,6p'
else
  echo -e "${RED}No reply from llama-server (or curl failed)${RESET}"
fi
echo

echo -e "${YELLOW}4) Test agent -> llama -> memory (POST /ask)${RESET}"
UNIQ="nomis_test_$(date +%s%3N)"
payload="{\"text\":\"Тест сохранения ${UNIQ}\"}"
echo "Payload: $payload"
ans=$(curl -sS -X POST "$AGENT_API" -H "Content-Type: application/json" -d "$payload" 2>/dev/null || echo "__CURL_FAILED__")
if [ "$ans" = "__CURL_FAILED__" ]; then
  echo -e "${RED}Agent request failed (curl)${RESET}"
else
  echo "Agent response (trimmed):"
  echo "$ans" | sed -n '1,8p'
fi
echo

echo -e "${YELLOW}5) Check memory DB for the test entry${RESET}"
if [ ! -f "$DB" ]; then
  echo -e "${RED}DB not found: $DB${RESET}"
else
  # Try to find the unique token in the last 50 records
  match=$(sqlite3 "$DB" "SELECT id, title, substr(text,1,200), created_at FROM memory ORDER BY created_at DESC LIMIT 50;" | grep "$UNIQ" || true)
  if [ -n "$match" ]; then
    echo -e "${GREEN}Found test entry in DB:${RESET}"
    echo "$match"
  else
    echo -e "${RED}Test entry NOT found in DB (may not have been saved yet)${RESET}"
    echo "Show last 5 rows for manual inspection:"
    sqlite3 "$DB" "SELECT id, title, substr(text,1,120), created_at FROM memory ORDER BY created_at DESC LIMIT 5;" || true
  fi
fi
echo

echo -e "${YELLOW}Summary:${RESET}"
# Summarize basic pass/fail
[ "$code" = "200" ] && echo -e "${GREEN}llama-server HTTP OK${RESET}" || echo -e "${RED}llama-server HTTP not OK (code: $code)${RESET}"
curl -sSf "$MEM_API/health" >/dev/null 2>&1 && echo -e "${GREEN}memory_engine /health OK${RESET}" || echo -e "${RED}memory_engine /health FAIL${RESET}"
curl -sSf "http://127.0.0.1:8002/health" >/dev/null 2>&1 && echo -e "${GREEN}agent /health OK${RESET}" || echo -e "${RED}agent /health FAIL${RESET}"

echo -e "${YELLOW}=== end of check ===${RESET}"
