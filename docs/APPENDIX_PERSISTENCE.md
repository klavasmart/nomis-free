# APPENDIX: Persistence & Migrations

## Conversation Identity & Threading
- Runtime `conversation_id` **always equals `str(chat_id)`**. The SQLite `messages.chat_id` column stores the UUID string, and every downstream store (dialogue_event.state_snapshot.meta, continuum events, Naura logs) uses the same string for joins (`apps/api/app/routers/messages.py:260-324`, `apps/api/app/db/repos/continuum_repo.py:9-34`).
- `dialogue_event.conversation_id` and `state_snapshot.conversation_id` inherit the chat UUID when conversation/LLM hooks persist events (`apps/api/app/db/repos/continuum_repo.py:9-52`). This convention must remain stable when migrating to Postgres.

| Identifier | Generation | Storage | Usage (writers/readers) |
| --- | --- | --- | --- |
| `chat_id` | UUID4 in chat router (`apps/api/app/routers/chats.py:43-57`). | `chats.id`, referenced by `messages.chat_id`, `files.chat_id`. | Ensures per-dialog isolation everywhere (web UI, SSE, continuum). |
| `conversation_id` | Alias `str(chat_id)` passed to continuum writers (`apps/api/app/db/repos/continuum_repo.py:9-34`). | `dialogue_event.conversation_id`, `state_snapshot.conversation_id`, `memory/continuum.db.events.session_id`. | Joins House aggregates with chat history (`service/house.py:184-275`). |

> **Note:** automated House snapshots compiled by `service/memory_daemon.py` store `conversation_id=null` because the snapshot reflects the global climate rather than a single chat. Dialogue events continue to carry the per-chat UUID, so per-thread snapshots can be layered later if needed.
| `message_id` | UUID4 when inserting user/assistant rows (`apps/api/app/routers/messages.py:289-324`). | `messages.id`, cascades into `messages.parent_id`/regen links and SSE payloads. | SSE start chunks, regen, cancel, metrics. |
| `request_id` | Provided by client or auto `req_<uuid>`; regen uses `regen_<uuid>` (`apps/api/app/routers/messages.py:260-349`, `apps/api/app/routers/messages.py:409-471`). | `messages.request_id` (unique per chat), SSE payload meta, continuum meta (`apps/api/app/services/llm.py:225-280`). | Deduplicates retries, drives `_existing_response`, cancel_request lookup. |

## ERD Snapshot
- `chats` own many `messages`; deleting a chat cascades and clears optional `files.chat_id` pointers (`apps/api/app/core/db.py:37-74`).
- `messages` form a tree via `parent_id` and regen links (`supersedes_id`, `superseded_by_id`), carry request-level metadata, and expose FTS mirrors for search (`apps/api/app/core/db.py:46-165`).
- `files`/`file_chunks` capture uploads plus derived RAG chunks; `file_chunks_fts` powers `/retrieve` and `/tools/files.read` (`apps/api/app/core/db.py:63-139`, `apps/api/app/services/files.py:60-154`).
- `settings`/`prompts` are standalone tables surfaced through REST; no foreign keys (`apps/api/app/routers/settings.py:15-35`, `apps/api/app/routers/prompts.py:14-66`).
- Continuum tables (`facet`, `scroll`, `scroll_tag`, `dialogue_event`, `pattern_patch`, `state_snapshot`) live in SQLAlchemy metadata for Alembic and back the `/api/nomis/house` aggregate (`apps/api/app/db/models/continuum.py:18-155`).
- Lightweight runtime DB `memory/continuum.db` mirrors JSON events for House tails (`memory/continuum_db.py:1-80`).

## Table Details (with Index Reasons)
| Table | Columns / Keys | Index / Trigger Purpose | Writers (and WHEN) | Readers |
| - | - | - | - | - |
| `chats` | `id TEXT PK`, `title`, `archived`, JSON `meta`, optional `system_prompt`, timestamps (`apps/api/app/core/db.py:37-45`). | – | REST create/update/delete commits immediately via chat router (`apps/api/app/routers/chats.py:30-187`). | Fetch in `/api/chats*`; guard check in message/file uploads before inserts (`apps/api/app/routers/messages.py:289-324`). |
| `messages` | PK `id`, FK `chat_id`, optional `parent_id`, regen links, `status`, `role`, `content`, timestamps, JSON attachments/tool/meta/params (`apps/api/app/core/db.py:46-165`). | - `idx_messages_chat_parent`: fast ancestry lookup for regen forks. <br> - `idx_messages_chat_supersedes`: find superseded turns. <br> - Unique `idx_messages_chat_request`: dedupe concurrent POSTs. <br> - `messages_fts` triggers keep search corpus in sync. | - Insert user+assistant shells before calling LLM (`apps/api/app/routers/messages.py:260-405`). <br> - `_save_assistant` + `_set_status` fire after SSE `done`/`error` to update content/status (`apps/api/app/services/llm.py:135-510`). <br> - Regen/cancel mutations run after user actions (`apps/api/app/services/messages.py:1-230`). | - UI GET `/api/chats/{id}/messages`. <br> - `/api/chats/{id}/search` via FTS. <br> - SSE replay for duplicate request IDs (`apps/api/app/routers/messages.py:149-187`). |
| `messages_fts` | Virtual `fts5` table (`apps/api/app/core/db.py:80-99`). | Trigger trio ensures user/assistant edits stay searchable without reindex. | Auto. | Full-text search endpoint (`apps/api/app/routers/search.py:29-56`). |
| `files` | `id PK`, optional `chat_id`, `filename`, `mimetype`, `size`, `sha256`, `path`, timestamps, JSON `meta` (`apps/api/app/core/db.py:63-74`). | `idx_files_sha` dedupes uploads & speeds collision lookup. | Upload pipeline persists metadata right after validating size/mime; bytes flushed before DB commit (`apps/api/app/routers/files.py:22-68`, `apps/api/app/services/files.py:90-154`). | `/api/files/{id}` download; chunker joins for RAG (`apps/api/app/services/retrieve.py:12-73`). |
| `file_chunks` / `file_chunks_fts` | Chunk offsets/text plus FTS mirror (`apps/api/app/core/db.py:100-139`). | `file_chunks_fts` triggers keep search index fresh; no adhoc UPDATEs needed. | `ingest_files` runs after attachments are selected in UI (`apps/api/app/services/files.py:90-154`). | `/api/chats/{chat_id}/retrieve`, `/api/tools/files.read` serve citations/responses (`apps/api/app/routers/tools.py:59-104`). |
| `settings` | `key PK`, JSON `value`, `updated_at` (`apps/api/app/core/db.py:75-79`). | – | Modified via `/api/settings/{key}` PATCH; rows replaced in same transaction (`apps/api/app/routers/settings.py:15-35`). | `/api/settings` GET on UI bootstraps toggles. |
| `prompts` | `id PK`, `title`, `text`, JSON `tags`, optional `hotkey`, timestamps (`apps/api/app/core/db.py:109-117`). | `ix_prompts_title` powers quick lookup by name/hotkey. | Created/updated after validation inside service (`apps/api/app/services/prompts.py:12-82`). | `/api/prompts` list and composer palette. |
| `facet` | `facet_id PK`, `name` unique, `function_role`, `created_at` (`apps/api/app/db/models/continuum.py:18-37`). | Unique name ensures idempotent seeding. | Alembic seed + manual inserts via admin scripts post-deploy. | House rebuild reads to attach scrolls. |
| `scroll` / `scroll_tag` | Scroll metadata + tags referencing facets (`apps/api/app/db/models/continuum.py:40-80`). | `scroll_tag.tag` index accelerates label filters. | `create_scroll` invoked when onboarding new rituals (`apps/api/app/db/repos/continuum_repo.py:34-48`). | House renderers, internal dashboards. |
| `dialogue_event` | `event_id PK`, `occurred_at`, `conversation_id`, `speaker`, `content`, JSON `meta` (`apps/api/app/db/models/continuum.py:83-108`). | Indexes on `occurred_at`, `conversation_id`, `speaker`; optional GIN on `meta` for Postgres filtering (`apps/api/alembic/versions/0015_continuum_tables.py:33-77`). | `safe_add_dialogue_event` called after each user insert and after SSE `done` commits the assistant text (before returning `done` frame) (`apps/api/app/routers/messages.py:326-340`, `apps/api/app/services/llm.py:435-466`). | House aggregator + observability queries. |
| `pattern_patch` | `patch_id PK`, `auto_thought`, `patch_thought`, `micro_action`, `active`, `created_at` (`apps/api/app/db/models/continuum.py:110-130`). | `ix_pattern_patch_active` quickly lists active micro-actions. | Set by Naura trainers/ops scripts. | Policy dashboards, not yet exposed in REST. |
| `state_snapshot` | `snapshot_id PK`, `created_at`, optional `conversation_id`, JSON `state`, `invariants`, `note` (`apps/api/app/db/models/continuum.py:132-155`). | Indexes on `created_at` and `conversation_id` for recent snapshots. | `safe_add_snapshot` executed after Naura or House rebuild materializes a state (usually post-stream completion) (`apps/api/app/db/repos/continuum_repo.py:34-52`). | `/api/nomis/house` fallback + forensics. |

## JSON / JSONB Contracts
- SQLite stores JSON columns as TEXT; Postgres migrations should upgrade them to JSONB but the **contracted keys** remain: `messages.metadata` must include `citations` when RAG context applied, `dialogue_event.meta` only exposes `phase`, `policy`, `naura`, `stream.ttfb_ms/chunks` (see filtering logic in `service/house.py:49-121`).
- `state_snapshot.state` follows `NomisHouseState` schema (`apps/api/app/schemas.py:127-176`); avoid adding ad-hoc keys without updating that model.
- `memory/continuum_db` stores `data`/`meta` JSON strings; `HouseAggregator._coerce_event` enforces canonical keys for each event type (e.g., `dialogue.llm.out` must set `text`, `citations`, `backend`, `finish_reason`) (`service/house.py:20-122`).

| JSON key | Type | Producer | Consumer | Notes |
| --- | --- | --- | --- | --- |
| `messages.metadata.citations` | list[dict] | `_build_metadata` when RAG hits exist (`apps/api/app/services/llm.py:206-279`). | UI citations strip + House climate. | Include `chunk_id`, `file_id`, `highlight`, `score`. |
| `dialogue_event.meta.phase` | str | `_coerce_event`/LLM meta when phase known (`service/house.py:20-115`). | House timeline, Naura diagnostics. | Required for climate colouring; default `Integration`. |
| `dialogue_event.meta.stream.ttfb_ms` | float | `_stream_proxy` metrics flush (`apps/api/app/services/llm.py:435-466`). | `/api/nomis/house` mind-loop metrics. | Add `meta.schema_version = 1` when evolving schema. |
| `state_snapshot.state.focus.actor/text` | str | `HouseAggregator` snapshot build (`service/house.py:184-312`). | `/api/nomis/house` focus card. | Obeys `NomisHouseState` pydantic contract (`apps/api/app/schemas.py:127-176`). |
| `memory/continuum.db.events.meta.policy.anti_idol_trigger` | bool | `service/chat_api.policy` stage (`service/chat_api.py:214-349`). | House policy strip, analytics. | Always boolean for downstream filter queries. |

> **Versioning tip:** embed `meta_schema_version` when adding new keys so readers can branch without breaking older events. Default is `1` today.

## Continuum Runtime DB
- `memory/continuum.db` path lives under repo (`memory/continuum_db.py:16-41`). `append_event`/`append_naura_snapshot` serialize JSON with `json.dumps` (SQLite TEXT); when porting to Postgres, map to JSONB columns but keep same shape (`memory/continuum_db.py:41-80`).
- House aggregator tails events **after SSE `done`** so conversation metrics/states fully reflect the final assistant response (`service/house.py:184-275`). If tail is empty, it backfills from legacy JSONL to avoid blank dashboards.

## Alembic Revisions 0001–0016
| Rev | Change (with guards) | Why |
| - | - | - |
| `0001_init_schema` (`apps/api/alembic/versions/0001_init_schema.py:12-61`) | Created `chat`, `message`, `fileasset`, `setting`. No guards because first run. | Base schema. |
| `0012_iter12_message_fork` (`apps/api/alembic/versions/0012_iter12_message_fork.py:1-55`) | Added `messages.parent_id/status/metadata` plus indexes only if missing (`_column_exists`). Added `chat.system_prompt` and created `prompts` table when absent. | Enabled forks + prompt library without breaking existing SQLite DBs. |
| `0013_iter12_regen_stream` (`apps/api/alembic/versions/0013_iter12_regen_stream.py:1-65`) | Added regen columns and multi-column indexes only if absent (`_column_exists` + inspector). Unique `(chat,request_id)` created with partial index guard. | Safe regen/cancel/dedupe features. |
| `0014_prompts_text_column` (`apps/api/alembic/versions/0014_prompts_text_column.py:1-45`) | Renamed `body→text`, cast `tags` to JSON, and creates title index only once. | Aligns schema with API contract. |
| `0015_continuum_tables` (`apps/api/alembic/versions/0015_continuum_tables.py:1-109`) | Created continuum tables with indexes; JSON type helper picks JSONB on Postgres. | Introduced House persistence with cross-dialect support. |
| `0016_seed_facets` (`apps/api/alembic/versions/0016_seed_facets.py:6-38`) | Inserts default rows using `INSERT OR IGNORE` (SQLite) / `ON CONFLICT DO NOTHING` (Postgres). | Deterministic seed of core facets. |

## Backfill Guidance
- **Chats/Messages**: Source existing SQLite `chats`/`messages`. Export JSON (via `/api/chats/{id}/export`) and import into Postgres preserving UUIDs; run a script to rebuild `messages_fts` once data lands. Order: `chats` first, `messages` second, then rebuild FTS + regen indexes.
- **Files/Chunks**: Recompute `file_chunks` after files copy (rerun `apps/api/app/services/files.py:90-154` for each stored file) to avoid stale offsets; dedupe by `sha256` to prevent duplicates.
- **Continuum**: Tail `memory/continuum.db` events and insert into Postgres `dialogue_event` before snapshots so chronology intact. Use `conversation_id = chat_id` mapping to avoid misaligned joins.
- **Prompts/Settings**: Snapshot current tables to JSON and reinsert; both are small enough for `INSERT ... ON CONFLICT DO UPDATE` scripts.

## Operational Notes
- Default SQLite path: `settings.database_url` (env `DATABASE_URL` or `SQLITE_DB`) resolves to `apps/storage/nomis_web.db` (старый `storage/nomis_web.db` допустим как архив/backup); `apps/api/app/core/db.py:13-26` показывает резолв и PRAGMA. Держите файл на ext4/WSL Linux FS, а не на `/mnt/c`.
- Continuum event DB lives at `memory/continuum.db`; ensure the repo has write permission. `memory/store.MEMORY_ROOT` also keeps JSONL logs (`memory/store.py:40-320`).
- Environment knobs: `SQLITE_TIMEOUT`, `READINESS_MODE`, `NOMIS_WEB_MAX_UPLOAD_MB`, etc., propagate via `/etc/nomis.env` and `apps/api/app/core/config.py`.

## Writers & Readers Summary
- **Chats/Messages**: <br> • User POST writes both rows **before** LLM call, ensuring request IDs exist for SSE replay (`apps/api/app/routers/messages.py:260-349`). <br> • Assistant text + metadata stored **right before** sending SSE `done` so the database always reflects the message shown to the client (`apps/api/app/services/llm.py:435-466`). <br> • Regen marks prior assistant row `superseded` and inserts a pending row **before** the regen SSE begins (`apps/api/app/services/messages.py:110-212`).
- **Files/RAG**: <br> • Upload commits metadata and writes disk file atomically (`apps/api/app/services/files.py:90-154`). <br> • Chunk ingestion runs lazily when users request retrieval, so `file_chunks` may lag until `/api/tools/files.read` or `/api/chats/{id}/retrieve` runs.
- **Prompts/Settings**: <br> • Prompt changes commit synchronously after validation; `updated_at` uses UTC ISO strings to keep deterministic ordering (`apps/api/app/services/prompts.py:12-82`). <br> • Settings updates are idempotent `REPLACE INTO` statements per key (`apps/api/app/routers/settings.py:22-35`).
- **Continuum**: <br> • `safe_add_dialogue_event` is called twice per turn (after user commit, after assistant SSE `done`) so House tails see both sides of a message. <br> • `memory_store.append_continuum_event` records additional Naura/policy/system events triggered mid-stream (`service/chat_api.py:214-349`, `service/conversation_engine.py:279-715`). <br> • House snapshot rebuild occurs on request: `/api/nomis/house` pulls the latest rows and may insert `state_snapshot` if run as part of health checks (`service/house.py:184-312`).

## Mermaid Reference
```mermaid
erDiagram
    chats ||--o{ messages : has
    chats ||--o{ files : stores
    messages ||--o{ messages : replies
    messages ||--o| dialogue_event : "conversation_id = chat_id"
    dialogue_event ||--o| state_snapshot : feeds
    files ||--o{ file_chunks : chunks
```

```mermaid
sequenceDiagram
    participant UI
    participant API as /api/chats/{id}/messages
    participant DB as SQLite
    participant LLM as llm.stream_response
    participant CONT as continuum_db
    UI->>API: POST MessageCreate (stream)
    API->>DB: insert user + pending assistant (status=pending)
    API->>CONT: safe_add_dialogue_event (speaker=human)
    API->>LLM: stream_response
    loop SSE
        LLM-->>UI: start / chunk events
        LLM->>DB: _set_status("streaming")
    end
    LLM->>DB: _save_assistant(..., status='ok')
    LLM->>CONT: safe_add_dialogue_event (speaker=assistant)
    LLM-->>UI: done
```
