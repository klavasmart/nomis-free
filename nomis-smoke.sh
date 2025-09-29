set -e
base=${1:-http://127.0.0.1:8090}
echo "[health]"; curl -s $base/models/health | jq .
echo "[emb]   "; curl -s $base/memory/embeddings/status | jq .
echo "[reindex]"; curl -s -XPOST $base/memory/reindex | jq .
echo "[search]"; curl -s "$base/memory/search?q=hello%20nomis&k=3" | jq .
RID=req_$(python3 - <<'PY'
import uuid; print(uuid.uuid4().hex)
PY
)
echo "[proc1]"; curl -s -XPOST $base/process -H 'Content-Type: application/json' -d "{\"text\":\"ping\",\"request_id\":\"$RID\"}" | jq .
echo "[proc2]"; curl -s -XPOST $base/process -H 'Content-Type: application/json' -d "{\"text\":\"ping\",\"request_id\":\"$RID\"}" | jq .
