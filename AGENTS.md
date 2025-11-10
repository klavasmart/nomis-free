# Repository Guidelines

## Project Structure & Module Organization
Core cognition lives in `core/` (brain, memory, nervous_system, evolution) with orchestrators in `llm_engine/runner.py`. Agent personas, presets, and histories sit in `agents/` and `memory/*.jsonl`, while shared abstractions live under `memory/`. Interfaces extend through `interfaces/` and `service/`, launchers reside in `boot/` plus the `run_*.sh` scripts, and telemetry rolls into `logs/`. Documentation is centralized in `docs/` and `OPERATIONS.md`; regression assets live in `tests/` and `legacy_tests/`.

## Build, Test, and Development Commands
Use `./run_local.sh` for a full-stack loop on `http://127.0.0.1:8090`. `scripts/run_web.sh` hosts the bridge UI only, ideal when iterating on interface flows. `python3 run_nomis.py` opens the diagnostic REPL for step-by-step cognition inspection. Rebuild memory embeddings with `make memory-api && python3 core/memory.py --reindex`. Run `python3 -m pytest -q` and `ruff check .` before sending code for review.

## Coding Style & Naming Conventions
Target Python 3.11 with four-space indentation, ≤100-character lines, and ASCII unless a file already mandates extended characters. Follow `snake_case` for modules and functions, `PascalCase` for classes, and `UPPER_SNAKE` for constants. Imports are auto-sorted per `pyproject.toml`. Keep comments high-level (why over how) and prefer descriptive names over in-line clarifications.

## Testing Guidelines
Pytest auto-discovers `tests/test_*.py`; mirror every new behavior with deterministic fixtures and minimal mocks. Prefer focused runs like `python3 -m pytest tests/test_brain.py::test_reflective_cycle` while iterating, then finish with the quiet suite. Tag expensive scenarios with `@pytest.mark.contract`, `observability`, or `slow`, and keep the perception→integration→expression→reflection→memory→evolution loop covered. Add regression tests whenever cognition or memory schemas shift.

## Commit & Pull Request Guidelines
Format commits as `scope: imperative change` (example: `memory: tighten write lock`) and list each verification command you ran. Pull requests must cite linked issues or tasks, detail risks to memory integrity, HTTP contracts, and evolution stability, and mention manual steps or migrations. Attach CLI snapshots or screenshots if workflows change, and reference playbooks where relevant.

## Security & Operational Tips
Never commit `.env`, raw `memory/` artifacts, or sensitive `logs/`. Only expose services externally when `NOMIS_HOST=0.0.0.0` is paired with safeguards from `OPERATIONS.md`. Route experiments through `core/evolution.py`, append mutations to `memory/lineage.jsonl`, and run `boot/health.py` before promoting changes beyond local.
