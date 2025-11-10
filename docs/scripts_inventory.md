# Scripts Inventory

> Поддерживается `arch_guard`: изменения в `scripts/`, `bin/` и `cli/` должны сопровождаться
> обновлением этой таблицы. Запускай `python -m tools.architecture_guard` перед PR.

| Script | Category | Status | Notes |
| --- | --- | --- | --- |
| scripts/env.sh | core runtime | active | Centralised config loader (LLM URL/host/port, logs, venv). |
| scripts/run_llama_http.sh | core runtime | active | Starts `llama-server` using values from `config/service_config.yaml`; waits for `/v1/models`. |
| scripts/nomis_up.sh | core runtime | active | Stops old processes, launches llama-server + `uvicorn interfaces.nomis_service:app`, waits for `/core/status`. |
| scripts/nomis_stop.sh | core runtime | active | Gracefully kills llama-server/uvicorn using config ports. |
| scripts/kill_nomis.sh | core runtime | active | Kills anything bound to Nomis web port; sourced by other helpers. |
| scripts/nomisctl | core runtime | active | Systemd helper: init venv, install unit, start/stop/status/logs. |
| scripts/arch-snapshot.sh | ops tooling | active | Creates a tar.gz snapshot of architecture-critical directories into `snapshots/`. |
| scripts/ecosystem-smoke.sh | ops tooling | active | Full restart + HTTP probes + targeted pytest smoke for Nomis/Ark. |
| scripts/doctor.sh | diagnostics | active | Quick health check for LLM and Nomis using config endpoints. |
| scripts/nomis_doctor.sh | diagnostics | active | Deep doctor (ports, LLM routes, SSE, context). |
| scripts/smoke_sse.sh | diagnostics | active | Minimal smoke (health → process → SSE) against running Nomis. |
| scripts/nomis_logs.sh | diagnostics | active | Tails `llama_cpp.server.log` and `nomis-web.log`. |
| scripts/nomis_logwatch.sh | diagnostics | active | Continuous log tail helper. |
| scripts/nomis_smoke.py | diagnostics | auxiliary | Python smoke to exercise API; useful for local loops. |
| scripts/nomis_ask.py | diagnostics | auxiliary | CLI to send a single `/process` request. |
| scripts/check_nomis_system.sh | diagnostics | auxiliary | Bash wrapper over `check_nomis_system.py`; kept for historic CI runs. |
| scripts/check_nomis_system.py | diagnostics | auxiliary | Python system check (ports, endpoints) — overlaps with doctor. |
| scripts/test_system.sh | diagnostics | auxiliary | Legacy integration smoke; consider replacing with pytest or doctor. |
| scripts/watchdog.py | monitoring | auxiliary | Simple file watcher for Nomis logs/process. |
| scripts/watchdog_faiss.py | monitoring | auxiliary | Monitors FAISS index presence; optional. |
| scripts/watchdog_systemd.py | monitoring | auxiliary | Systemd-friendly watchdog wrapper. |
| scripts/build_llama.sh | model tooling | active | Builds `llama.cpp` binaries; ensure prerequisites installed. |
| scripts/use_model.sh | model tooling | active | Symlink helper for selecting active model file. |
| scripts/run_deepseek.sh | model tooling | optional | Launches Deepseek variant (uses `llama_cpp.server`). |
| scripts/run_ark.py | demos | optional | Ark demo runner; not part of core flow. |
| scripts/ark_demo.py | demos | optional | Legacy demo — keep for reference. |
| scripts/bootstrap_nomis_scaffold.sh | bootstrap | auxiliary | Scaffold directories and basic files. |
| scripts/install_nomis_deps.sh | bootstrap | auxiliary | Installs Python deps using pip. |
| scripts/init_operations.sh | bootstrap | auxiliary | Seeds `OPERATIONS.md` and related assets. |
| scripts/build_faiss.py | data tooling | auxiliary | Creates FAISS index from `storage/entries.jsonl`. |
| scripts/build_faiss_index.py | data tooling | auxiliary | Older FAISS builder; use new script where possible. |
| scripts/summarize_continuum.py | data tooling | auxiliary | Summarises svitok content; manual maintenance task. |
| scripts/backfill_entries_session_id.py | data tooling | auxiliary | Backfills missing session IDs in storage. |
| scripts/backup_db.sh | data tooling | auxiliary | SQLite/JSONL backup helper. |
| scripts/e2e_test.sh | testing | auxiliary | End-to-end smoke (deprecated by pytest + doctor). |
| scripts/smoke_sessions.sh | testing | auxiliary | Exercises session handling via API. |
| scripts/smoke_sessions_api.sh | testing | auxiliary | Same as above, explicit API focus. |
| scripts/smoke_search_sid.sh | testing | auxiliary | Quick search-by-session smoke. |
| scripts/smoke_sse_sid.sh | testing | auxiliary | SSE smoke with session id. |
| scripts/move_include_router_to_end.py | legacy hotfix | archived | One-off patch (router order); keep for history only. |
| scripts/harden_process_routes.py | legacy hotfix | archived | Autopatch for old adapter webhook; not needed for current stack. |
| scripts/fix_*.py (multiple) | legacy hotfix | archived | One-time repair scripts for previous migrations. |
| scripts/patch_*.py (multiple) | legacy hotfix | archived | Historical autopatches (memory routes, scheduler, SSE); do not rerun. |
| scripts/force_*.py (multiple) | legacy hotfix | archived | Emergency toggles for old heavy-path behaviour; no longer required. |
| scripts/retarget_ask_scripts.sh | legacy hotfix | archived | Rewrites old ask scripts; keep for reference. |
| scripts/enable_streaming_sse.py | legacy hotfix | archived | Old patcher for SSE sanitiser. |
| scripts/insert_llm_helpers.py | legacy hotfix | archived | Adds helper imports; superseded by current code. |
| scripts/fix_nomis_missing.sh | legacy hotfix | archived | Restored missing files in older installs; no action now. |
| scripts/repair_header_order.py | legacy hotfix | archived | Formatting clean-up for old routers. |
| scripts/repair_heavy_indent.py | legacy hotfix | archived | Formatting fix for heavy path patch. |
| scripts/force_enable_heavy_stream.py | legacy hotfix | archived | Obsolete streaming toggle. |
| scripts/force_heavy_routing_patch.py | legacy hotfix | archived | Old routing override. |
| scripts/fix_adapter_webhook_full.py | legacy hotfix | archived | Adapter webhook hotfix (no longer needed). |
| scripts/fix_core_status_500.py | legacy hotfix | archived | Old `/core/status` fix; superseded. |
| scripts/fix_fastapi_import_and_order.py | legacy hotfix | archived | FastAPI import order patch. |
| scripts/fix_health_router.py | legacy hotfix | archived | Historical `/memory/health` fix. |
| scripts/fix_memory_routes.py | legacy hotfix | archived | Legacy memory-route patch. |
| scripts/patch_add_* (multiple) | legacy hotfix | archived | Adds routers/streams to old builds. |
| scripts/patch_models_health.py | legacy hotfix | archived | Historical models health patch. |
| scripts/patch_scheduler_* (multiple) | legacy hotfix | archived | Scheduler defaults for past versions. |
| scripts/patch_sse_* (multiple) | legacy hotfix | archived | SSE adjustments before refactor. |
| scripts/patch_thresholds_loader.py | legacy hotfix | archived | Threshold loader patch. |
| scripts/patch_web_add_sse_whoami.py | legacy hotfix | archived | Added missing route previously; no longer needed. |
