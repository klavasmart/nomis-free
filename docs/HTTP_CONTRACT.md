# HTTP Контракты

## POST /process
Input:  `{"text": string, "request_id"?: string}`
Output: `{"ok": true, "text": string, "final": string, "idempotent": bool, "session_id": string}`

## POST /process/sse
SSE: `start {}` → `final {"final": string}` → `done {"ok": true}`

## GET /memory/search?q=...&k=...
Output: `{"ok": true, "items": [{"ts": int, "role": string, "text": string, "meta": {...}}]}`
Замечания: поддерживается `"кавычечный"` фразовый поиск, `k` ∈ [1..200].
