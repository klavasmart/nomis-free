# Contracts v0.1 (Nomis / Plamya Teni)

Status: frozen (v0.1)  
Scope: Continuum events (JSONL), citations payload, House response, meta-anchor chain.

## 0. Conventions
- All timestamps are ISO8601 UTC with `Z` suffix.
- `memory/continuum_log.jsonl` is **append-only**.
- Each line in JSONL is a valid JSON object (UTF-8).
- One “turn” is correlated by `corr_id`.
- `data` contains the *semantic payload* of an event.
- `meta` contains *system metadata* (phase/policy/naura/stream), and must not duplicate primary payloads.
  - Specifically: `dialogue.llm.out` keeps citations **only in `data.citations`** (no citations in meta).

---

## 1. Continuum Event (memory/continuum_log.jsonl)

### 1.1 Base shape (common for all events)
```json
{
  "ts": "2025-12-19T12:34:56Z",
  "event": "senses.text.in",
  "session_id": "chat_123",
  "corr_id": "turn_000042",
  "data": {},
  "meta": {}
}
```

### 1.2 Required fields

| field      | type    | required | notes                              |
|------------|---------|----------|------------------------------------|
| ts         | string  | yes      | ISO8601 UTC (Z)                    |
| event      | string  | yes      | see §1.4                          |
| session_id | string  | yes      | chat/session identifier            |
| corr_id    | string  | yes      | correlates all events of a turn    |
| data       | object  | yes      | event-specific payload             |
| meta       | object  | yes      | system metadata, may be `{}`       |

### 1.3 meta structure (optional sub-objects)
```json
{
  "phase": "Integration",
  "policy": { "anti_idol_trigger": false },
  "naura": { "mode": "guide", "depth": "medium", "risk_flags": [] },
  "stream": { "ttfb_ms": 320, "chunks": 48 }
}
```
- `meta.policy` is flag-only (readability & single-source-of-truth).
- Anti-idol reasons live in `data` of `policy.anti_idol`.

### 1.4 Mandatory event types (v0.1)

- `senses.text.in`
- `naura.snapshot`
- `policy.anti_idol`
- `dialogue.llm.out`
- `continuum.anchor.created`
- `system.note`

### 1.5 Event-specific data contracts

- `senses.text.in`
  ```json
  { "text": "привет" }
  ```

- `naura.snapshot`
  ```json
  {
    "mode": "guide",
    "depth": "medium",
    "risk_flags": [],
    "actions": []
  }
  ```
  - `actions` can include `cooldown`, `grounding`, `stop_and_escalate` etc.

- `policy.anti_idol`
  ```json
  {
    "anti_idol_trigger": true,
    "anti_idol_reasons": ["only_friend", "better_than_people"],
    "tone_applied": true
  }
  ```

- `dialogue.llm.out`
  ```json
  {
    "text": "… ответ с [1] и [2] …",
    "citations": [ /* see §2 */ ],
    "backend": "llama.cpp.http",
    "finish_reason": "stop"
  }
  ```
  - Citations are present only in `data.citations` (not in meta).

- `continuum.anchor.created`
  ```json
  {
    "phase": "Integration",
    "manifest_path": "continuum/manifest_2025-12-19_Integration.txt",
    "meta_anchor_path": "continuum/meta_anchor_2025-12-19_110000_Integration.json",
    "anchor_hash": "sha256:…"
  }
  ```

- `system.note`
  ```json
  { "note": "index rebuild started" }
  ```

---

## 2. Citations payload

Citations appear in `dialogue.llm.out.data.citations` and are referenced in text as `[n]`.

```json
{
  "idx": 1,
  "title": "CONTINUUM.md",
  "path": "docs/CONTINUUM.md",
  "snippet": "..."
}
```

Recommended (optional) fields:
- `chunk_id` (stable reference to SQLite chunk)
- `score` (retrieval score, e.g. bm25)

Rule: text markers `[idx]` must match `citations[].idx`.

---

## 3. House response (GET /api/nomis/house)

```json
{
  "phase": "Integration",
  "last_updated_ts": "2025-12-19T12:35:10Z",
  "climate_tail": [ /* last N continuum events */ ],
  "anchors": [
    {
      "ts": "2025-12-19T11:00:00Z",
      "phase": "Integration",
      "manifest_path": "continuum/manifest_2025-12-19_Integration.txt",
      "anchor_hash": "sha256:…"
    }
  ],
  "naura_trace": { "mode": "guide", "depth": "medium", "risk_flags": [], "actions": [] },
  "policy_signals": { "anti_idol_trigger": false, "reasons": [] },
  "llm": { "backend": "llama.cpp.http", "model": "…" },
  "llm_stream_metrics": { "ttfb_ms": 320, "total_chunks": 48, "finish_reason": "stop" }
}
```

Notes:
- `climate_tail` entries are the same objects as in JSONL (may omit heavy `data.text` if redacted).
- `policy_signals.reasons` are last-known reasons from `policy.anti_idol` (if triggered).

---

## 4. Meta-anchor file (continuum/meta_anchor_<ts>.json)

```json
{
  "ts": "2025-12-19T11:00:00Z",
  "phase": "Integration",
  "hash_alg": "sha256",
  "prev_anchor_hash": "sha256:…",
  "manifest_path": "continuum/manifest_2025-12-19_Integration.txt",
  "manifest_hash": "sha256:…",
  "continuum_tail_hash": "sha256:…",
  "anchor_hash": "sha256:…"
}
```

Anchor hash computation (v0.1):
```
anchor_hash = sha256(ts + phase + prev_anchor_hash + manifest_hash + continuum_tail_hash)
```

---

## 5. Conversation Engine sequence (normative)

1. Create ConversationHandle (session_id, corr_id); load UserState if persisted.
2. Load climate tail (last N events for session).
3. RAG retrieve chunks → build citations `[n]`.
4. `naura.evaluate(...)` (UserState + last turns + climate tail + policy tail)
   - append event `naura.snapshot`.
5. Build prompt via `subject_adapter` (DNA + climate + RAG + naura).
6. `llm_engine.runner.stream()` (SSE chunk stream + ping); measure `ttfb_ms`, `chunks`.
7. Post-answer policy: `anti_idol.detect/decision`
   - if triggered apply Loki tone.
   - append event `policy.anti_idol` (reasons in data).
8. Append event `dialogue.llm.out` (final text + citations + backend + finish_reason).
9. House aggregates are derived from events (may be cached, but source of truth is log).

---

## 6. Definition of Done (tests)

1. **SSE streaming** (FastAPI): receives `chunk`, optional `ping`, then `done`; records TTFB and chunks.
2. **RAG retrieval**: indexes a fixture doc; verify bm25 order; verify `[n]` markers и `citations[]`.
3. **Anti-idol**: parametrized triggers; verify `policy.anti_idol` event + Loki tone + `meta.policy.anti_idol_trigger`.
4. **House aggregator**: после эмуляции событий `/api/nomis/house` возвращает correct phase, anchors, naura_trace, policy_signals, metrics.
5. **Anchor chain**: creation writes correct hashes; verifier пересчитывает `anchor_hash`.
6. **Order/correlation**: для одного `corr_id` события идут: `senses.text.in → naura.snapshot → (policy.anti_idol optional) → dialogue.llm.out`.
7. **Schema validation**: каждая строка `continuum_log.jsonl` валидируется Pydantic-моделью.

---

## 7. Event → Conversation Engine mapping (normative)

| Event                    | When it is written                                        | `data` minimum                                                        | `meta` minimum                          |
|-------------------------|----------------------------------------------------------|------------------------------------------------------------------------|-----------------------------------------|
| `senses.text.in`        | Immediately after receiving user input, before Naura/RAG | `{ "text": str }`                                                     | `phase` if known (optional)             |
| `naura.snapshot`        | Right after `naura.evaluate`, before building the prompt  | `{ "mode", "depth", "risk_flags", "actions" }`                       | `phase`                                 |
| `policy.anti_idol`      | Post-answer, directly after decision / tone application  | `{ "anti_idol_trigger", "anti_idol_reasons", "tone_applied" }`       | `policy.anti_idol_trigger`, `phase`     |
| `dialogue.llm.out`      | After streaming completes and all policies applied       | `{ "text", "citations", "backend", "finish_reason" }`               | `phase`, `stream` (ttfb/chunks), `naura` |
| `continuum.anchor.created` | In the anchor ritual, after manifest/meta_anchor written | `{ "phase", "manifest_path", "meta_anchor_path", "anchor_hash" }` | `phase`                                 |
| `system.note`           | Any service/system note (reindex, migrations, etc.)       | `{ "note": str }`                                                     | optional                                 |

Turn order for a single `corr_id` (DoD correlation-order test):

1. `senses.text.in`
2. `naura.snapshot`
3. `policy.anti_idol` (only when triggered; optional otherwise)
4. `dialogue.llm.out`
