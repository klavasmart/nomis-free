# HTTP Контракты

## POST /process
Input:  `{"text": string, "request_id"?: string}`
Output: `{"ok": true, "text": string, "final": string, "idempotent": bool, "session_id": string}`

## POST /process/sse
SSE: `start {}` → `final {"final": string}` → `done {"ok": true}`

## GET /memory/search?q=...&k=...
Output: `{"ok": true, "items": [{"ts": int, "role": string, "text": string, "meta": {...}}]}`
Замечания: поддерживается `"кавычечный"` фразовый поиск, `k` ∈ [1..200].

## GET /ready
Output: `{ "ok": bool, "ready": bool, "degraded": bool, "faiss_lag_entries"?: int, "checks": { ... } }`

- `checks.jsonl_rw|fts5_read|disk_quota` обязательны (`required: true`).
- `checks.llm_*` и `checks.faiss_sync` необязательные (`required: false`) и не блокируют readiness.
- Gauge `nomis_ready_degraded` и поле `faiss_lag_entries` дублируют ключевые значения для мониторинга.
