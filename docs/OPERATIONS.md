# Nomis Operations Runbook

## 0. Канон
- Один мозг общения — `service/conversation_engine.py`, CLI (`service/chat_api.py`) и HTTP (`apps/api/app/services/conversation_bridge.py`) только прокидывают каналы (`cli`, `http_sync`, `http_sse`).
- Контекст/RAG собирает субъект (`core/subject_adapter.py` + `core/brain.py` + `service/context_provider.py`), HTTP передаёт лишь сигналы (`attachments`, `retrieve_query`, `rag_mode`, `rag_limit`, `chunk_*`).
- Стрим псевдо: API ждёт ответ сознания и режет его на SSE чанки; прямой token-level стрим вне roadmap запрещён.
- Политики (`core/policy.py`) возвращают `PolicyDecision`, `conversation_engine` помечает ответы и Дом Номиса показывает `policySignals`.

## 1. Быстрый старт
1. `sudo ./bin/env-sync` — создаёт `/etc/nomis.env`, `.env` для API/Web/Docker и директории `logs/`, `storage/`.
2. `make up` — вызывает `bin/nomis-up` (env-sync → `bin/llm-up` при `MODE=proxy` → `bin/api-up` → `bin/web-up`). Всё крутится локально, PID/логи в `logs/`.
3. `make health` — `bin/test-health` (curl `/api/health/*`, `/api/metrics`, `/api/nomis/house`, `bin/test-naura`, SSE smoke). Любой FAIL =  non-zero exit.
4. `make house-health` — быстрый чек `/api/nomis/house` (climate, continuum, policySignals) без остальных тестов.
5. `make down` / `make logs` — останавливают PID/`tail -f` три лога. `ports_cleanup.sh` оставлен для редких случаев, но канонический путь — `make down`.

## Ритуал здоровья: `make health`

`make health` запускает `bin/test-health`, который последовательно дергает `/api/health/live`, `/api/health/ready`, `/api/health/upstream`, проверяет JSON `/api/nomis/house` и открывает реальный SSE-поток через `/api/chats/{id}/messages`. Любая ошибка или отсутствие chunk/finished в SSE приводит к немедленному завершению с кодом 1. Рекомендуется перед релизом или миграцией запускать `make health`, чтобы убедиться, что Nomis-Web и Дом Номиса живы.

```
make health
```

## 2. Git/CI таргеты
| Таргет | Что делает | Комментарий |
| ------ | ---------- | ----------- |
| `make deps` | `./bin/env-sync` | идемпотентный sync `.env` + проверка `NEXT_PUBLIC_NOMIS_API`. |
| `make up` | env-sync → llm-up → api-up → web-up | uvicorn в `.venv`, Next.js dev server, llama.cpp (MODE=proxy). |
| `make down` | `bin/nomis-down` | Читает PID-файлы, делает `pkill -f` fallback. |
| `make health` | `bin/test-health` | `/api/health/live|ready|upstream`, SSE, `/api/nomis/house`, `bin/test-naura`, `/api/metrics`. |
| `make house-health` | `./bin/test-health --house-only` | Проверяет JSON панели (`policySignals`, climate, continuum). |
| `make logs` | `bin/nomis-logs` | `tail -f logs/api.log logs/web.log logs/llm.log`. |
| `make test` | `pytest apps/api/tests` + `ruff` + `make test-house` | Канонический backend CI. |
| `make test-house` | Suite Науры/Subject Adapter/House | `tests/test_naura_*`, `tests/test_subject_adapter.py`, `tests/test_chat_session_lifecycle.py`, `apps/api/tests/test_nomis_house.py`. |
| `make itest[-quick]` | Интеграции FastAPI (`apps/api/tests/integration`) | quick версия — sync-сообщения. |
| `make e2e` | `npm ci && npm run lint` в `apps/web` | проверка Next.js/TS. |
| `make docker-build/up/down/health` | docker compose (api+web) | `make docker-health` = curl `/api/health/ready` + `/api/health/upstream`. |

## 3. Health & Дом Номиса
- `bin/test-health` выполняет полный ритуал: проверяет readiness, upstream LLM (`/v1/models`), SSE поток (`/api/chats/{id}/messages`), `bin/test-naura`, `/api/metrics` и `/api/nomis/house`. Если House не отвечает, health считается красным.
- `make house-health` оставлен для ситуаций, когда хочется только удостовериться, что Dom Nomis видит новые события и `policySignals`.
- После `make up` в логе `/api/nomis/house` должны появиться события от CLI/HTTP; при необходимости `bin/nomis-logs` помогает быстро увидеть их.
- Rate limit — middleware FastAPI (`apps/api/app/middlewares/rate_limit.py`). По умолчанию включён, управляется `RATE_LIMIT_ENABLED` (или `NOMIS_DISABLE_RATE_LIMIT`), поэтому в dev можно прописать `RATE_LIMIT_ENABLED=0` в `/etc/nomis.env`. `/api/health/*` и `/api/nomis/house` whitelisted и никогда не отвечают 429, так что `bin/test-health` не спотыкается на лимитер.

## 4. Docker и окружения
- `make docker-build && make docker-up` — docker compose с `api` (8081) и `web` (3000). `bin/env-sync` пишет `.env.docker` (`LLM_URL=http://host.docker.internal:8088/v1`).
- `make docker-health` повторяет curl `/api/health/ready` и `/api/health/upstream` внутри compose.
- Если NOMIS разворачивается под systemd — используйте `systemd/nomis-*.service`; они вызывают те же `bin/*-up --foreground`, поэтому совместимы с make-таргетами.

## 5. Памятка
- Любые изменения в запуске должны обновлять этот файл + README + docs/realization_status_v0.2.md + docs/ARCHITECTURE.md.
- Никакой `llm_engine_legacy`/`llm_router` в новых скриптах — всё идёт через conversation_engine + `service/context_provider.py`.
- Стриминг остаётся псевдо, любое отклонение описываем в ROADMAP.
- Дом Номиса — часть health-ритуала: если policySignals пустой слишком долго — значит, канал не пишет континуум, и это баг.
