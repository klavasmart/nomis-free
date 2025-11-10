# Nomis Architecture & Runtime Overview

## Purpose
Nomis is a local cognitive agent with live memory and a chat interface. It combines a FastAPI backend, persistent conversation memory, RAG-style context retrieval, a streaming UI, and an LLM (Mythomax via `llama-server`).

## Core layout
- `core/`
  - `architect_grain.py`: loads service/model configs.
  - `orchestrator.py`: main loop (logs user/assistant, decides fast vs heavy, composes prompts, streams responses, records memory).
  - `model_adapter.py`: HTTP client. Tries OpenAI-compatible routes (`/v1/chat/completions`, `/v1/completions`) then falls back to `llama-server /completion` (ChatML). Supports streaming.
  - `memory_maintainer.py`: durable memory (JSONL + SQLite FTS + idempotency + sessions).
  - `memory_proxy.py`: short-term buffer, macro summaries, svitok helpers, context gathering.
  - `deepecho.py`, `response_scheduler.py`, `reflection.py`: persona prompts, routing, output cleanup.
- `interfaces/nomis_service.py`: FastAPI app (chat APIs, memory APIs, `/memory/upload`, `/web` static, `/favicon`).
- `web/chat.html`: SPA UI (sessions sidebar, streaming log, status bar, file uploader).
- `scripts/`: utilities (`run_llama_http.sh`, `smoke_sse.sh`, `kill_nomis.sh`, etc.).

## Runtime flow
1. UI or API calls `/process` or `/process/sse`.
2. Orchestrator writes user turn, decides route (`fast` ☞ quick replies or fallback to memory; heavy → LLM).
3. Memory proxy gathers short-term/macro/RAG hits; persona builds system prompt.
4. Model adapter hits LLM endpoint (Mythomax via `llama-server`).
5. Result cleaned, saved, optionally streamed to UI. Metadata stores `session_id`, `context_used`, `request_id` (idempotency).

## Memory
- `storage/entries.jsonl`: chronological record.
- `memory/retrieval.sqlite`: FTS5 index + idempotency + sessions table.
- `memory/short_term.json`, `macro_summaries.json`: short-term buffer and macro summaries.
- `continuum/<files>`: svitki; uploads go here via `/memory/upload` and get indexed automatically.

## LLM
- Configured via `config/service_config.yaml` (`llm_url`, `model_name`).
- Local Mythomax served by `llama-server` on `http://127.0.0.1:8010`.
- Fallback logic ensures responses even if `/v1` fails (uses `/completion`).

## UI
- Streaming SSE updates, route indicator, context stats.
- File uploads (adds svitok + context). System message confirms.
- `New Conversation` resets `sessionId`.

## Key commands
```
# Start LLM (Mythomax)
/root/llama.cpp/build/bin/llama-server \
  --model /root/models/mythomax-l2-13b.Q5_K_M.gguf \
  --port 8010 --host 127.0.0.1 \
  --threads $(nproc) --threads-batch $(nproc) \
  --chat-template chatml --no-webui --slots --timeout 600

# Start Nomis
python3 -m uvicorn interfaces.nomis_service:app \
  --host 127.0.0.1 --port 8090 --reload

# Stop previous Nomis
./scripts/kill_nomis.sh

# Smoke test (SSE)
./scripts/smoke_sse.sh http://127.0.0.1:8090 "привет"
```

## Notes for new Codex sessions
- Heavy path uses live Mythomax (make sure model is running before hitting `/process`).
- File uploads enrich memory (`/memory/upload`).
- Persona (`core/persona.yaml`) defines Nomis behaviour; short-term and macro memories keep conversations coherent.
- UI served from `/web/chat.html`; favicon handled via `/favicon.ico`.
