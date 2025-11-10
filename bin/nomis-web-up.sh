exit 0  # disabled by Nomis (temp)
#!/usr/bin/env bash
set -Eeuo pipefail
export NOMIS_PORT="${NOMIS_PORT:-8090}"
mkdir -p logs run
exec flock -n run/nomis-web.lock \
  python3 -m uvicorn interfaces.nomis_service:app \
    --host 127.0.0.1 --port "$NOMIS_PORT" --log-level info \
    >> logs/nomis_web.out.log 2>> logs/nomis_web.err.log
