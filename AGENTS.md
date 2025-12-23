# Repository Guidelines

## Project Structure & Module Organization
Runtime orchestration lives in `core/`, backed by `memory/` for vector abstractions and `llm_engine/` for backend adapters. Public entry points sit in `apps/api` (FastAPI) and `apps/web` (Next.js chat). Shared contracts and launch scripts reside in `service/`, `interfaces/`, `bin/`, and `boot/`. Architecture notes live under `docs/`, deterministic suites under `tests/`, historical cases under `legacy_tests/`, and long-lived data under `storage/` with operational logs in `logs/`.

## Build, Test, and Development Commands
Run `sudo ./bin/env-sync` whenever secrets or `.env` updates occur so `/etc/nomis.env` mirrors the repo. `make up` launches llama.cpp (if configured), the API, and the web UI; `make down` tears everything down cleanly. Use `make logs` to tail `logs/llm.log`, `logs/api.log`, and `logs/web.log`. Before publishing, run `make health` to ping `/api/health/*` and `/v1/models`. For focused debugging, `python -m apps.api.main` isolates the API, and `npm run dev --prefix apps/web` runs the chat client.

## Coding Style & Naming Conventions
Target Python 3.11 with 4-space indents and 100-character lines. Ruff enforces the `F/E/I/UP` rule set; run `ruff check .` or `make lint` before commits. Modules stay lowercase with underscores (`memory/store.py`), public classes use PascalCase, async entry points end with `_async`, and CLI helpers under `bin/` remain hyphenated (e.g., `llm-up`). Keep docstrings concise and imports explicit at the module boundary.

## Testing Guidelines
PyTest is canonical: `python -m pytest tests -q` matches repo defaults (`--maxfail=1 --timeout=5`). Suites mirror architecture (`tests/core/test_scheduler.py`) and colocate doubles with their consumers. Add regression cases for blank memory snapshots, stalled SSE streams, and malformed Subject Adapter payloads. Prefer deterministic fixtures over live llama endpoints to avoid flaky CI.

## Commit & Pull Request Guidelines
Follow `<scope>: <imperative summary>` with prefixes such as `feat:` or `meta:` and keep subjects under ~60 characters. PRs must call out affected services, include test evidence (`pytest`, `make health`), describe rollout considerations, and link issues or chronicles for traceability. Attach UI screenshots for `apps/web` changes and document env or ops runbook updates alongside the patch.

## Security & Configuration Tips
Treat `/etc/nomis.env` as the source of truth—never version it. Keep upload limits, CORS, and rate caps in sync with `apps/api/app/config.py` when adjusting clients. Avoid logging secrets, rotate keys before sharing logs, and rerun `bin/env-sync` whenever credentials change.
