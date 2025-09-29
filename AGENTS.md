# Repository Guidelines

This guide summarizes contributor expectations across build, testing, style, and delivery.

## Project Structure & Module Organization
- `core/` drives agent orchestration, reflection loops, and memory brokers; treat it as truth source for runtime flows.
- `interfaces/`, `services/`, `infra/` expose transports, adapters, and host-specific glue.
- Durable state lives under `memory/`, with supporting governance assets in `chronicles/` and `observability/`.
- End-user experience splits across `cli/nomisctl/`, `ui/`, and `translation_engine/src/`; mirror updates in `tests/` suites (`tests/unit`, `tests/integration`, `tests/e2e`, `tests/fixtures`).

## Build, Test & Development Commands
- Run `./bootstrap.sh` once per workstation to verify prerequisites and scaffold required directories.
- Use `python3 bin/nomisctl start|stop|status` to manage the local stack lifecycle during development.
- Build llama artifacts via `./scripts/build_llama.sh` and keep outputs inside `models/`.
- Prefer iterative testing with `pytest -q` or target suites like `pytest tests/unit/test_memory.py`.

## Coding Style & Naming Conventions
- Follow PEP 8: 4-space indent, `snake_case`, explicit relative imports for siblings (see `core/response_scheduler.py`).
- Annotate orchestrator, memory, and service boundaries with type hints; keep docstrings brief and task focused.
- Shell scripts stay POSIX-compliant with lowercase function names and hyphenated filenames; avoid Bash-only extensions.

## Testing Guidelines
- Smoke tests: `pytest -q`; extend coverage with integration flows before cross-cutting merges.
- Guard hardware or model-dependent paths using `@pytest.mark.skipif`.
- Add regression fixtures when touching `chronicles/` or updating memory schemas; stage reusable payloads in `tests/fixtures`.

## Commit & Pull Request Guidelines
- Use short-prefix commit subjects under 72 characters (e.g., `tune thresholds: adjust retry backoff`).
- Capture rationale and validation commands in commit bodies; reference `pytest` or `python3 bin/nomisctl status` when relevant.
- PRs should state problem, approach, and attach CLI/UI transcripts; tag maintainers for impacted domains (memory, interfaces, translation).
- Confirm key commands before requesting review to keep the main branch deployable.

## Security & Configuration Tips
- Store secrets under `security/` with the keyring loader; never commit plaintext credentials.
- Add new dependencies or environment variables to `check_env.sh` and mirror defaults in `config/` templates.
- Keep environment-specific configuration synced before deployment to avoid drift across stacks.
