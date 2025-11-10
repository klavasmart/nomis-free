# Nomis — Quick Setup Checklist

1. **Bootstrap the workspace**
   ```bash
   ./bootstrap.sh
   ```
   Checks prerequisites, creates required folders, and syncs config templates.

2. **Build llama.cpp binaries** (once per workstation)
   ```bash
   ./scripts/build_llama.sh
   ```
   Place active models under `models/active/` (e.g., `models/active/current.gguf` as `nomis`, `models/active/coder.gguf` as `coder`).

3. **Pre-compile web/shim adapters**
   ```bash
   python3 -m compileall -q interfaces/shim.py interfaces/nomis_service.py
   ```

4. **Start the local stack**
   ```bash
   python3 bin/nomisctl start
   ```
   Manages `nomis-web` (FastAPI on `127.0.0.1:8090`) and supporting services.

5. **Smoke validation**
   ```bash
   systemctl restart nomis.service
   for i in {1..40}; do ss -ltn | grep -q ':8090 ' && break; sleep 0.2; done
   curl -sS http://127.0.0.1:8090/models/health | jq .
   curl -sS -X POST http://127.0.0.1:8090/process -H 'content-type: application/json' -d '{"text":"ping"}' | jq .
   python3 -m pytest -q
   ```
   See `docs/ARCHITECTURE.md` (Runbook) for the full extended checklist: idempotent `/process`, SSE stream, memory searches, and targeted pytest suites.

6. **Optional virtualenvs**
   - `python3 -m venv agent/venv && agent/venv/bin/pip install -r requirements.txt`
   - `python3 -m venv memory_engine/venv && memory_engine/venv/bin/pip install -r requirements.txt`
   Adjust according to your workflow (voice, jan, etc.).

7. **Migrate CodeMemory when schema changes**
   ```bash
   ./scripts/migrate_code_memory.sh
   ```
   Uses `tools/migrate_codememory.py` and `scripts/sql/001_codememory_fts5.sql` to keep `memory/code_retrieval.sqlite` in sync.

Production-style autostart lives in `services/supervisord_nomis.conf`. For architecture details and troubleshooting steps consult `docs/ARCHITECTURE.md` and `AGENTS.md`.
