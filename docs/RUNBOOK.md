# Nomis Runtime Runbook

## Canonical Control Loop
All runtime work happens from `/root/nomis_project`. The only supported cycle is

```bash
make down && make up && make status
```

`make down` clears managed pidfiles in `.run/`, `make up` chains `env-sync → nomis-up` (venv check, port sanity, readiness probes), and `make status` reports the final managed/external matrix. Repeat the loop as often as needed; if any step fails, fix the underlying issue instead of bypassing it.

## Managed vs External Matrix
| Service | Bind | Managed default | External allowed | Notes |
| --- | --- | --- | --- | --- |
| LLM | `127.0.0.1:8010` | `.run/llm.pid` managed by `bin/llm-up` | ✅ (document in mission log) | `make up` verifies `/v1/models`; `make down` only kills externals when `NOMIS_ADOPT_EXTERNAL=1`.
| API | `0.0.0.0:8081` | Required | ⛔ | Any unknown listener fails `make up`. Use `NOMIS_ADOPT_EXTERNAL=1 make down` (or `pkill uvicorn`) before retrying.
| WEB | `0.0.0.0:3000` | Required | ⛔ | Next.js dev server must be managed to keep SSE bridge deterministic.

Set `NOMIS_ADOPT_EXTERNAL=1` only when you intentionally want `make down` to terminate foreign listeners that match safe regexes (uvicorn/next/llama_cpp). Otherwise externals are left running but surfaced in `make status`.

## External LLM Policy
LLM slots may be provided by systemd/WSL/remote hosts as long as they bind `127.0.0.1:8010`. `make up` will mark such listeners as `RUNNING (external)` and skip launching `bin/llm-up`; `make status` shows their PID(s) so ownership is explicit. `make down` leaves them untouched when `NOMIS_ADOPT_EXTERNAL=0` and only attempts to kill/adopt them when `NOMIS_ADOPT_EXTERNAL=1` (failing with exit code `1` if the port stays busy). API and WEB are never allowed to run external—any foreign listeners must be removed before `make up` can continue.

## Python & Path Discipline
All automation calls `/root/nomis_project/.venv/bin/python3`; scripts abort if the repo lives under `/mnt/c` or if Conda `(base)/(dml-env)` bleeds into the environment. Activate via `source .venv/bin/activate` before running tests or tooling, and keep `PYTHONPATH`/`NOMIS_DIR` free of Windows paths.

## Readiness Expectations
`nomis-up` enforces:
- LLM ready: `curl -fsS http://127.0.0.1:8010/v1/models`
- API ready: `curl --noproxy "*" -fsS http://127.0.0.1:8081/api/health/live`
- WEB ready: `curl -I http://127.0.0.1:3000`

Failures stop the script; fix config, rerun `make down && make up`. Logs live in `.run/llm.log`, `.run/api.log`, `.run/web.log` and are referenced by `make status`.

## Diagnostics & Cleanup
- `make status` prints `RUNNING (managed/external/stopped)` plus pid, bind, health code, and log path for each service. It also reminds you to hit `powershell.exe -Command "curl.exe http://wsl.localhost:8081/api/health/live"` from Windows.
- `bin/runbook-check.sh` (wrapper over `bin/nomis-doctor`) checks canonical paths, `.venv`, ports, LLM/API/WEB health (including `wsl.localhost`), and warns about `/mnt/c` pollution.
- To reclaim lingering externals, run `NOMIS_ADOPT_EXTERNAL=1 make down`, then `make up`.

## Known Footguns
- SSE cold-starts: tune `NOMIS_UPSTREAM_TTFB_SECONDS` (default 60s) and `NOMIS_UPSTREAM_TIMEOUT_SECONDS` (default 180s) in `/etc/nomis.env` if upstream LLMs are slow. Acceptance test:
  ```bash
  curl -N -H 'Accept: text/event-stream' \
    "http://127.0.0.1:8081/api/chats/<id>/messages?sync=0" \
    -H 'Content-Type: application/json' \
    -d '{"content":"скажи одно слово"}' | head -n 30
  ```
  Should stream tokens without `upstream_ttfb_timeout`.
- WSL routing: the API must bind `0.0.0.0:8081`; verify locally and from Windows (`wsl.localhost`) whenever networking changes.
