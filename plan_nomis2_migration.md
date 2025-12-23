# Nomis 2.0 Migration Plan

## 1. Objective
Transform Nomis from a synchronous chat surface into an asynchronous cognitive organism with live memory, streaming generation, and Naura/Continuum 2.0 introspection.

## 2. Target Structure
```
nomis_project/
├─ apps/api/app/routers/
│   ├─ messages.py
│   ├─ chats.py
│   └─ house.py
├─ service/
│   ├─ conversation_engine.py
│   ├─ llm.py
│   ├─ event_bus.py          # new
│   ├─ memory_daemon.py      # new
│   └─ house.py
├─ memory/
│   ├─ continuum_v0_1.py
│   └─ continuum_db.py       # new Continuum 2.0
├─ llm_engine/
│   ├─ runner.py
│   ├─ http_backend.py
│   ├─ local_llama_backend.py
│   └─ stub_backend.py
└─ plan_nomis2_migration.md
```

## 3. New Subsystems
### 3.1 Event Bus (`service/event_bus.py`)
- Central async dispatcher to remove direct `append_v0_1_event()` usage.
- API:
  ```python
  import asyncio
  from typing import Any, AsyncIterator, Dict

  _event_queue: asyncio.Queue = asyncio.Queue()

  async def publish(event: Dict[str, Any]) -> None:
      await _event_queue.put(event)

  async def consume() -> AsyncIterator[Dict[str, Any]]:
      while True:
          event = await _event_queue.get()
          yield event
  ```
- Integrations:
  - `apps/api/app/routers/messages.py` and `service/conversation_engine.py` publish events instead of writing to the JSONL log directly.
  - Memory daemon consumes and persists via Continuum DB.

### 3.2 Continuum DB (`memory/continuum_db.py`)
- Replace JSONL with SQLite (Continuum 2.0).
- Base implementation:
  ```python
  import json
  import sqlite3
  from pathlib import Path

  DB_PATH = Path("memory/continuum.db")

  def init_db():
      conn = sqlite3.connect(DB_PATH)
      conn.execute(
          """
          CREATE TABLE IF NOT EXISTS events (
              id TEXT PRIMARY KEY,
              ts TEXT,
              event TEXT,
              session_id TEXT,
              corr_id TEXT,
              data TEXT,
              meta TEXT,
              parent_id TEXT
          )
          """
      )
      conn.commit()
      conn.close()

  def append_event(ev: dict):
      conn = sqlite3.connect(DB_PATH)
      conn.execute(
          "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
          (
              ev["id"],
              ev["ts"],
              ev["event"],
              ev["session_id"],
              ev["corr_id"],
              json.dumps(ev["data"]),
              json.dumps(ev["meta"]),
              ev.get("parent_id"),
          ),
      )
      conn.commit()
      conn.close()
  ```
- Add `naura_snapshots` table for future phases.
- Wire `init_db()` into bootstrap scripts and migrate existing JSONL via `tools/convert_continuum_jsonl_to_db.py`.

### 3.3 Memory Daemon (`service/memory_daemon.py`)
- Background worker consuming the EventBus and persisting to Continuum DB.
  ```python
  import asyncio
  from service import event_bus
  from memory import continuum_db

  async def run_daemon():
      continuum_db.init_db()
      async for ev in event_bus.consume():
          continuum_db.append_event(ev)

  if __name__ == "__main__":
      asyncio.run(run_daemon())
  ```
- Launch through `bin/memory-up` / `make memory`.

### 3.4 Async LLM Layer (`service/llm.py`)
- Provide `async_generate()` passthrough to `llm_engine.runner.async_generate`.
- Standardize streaming responses and SSE heartbeat support.

## 4. Updates to Existing Modules
- `apps/api/app/routers/messages.py`: switch to EventBus publishing, async DB calls if necessary, and call `llm.async_generate()` for streaming outputs.
- `service/conversation_engine.py`: consume EventBus events for Naura/House processing and remove direct runner usage.
- `service/house.py`: add `HouseAggregator.rebuild_from_db(tail_n=200)` using Continuum DB instead of file tails.
- `llm_engine/runner.py`: ensure `async_generate()` returns an async iterator when streaming and emits optional heartbeat chunks.

## 5. SSE & Frontend
- Ensure server streams include periodic `event: ping` heartbeats.
- Update frontend SSE client to reconnect gracefully.

## 6. Testing & Migration
1. Implement EventBus, Continuum DB, Memory Daemon scaffolding.
2. Swap API/service modules to publish events and use async LLM calls.
3. Convert existing Continuum JSONL into the DB (converter tool).
4. Validate with `make up`, `curl /api/health/live`, and SSE smoke tests.
5. Add `/api/nomis/naura/state` backed by Continuum DB snapshots.

## 7. Final Goals
- Fully async subsystem orchestration.
- Continuum 2.0 with indexed storage and Naura snapshots.
- Reliable streaming responses with heartbeats.
- Central event-driven memory capture.
- Modular LLM backends with easy switching.
- Ability to replay cognitive traces from the DB.

## 8. Implementation Notes (Dec 21, 2025)
- Event bus, Continuum DB, and the memory daemon are implemented (`service/event_bus.py`, `memory/continuum_db.py`, `service/memory_daemon.py`). The daemon now auto-starts via `bin/nomis-up` and persists events to `memory/continuum.db`.
- `service/conversation_engine.py` and `apps/api/app/routers/messages.py` publish events through the bus; streaming responses rely on `llm.async_generate` with SSE heartbeats.
- `service/house.py` rebuilds snapshots from Continuum DB (with a legacy JSON fallback) and exposes `rebuild_from_db()` for external consumers.
- `llm_engine/runner.async_generate` returns an async iterator backed by a background thread, so blocking backends can stream safely inside the event loop.
- Next: port remaining modules to the bus, add the JSONL→DB converter, expose Naura APIs, and extend frontend visualizations per this plan.
