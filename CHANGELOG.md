# Changelog

## v0.1.2 · unreleased

### Added
- `/api/tools/browse` with https allowlist, response caching, metrics/logging, and socketless coverage.

## v0.1.1 · 2025-##-##

### Added
- Prompt panel CRUD: Alembic migration, Pydantic schemas, service layer with search, FastAPI router, and socketless tests.
- Message regen/cancel service helpers with idempotent flows, attachment/param snapshots, and new unit coverage.
- README doctest for sync JSON smoke plus `docs-check` GitHub job running `xdoctest`.

### Changed
- Prompts now store `text` + JSON tags with a title index; API payloads renamed (`text`/`PromptOut`).
- Regen endpoint delegates to the new service, ensuring supersede links, request_id reuse, and consistent SSE metadata; cancel path shared as well.

### Fixed
- Cancel requests now share a single validation path, guaranteeing `status='cancelled'` before signaling the LLM stub.

## v0.1.0 · 2025-##-##

### Added
- RAG pipeline (file chunk storage, `/retrieve`, context injection, UI citations and artifacts).
- Security hardening: upload limits, MIME guards, CORS, rate limits, security headers, rotating logs.
- Dockerized stack (api + web), `.env.docker`, reverse-proxy-ready SSE, `make docker-*` helpers.
- CI/CD workflows: lint/tests, Playwright smoke, docker build, compose smoke, release publishing.

### Fixed
- Readiness endpoints: light/strict modes, fast SQLite/FS checks, health tooling.
- LLM bootstrap scripts with safer defaults and portable env sync.

### Notes
- Tagged release aligns with Iterations 7–10 (RAG MVP, orchestration, security, pipelines).
