Base: http://127.0.0.1:8090
Health: OK
OpenAPI: yes; endpoints: 9
SSE: yes; Metrics: yes
SQLite: path=/root/nomis_project/memory/retrieval.sqlite tables=9 entries=121
FTS5: yes; bm25_in_schema: no
JSONL: path=/root/nomis_project/storage/entries.jsonl roles={} session_id=no
Configs: ENV={'LLM_URL': None, 'NOMIS_MODEL': None, 'NOMIS_PORT': None}
UI: js=['/root/nomis_project/web/assets/chat.js'] css=['/root/nomis_project/web/assets/chat.css'] uses_sse=yes
LLM: url=http://127.0.0.1:8010/v1 reachable=yes models=['nomis']
Notes:
 - entries.jsonl: нет session_id — определитесь с политикой сессий
