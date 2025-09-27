#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== fix_all: start in $PWD =="

# ── 0) ENV-ограждения
export NOMIS_ENABLE_WEBHOOK=0              # гасим legacy-binder
: "${NOMIS_SESSIONS_BACKEND:=fallback}"    # роутер сессий по умолчанию — fallback

# ── 1) Патч guard в interfaces/adapter_webhook.py (идемпотентно)
python3 - <<'PY'
from pathlib import Path
p = Path("interfaces/adapter_webhook.py")
if not p.exists():
    print("[SKIP] interfaces/adapter_webhook.py not found")
else:
    s = p.read_text(encoding="utf-8")
    if "NOMIS_ENABLE_WEBHOOK" in s and "disabled by NOMIS_ENABLE_WEBHOOK" in s:
        print("[OK] adapter_webhook guard already present")
    else:
        guard = (
            "import os, sys\n"
            "if os.getenv('NOMIS_ENABLE_WEBHOOK','0').lower() not in ('1','true','yes'):\n"
            "    print('[adapter_webhook] disabled by NOMIS_ENABLE_WEBHOOK', flush=True)\n"
            "    sys.exit(0)\n\n"
        )
        p.write_text(guard + s, encoding="utf-8")
        print("[OK] adapter_webhook guard inserted")
PY
python3 -m py_compile interfaces/adapter_webhook.py || true

# ── 2) Гарантируем inline /memory/search с фильтром ?sid= (идемпотентная замена/добавление)
python3 - <<'PY'
from pathlib import Path, re
fp = Path("interfaces/nomis_real_service.py")
s = fp.read_text(encoding="utf-8")
handler = '''
@app.get("/memory/search")
async def memory_search(q: str, k: int = 5, sid: str = None):
    try:
        res = app.state.mm.search(q, top_k=k)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=200)
    # res: {"engine":"...", "hits":[{..., "meta": {...}}]}
    if isinstance(res, dict) and sid:
        hits = res.get("hits") or []
        if isinstance(hits, list):
            hits = [h for h in hits if isinstance(h, dict) and ((h.get("meta") or {}).get("session_id") == sid)]
            res["hits"] = hits
    return JSONResponse({"ok": True, "hits": res})
'''.lstrip("\n")

pat = re.compile(r'@app\.get\("/memory/search"\)\s*async def\s+\w+\s*\([^)]*\):[\s\S]*?(?=\n@app\.|\Z)', re.M)
m = pat.search(s)
if m:
    s = s[:m.start()] + handler + s[m.end():]
    fp.write_text(s, encoding="utf-8")
    print("[OK] /memory/search replaced")
elif '@app.get("/memory/search")' in s:
    # на всякий — если маркер есть, но паттерн не схватился
    fp.write_text(s + "\n\n" + handler, encoding="utf-8")
    print("[OK] /memory/search appended (marker existed)")
else:
    fp.write_text(s + "\n\n" + handler, encoding="utf-8")
    print("[OK] /memory/search appended")
PY
python3 -m py_compile interfaces/nomis_real_service.py

# ── 3) Жёсткий рестарт только real-сервиса на :8090
./bin/nomisctl stop || true
pkill -f 'uvicorn .*interfaces\.adapter_webhook:app' || true
pkill -f 'uvicorn .*interfaces\.nomis_real_service:app' || true
pkill -f 'gunicorn .*interfaces\.(adapter_webhook|nomis_real_service):app' || true
fuser -k 8090/tcp || true

./bin/nomisctl start
for i in $(seq 1 50); do
  curl -sf http://127.0.0.1:8090/models/health >/dev/null && break
  sleep 0.2
done

# ── 4) Быстрые ассерты маршрутов
echo "-- OpenAPI paths --"
curl -s http://127.0.0.1:8090/openapi.json | jq -r '.paths | keys[]' | sed -n '1,120p'
curl -s http://127.0.0.1:8090/openapi.json | jq -e -r '.paths | keys[]' | grep -q '^/memory/search$' \
  || { echo "!! /memory/search missing in OpenAPI"; exit 1; }

# ── 5) E2E: /process -> sid, SSE первый event -> sid
RESP="$(curl -s -XPOST http://127.0.0.1:8090/process -H 'Content-Type: application/json' -d '{"text":"fix_all smoke"}')"
echo "$RESP" | jq .
SID="$(jq -r '.session_id // empty' <<<"$RESP")"
if [[ -z "$SID" ]]; then
  echo "!! /process did not return session_id"
  tail -n 120 logs/nomis-web.log || true
  exit 1
fi
echo "SID=$SID"

echo "-- SSE head --"
timeout 6s curl -s -N -XPOST http://127.0.0.1:8090/process/sse \
  -H 'Content-Type: application/json' -H 'Accept: text/event-stream' \
  -d "$(jq -nc --arg t 'stream me' --arg sid "$SID" '{text:$t,session_id:$sid}')" \
  | sed -n '1,6p' || true

# ── 6) Если нет smoke-скрипта — создадим минимальный и прогоняем
if [[ ! -x scripts/smoke_search_sid.sh ]]; then
  mkdir -p scripts
  cat > scripts/smoke_search_sid.sh <<'BASH'
#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
T="sidprobe-$(date +%s)"

post(){ curl -s -XPOST http://127.0.0.1:8090/process -H 'Content-Type: application/json' -d "$1"; }
gethits(){ curl -s -G http://127.0.0.1:8090/memory/search --data-urlencode "q=$T" --data "k=${2:-50}" ${1:+--data "sid=$1"}; }

SID_A="$(post "{\"text\":\"$T hello from A\"}" | jq -r '.session_id')"
post "{\"text\":\"$T second A\",\"session_id\":\"$SID_A\"}" >/dev/null
SID_B="$(post "{\"text\":\"$T hello from B\"}" | jq -r '.session_id')"
post "{\"text\":\"$T second B\",\"session_id\":\"$SID_B\"}" >/dev/null

echo "SIDA=$SID_A"; echo "SIDB=$SID_B"
echo "-- unfiltered --"
gethits "" 10 | jq -r '.hits.hits // .hits | .[] | [.ts, .role, (.meta.session_id // "-"), .text] | @tsv' | sed -n '1,10p'
echo "-- filtered A --"
gethits "$SID_A" 10 | jq -r '.hits.hits // .hits | .[] | [.ts, .role, (.meta.session_id // "-"), .text] | @tsv'
echo "-- filtered B --"
gethits "$SID_B" 10 | jq -r '.hits.hits // .hits | .[] | [.ts, .role, (.meta.session_id // "-"), .text] | @tsv'
BASH
  chmod +x scripts/smoke_search_sid.sh
  echo "[OK] wrote scripts/smoke_search_sid.sh"
fi

echo "-- run smoke_search_sid.sh --"
scripts/smoke_search_sid.sh || { echo '!! smoke_search_sid failed'; exit 1; }

echo "✅ fix_all: OK"
