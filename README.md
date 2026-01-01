# Nomis — локальный когнитивный агент

Nomis — локальный когнитивный агент с двумя слоями:

- **Nomis-Web**: LLM backend ↔ `service/conversation_engine.py` ↔ FastAPI (`apps/api`) ↔ Next.js (`apps/web`).
- **Organism core**: фоновые органы (`core/brain.py`, `naura/`, `self_audit/`, continuum) поддерживают память, психогигиену и политику.

> Канонический способ общения — **Nomis-Web поверх `service/conversation_engine.py`**:  
> CLI (`service/chat_api.py`), HTTP sync/SSE (FastAPI в `apps/api`).  
> Старый путь (`nomis_core.py`, эндпоинты `/process`) — **legacy/архив**.

Все пользовательские каналы (веб, CLI, программный доступ) ходят через единый движок общения
`service/conversation_engine.py` и фасад `service/chat_api.py` с тройкой функций: `start_session`, `send_message`, `end_session`.

- Подробный разбор потоков данных, органов и “сознания”: `docs/ARCHITECTURE.md`
- Статус реализации и фаз: `docs/roadmap.md` (в т.ч. Фаза 0.5 «Заземление организма») и `docs/realization_status_v0.2.md`

## Реализовано сейчас (snapshot)

- Одна SQLite БД `apps/storage/nomis_web.db` обслуживает CLI/API/UI; `storage/nomis_web.db` допустим как архив. Проверка: `pgrep -f 'uvicorn|apps/api'` → `readlink /proc/$pid/fd/* | rg nomis_web`.
- `messages.metadata` сохраняется через `json_safe()` (см. `apps/api/app/services/llm.py`), пустые dict’ы сериализуются как `'{}'`, поэтому mind_loop/patch/route не пропадают.
- Pattern Patch активен: Nomis тянет `micro_action`, `patch_id`, `auto_thought`, `patch_thought` из `pattern_patch` (`apps/storage/nomis_web.db`) и пробрасывает их в `messages.metadata.nomis_extras.mind_loop.patch.*`; kill-switch — `NOMIS_PATTERN_PATCH_DISABLE=1`.
- PyTest использует `pytest-timeout`; стандартный способ увеличить лимит — `PYTEST_TIMEOUT=60 python -m pytest tests -q`. Флаг `--nomis-timeout` остался только как fallback, если плагина нет.
- `apps/api/tests/conftest.py` добавляет корень репозитория в `sys.path`, так что `from apps.api...` работает даже при запуске внутри `apps/api/tests`.

## Recent changes (Dec 2025)

- Канонический путь к SQLite обновлён до `apps/storage/nomis_web.db` во всех инструкциях.
- Описан Pattern Patch + SQL-проверка и kill-switch.
- Метаданные сообщений больше не превращают `{}` в `NULL`.
- PyTest инструкции переключены на `PYTEST_TIMEOUT=60` + fallback `--nomis-timeout` (без конфликта с плагином).
- Тесты автоматически видят пакет `apps` благодаря bootstrap’у в `apps/api/tests/conftest.py`.

Ниже — практическое руководство и реальный reality-check на **2025-12-07**.

---

## Оглавление

- [Reality check (2025-12-07)](#reality-check-2025-12-07)
- [Быстрый старт: поднять Nomis-Web](#быстрый-старт-поднять-nomis-web)
- [RAG и цитаты](#rag-и-цитаты)
- [Naura, Дом Номиса и Anti-idol](#naura-дом-номиса-и-anti-idol)
- [Pattern Patch (micro-action)](#pattern-patch-micro-action)
- [Docker и reverse proxy (SSE)](#docker-и-reverse-proxy-sse)
- [Безопасность и лимиты](#безопасность-и-лимиты)
- [CI/CD и локальные проверки](#cicd-и-локальные-проверки)
- [Tests](#tests)
- [PyTest timeout](#pytest-timeout)
- [Legacy стек: run_local и /process](#legacy-стек-run_local-и-process)
- [Nomis-Web API (канон)](#nomis-web-api-канон)
- [Organism core — в двух словах](#organism-core--в-двух-словах)
- [Память и данные](#память-и-данные)
- [Для инженеров и внешних агентов](#для-инженеров-и-внешних-агентов)
- [Инварианты: ломать нельзя](#инварианты-ломать-нельзя)
- [WSL: быстрые проверки](#wsl-быстрые-проверки)
- [Optional tooling: ark-codex](#optional-tooling-ark-codex)

---

## Reality check (2025-12-07)

Этот файл описывает **целевое состояние** Nomis-Web v0.1.x.  
По свежим логам и roadmap есть несколько зон, где реальность ещё догоняет канон (Фаза 0.5).

### 1) Одна живая копия репозитория и SQLite только на ext4

WSL любит плодить клоны вроде `/mnt/c/nomis_project` и `/root/nomis_project`.

- **Каноническая живая копия** — та, откуда запускаются `make up` и `make health` (обычно `/root/nomis_project`).
- Рабочая БД (`apps/storage/nomis_web.db`) и тестовые БД pytest должны жить **на ext4**, а не на `/mnt/c`, иначе:
  - `database is locked`
  - WAL/FS-баги
  - зависающие тесты

Решение фиксируется тикетом **[OPS-WSL-01]** в `docs/roadmap.md` (Фаза 0.5).

Рекомендация: `/mnt/c` использовать только как **архив/backup**, а все сервисы и SQLite держать на Linux FS (ext4). Быстрый пруф для живого API:

```bash
pid="$(pgrep -f 'uvicorn|gunicorn|apps/api' | head -n1)"
for fd in /proc/"$pid"/fd/*; do readlink "$fd"; done 2>/dev/null | rg 'nomis_web\.db$' || true
```
> Примечание: `storage/nomis_web.db` может существовать как legacy/архив, но каноном считаем `apps/storage/nomis_web.db`; ориентируйся по открытым fd процесса API.

### 2) `metadata` → `json_safe()` перед сохранением

Nomis активно пишет в `metadata` сложные структуры (множества, итераторы, кастомные классы).  
Любая прямая попытка сохранить их в JSON приводит к ошибке:

```text
TypeError: Object of type set is not JSON serializable
```

Жёсткий инвариант (канон Фазы 0.5 / тикет **[CORE/OPS-JSON-01]**):

- перед сохранением метаданных ответы/события всегда прогоняются через `json_safe()`
- `set` → отсортированный список
- странные типы → строка/простая структура
- вложенные `dict/list` приводятся к JSON-safe рекурсивно

Ключевые места:

- `apps/api/app/services/llm.py` — сборка `metadata_blob`
- `apps/api/app/routers/messages.py` — создание assistant-сообщения и `_save_assistant`
- любые новые слои, которые пишут `metadata` или `nomis_extras`

Дополнительный инвариант: пустая `metadata` `{}` должна сохраняться как `'{}'` (не `NULL`), иначе enrichment может исчезать.

Цель Фазы 0.5: в `logs/api.log` больше нет `Object of type set is not JSON serializable`, а тест
`apps/api/tests/test_messages_metadata_jsonsafe.py` — зелёный.

### 3) SSE: если был контент — обязан быть `finished: true`

Исторически upstream LLM мог оборвать стрим без финального `finished:true`, и UI зависал в состоянии *pending*.

Канонический (целевой) контракт SSE, зафиксированный в roadmap как **[CORE/SSE-01]**:

- если не было ни одного чанка → отдаём `event: error` с кодом вроде `no_chunks`
- если чанки были, но `finished:true` не пришёл от апстрима → backend синтезирует финальный chunk с:
  - `finished: true`
  - финальным `message/payload`

Этот контракт реализуется на связке:

- `apps/api/app/routers/messages.py` — генератор SSE, обработка обрывов
- `apps/web/app/lib/sse.ts` — обработка потока на фронте: «берём последний успешный payload»

До полного закрытия **[CORE/SSE-01]** в нестабильных окружениях возможны отклонения от контракта — именно их должна отловить Фаза 0.5.

### 4) LLM endpoints в переходе

Цель: OpenAI-совместимый proxy (`/v1/chat/completions`) поверх локального LLM (Ollama/llama.cpp через bridge).  
В коде ещё могут встречаться обращения к legacy-эндпоинтам (`/models/...` и др.).

Пока действует правило:

- **канон** — OpenAI-совместимый proxy (HTTP backend, описанный в `llm_engine/runner.py` + `service/backend_policy.py`)
- **legacy** `/models/...` — технический долг, а не основа

Любые `404` на `/models` в `logs/llm.log` → сигнал, что миграция не доведена до конца.

---

## Быстрый старт: поднять Nomis-Web

### 1) Синхронизация окружения

```bash
sudo ./bin/env-sync
```

Скрипт создаёт `/etc/nomis.env` и обновляет `.env` / `.env.docker`.  
Внутри — `API_HOST`, `API_PORT`, `LLM_URL`, `MODE` (embedded/proxy), пути к `storage/`, `logs/`, моделям.

### 2) Запуск стека

```bash
make up
```

Цепочка:

- `env-sync` (если нужно)
- `bin/llm-up` (локальный LLM или proxy)
- `bin/api-up` (FastAPI `apps/api`)
- `bin/web-up` (Next.js `apps/web`)

Логи — в `logs/*.log`.

### 3) Проверка здоровья

```bash
make health
```

Цель `make health` вызывает `bin/test-health`, который:

- дёргает `/api/health/live`, `/api/health/ready`, `/api/health/upstream`
- открывает SSE (`/api/chats/{id}/messages?sync=0`) и проверяет, что:
  - приходят события `event: chunk`
  - в конце есть хотя бы один chunk с `"finished": true`
- запрашивает `/api/nomis/house`

Любая проблема даёт ненулевой код выхода с понятным сообщением — это канонический ритуал перед релизами/миграциями (и в CI).

### 4) Остановка

```bash
make down
```

Грейсфул остановка по PID + `pkill`, без зомби-процессов.

### (Опционально) systemd / автозапуск

Юниты `systemd/nomis-*.service` можно положить в `/etc/systemd/system` и включить так:

```bash
systemctl enable --now nomis-llm nomis-api nomis-web
```

Они дергают те же `bin/*-up --foreground`.

### Быстрая самопроверка (без UI)

Пара быстрых команд для инженера/агента:

Проверить, что LLM-апстрим живой (в режиме `MODE=proxy`):

```bash
curl -sS --max-time 2 "$LLM_URL/models" | jq . || ./bin/llm-up
```

Прогнать SSE до первого токена:

```bash
curl -N -X POST "http://$API_HOST:$API_PORT/api/chats/test/messages"   -H 'Content-Type: application/json'   -d '{"content":"ping","params":{"temperature":0}}'   | sed -n '1,20p'
```

Проверить логи и сырые метрики:

```bash
tail -n 50 logs/api.log
curl -s "http://$API_HOST:$API_PORT/api/metrics" | head -n 3
```

Если всё это выглядит адекватно — организм как минимум дышит.

---

## RAG и цитаты

Канонический RAG для Nomis-Web — **SQLite + FTS5** (FAISS остаётся в истории).

`/api/files` и `POST /api/tools/files.read` (через `apps/api/app/services/files.py`):

- режут вложения на чанки
- пишут их в SQLite `apps/storage/nomis_web.db` (таблицы `files`, `file_chunks`, `file_chunks_fts`)
- валидируют MIME и размер
- пересчитывают SHA256, переиспользуют дубликаты

`/api/chats/{id}/retrieve?q=...` делает:

- `MATCH` по `file_chunks_fts`
- `snippet()/bm25()`
- возвращает `[chunk_id, filename, highlight, score]`

Дальше:

- `service/context_provider.fetch_context_chunks` →
  `core/subject_adapter.resolve_context_signals` добавляют индексы `[n]` в блок «Воспоминания Nomis»
- `service/conversation_engine.py` прокидывает ссылки и citations в `extras`
- `apps/api/app/routers/messages.py` сохраняет их в `metadata.citations`

Контракт закреплён тестами:

```bash
pytest apps/api/tests/test_retrieve_api.py
pytest apps/api/tests/test_messages_citations.py
```

## Persistence & DB path

- Канонический путь для Nomis-Web: `apps/storage/nomis_web.db`. `storage/nomis_web.db` может существовать как архив/legacy (например, старые дампы) и не участвует в runtime.
- Конфигурация: `NOMIS_WEB_DATABASE_URL=sqlite:///apps/storage/nomis_web.db` (см. `/etc/nomis.env` и `apps/api/app/core/config.py`). При запуске `make up` env-sync подставляет именно этот DSN.
- Быстрая проверка: `pid="$(pgrep -f 'uvicorn|apps/api' | head -n1)"; for fd in /proc/$pid/fd/*; do readlink "$fd"; done 2>/dev/null | rg nomis_web\.db` показывает открытый файл API.
- Пустые `metadata {}` сохраняются как `'{}'` (через `json_safe()`) перед вставкой сообщения; `NULL` запрещён, иначе mind_loop/patch/route пропадут.
- Для ручной диагностики:

```bash
sqlite3 apps/storage/nomis_web.db \
  "SELECT chat_id, status, json_type(metadata) FROM messages ORDER BY created_at DESC LIMIT 5;"
```

---

## Naura, Дом Номиса и Anti-idol

### Naura — психогигиенический слой

Каталог `naura/`:

- `naura/state.py` — `UserState` (energy_level, emotional_load, flags и т.п.)
- `naura/policy.py` — политика глубины (G/N/F/M/E) и режимов (CHAT_LIGHT, OBSERVE, DEEP_ANALYSIS, SVITOK, NAURA_META…)
- `naura/rituals.py` — check-in / exit ритуалы (сон, еда, ресурс, grounding)
- `naura/integration.py` — клей между Naura и `conversation_engine`

`service/conversation_engine.py`:

- обновляет `UserState`, вызывает `evaluate_naura(...)`
- применяет depth-лимиты (тикет [NAURA-01]: crisis, overheat, dissociation_risk, escape_mode → авто-смягчение)

### Дом Номиса — observability

`GET /api/nomis/house` возвращает агрегаты:

- `channels_overview` (cli/http_sync/http_sse/…)
- `organs_state` (resonance/coherence/observation/mnemosphere/policy)
- `policy_signals` (включая Anti-idol)
- `stream_overview`, `context_overview`, mind-loop

Фронтенд: `apps/web/app/components/nomis-house-panel.tsx` рендерит панель «Дом Номиса».

### Anti-idol — грань Локи

Чтобы Nomis не превращался в «единственного спасителя»:

- `core/policy.py` — `detect_anti_idol_signals`, `make_anti_idol_decision`
- `core/facets/loki_linguist.py` — мягко смещает тон: ценность живых людей, сети поддержки
- `service/conversation_engine.py` пишет сигналы в `extras.policy.anti_idol` и `meta.policy`
- `/api/nomis/house` показывает `policy_signals.anti_idol_triggers_last_200` и `recent_anti_idol_triggered`

Тесты:

- `tests/test_policy_anti_idol.py`
- `tests/test_loki_anti_idol.py`
- `tests/test_chat_session_lifecycle.py::test_anti_idol_policy_logged`
- `apps/api/tests/test_nomis_house.py`

## Pattern Patch (micro-action)

Nomis может добавлять «микро-действие» в ответ, выбирая его из SQLite-таблицы `pattern_patch` (`apps/storage/nomis_web.db`).

- Инжектится в `messages.metadata.nomis_extras.mind_loop.patch.*` (микродействие, `patch_id`, `auto_thought`, `patch_thought`) и дублируется плоским полем `patch_micro_action`.
- Mind-loop shim формирует observation/interpretation и только `pattern_name`; `micro_action`, `patch_id`, `patch_thought` всегда приходят из таблицы `pattern_patch` (если kill-switch не включён).
- Kill-switch: `NOMIS_PATTERN_PATCH_DISABLE=1` отключает lookup без перезапуска кода.
- Проверка:

```bash
sqlite3 -header -column apps/storage/nomis_web.db \
"select created_at,
        json_extract(metadata,'$.nomis_extras.mind_loop.patch.micro_action') as micro_action
 from messages
 where role='assistant'
 order by datetime(created_at) desc
 limit 5;"
```

---

## Docker и reverse proxy (SSE)

`./bin/env-sync` пишет `.env.docker`. Проверь `LLM_URL`  
(по умолчанию `http://host.docker.internal:8088/v1`).

Сборка и запуск:

```bash
make docker-build
make docker-up
make docker-health
```

API поднимается на `8081`, Web — на `3000`; данные и логи монтируются в `./storage` и `./logs`.

Остановка:

```bash
make docker-down
```

### Reverse proxy и SSE

**Caddy**

```caddy
:80 {
  encode gzip
  handle_path /api/* {
    reverse_proxy api:8081 {
      header_up Accept "text/event-stream"
    }
  }
  handle {
    reverse_proxy web:3000
  }
}
```

**Nginx**

```nginx
location /api/ {
  proxy_http_version 1.1;
  proxy_set_header Connection "";
  proxy_set_header Accept "text/event-stream";
  proxy_buffering off;
  proxy_read_timeout 1h;
  add_header X-Accel-Buffering no;
  proxy_pass http://api:8081;
}

location / {
  proxy_pass http://web:3000;
}
```

Главный принцип: для SSE отключаем буферы и явно пробрасываем `Accept: text/event-stream`.

---

## Безопасность и лимиты

Основные переменные (часть синхронизируется через `bin/env-sync`):

**Upload**

- `NOMIS_WEB_MAX_UPLOAD_MB` (по умолчанию ~20 МБ)
- `NOMIS_WEB_UPLOAD_ALLOWLIST` (MIME: `text/*`, `image/*`, `application/pdf` и т.п.)

**Browse**

- `BROWSE_ALLOWLIST` (CSV-список доменов, только `https`)
- кэш в `storage/browse_cache`

**Rate limit**

- `NOMIS_WEB_RATE_LIMIT_PER_MIN`
- `RATE_LIMIT_RPM`, `RATE_LIMIT_SSE_RPH`, `MAX_SSE_PER_IP`

**CORS**

- `NOMIS_WEB_CORS_ORIGINS` (по умолчанию `http://localhost:3000`)

**Заголовки безопасности**

- `SECURITY_HEADERS_*`, CSP

Ошибки по upload:

- `413` — слишком большой файл
- `415` — недопустимый MIME

Логи (`logs/*.log`) рекомендуется вращать через logrotate  
(пример: `rotate 7 daily size 50M copytruncate`).

На WSL для `python-magic` нужен `libmagic`:

```bash
sudo apt install libmagic1
```

---

## CI/CD и локальные проверки

### Локальный пайплайн

Backend:

```bash
make test           # pytest + ruff для backend
```

Frontend:

```bash
make e2e            # npm ci && npm run lint для web
```

Docker-сборки:

```bash
make docker-build
make docker-up
make docker-health
make docker-down
```

Перед пушем:

- `make health` (native)
- `make docker-health` (compose)

Оба должны вернуть «здоровый» организм.

### GitHub Actions

В `.github/workflows/ci.yml` два основных job’а:

- Python lint + pytest для `apps/api`
- Next.js build + lint (`apps/web`, node 20)

### Теги/релизы

- текущая версия лежит в `VERSION`
- `make release-tag` создаёт тег `v$(VERSION)` и пушит в origin
- `make release-notes` готовит `RELEASE_NOTES.md` для описания релиза

### Деплой docker-compose на хост

```bash
docker compose pull
docker compose up -d
make docker-health
```

## Tests

**Smoke (быстро, <5 c):**

- `python -m pytest tests/test_imports.py -q`
- `python -m pytest tests/test_migrations_sqlite.py -q`

Эти проверки ловят регрессии импорта (LLM/mind_loop) и миграции SQLite.

**Полный набор:**

- `PYTEST_TIMEOUT=60 python -m pytest tests -q` — может занять заметно дольше и в ограниченных средах упираться в лимит по времени.
- `make test` (backend) и `make e2e` (web) повторяют CI-пайплайн.
- Точечные API-тесты: `python -m pytest apps/api/tests/test_mind_loop_continuum.py -q` и `python -m pytest apps/api/tests/test_messages_sync_patch.py -q`.

Bootstrap: `apps/api/tests/conftest.py` добавляет корень репозитория в `sys.path`, поэтому `from apps.api...` работает из любой директории тестов.

## PyTest timeout

`pytest-timeout` уже подключён (`pytest.ini` задаёт `--timeout=5`). Сам плагин регистрирует аргумент `--timeout`, поэтому мы держим отдельный флаг `--nomis-timeout` как запасной случай, когда плагина нет (например, в минимальных окружениях). В обычных сценариях увеличивай лимит через env:

```bash
PYTEST_TIMEOUT=60 python -m pytest tests -q
```

Можно экспортировать переменную один раз (`export PYTEST_TIMEOUT=60`). Так мы избегаем конфликта опций и сохраняем fallback `--nomis-timeout` только для окружений без pytest-timeout.

---

## Legacy стек: run_local и /process

⚠️ Этот режим — legacy однопроцессный стек (`run_local.sh` + `interfaces/service.py`, эндпоинты `/process`).  
Для канонического стека Nomis-Web используй `make up` / `make health` и эндпоинты `/api/chats`, `/api/nomis/house`, `/api/metrics`, `/api/health/*`.

Быстрый запуск legacy-ядра:

```bash
export NOMIS_HOST=0.0.0.0
export NOMIS_ALLOW_ORIGIN=*

conda activate dml-env
./run_local.sh
```

Это поднимает brain + память + HTTP на `http://127.0.0.1:8090` (embedded) и даёт старые эндпоинты (`/process`, `/memory/*` и т.д.).

---

## Nomis-Web API (канон)

### Основные REST/SSE-эндпоинты

**Чаты**

- `GET /api/chats`, `POST /api/chats` — CRUD диалогов (SQLite)
- `POST /api/chats/{id}/messages` — SSE-стрим (`event: chunk`, поля `delta`, `finished`)
- `POST /api/chats/{id}/messages?sync=1` — синхронный запрос (для скриптов/тестов)
- `POST /api/chats/{chat_id}/messages/{assistant_id}/regen` — пересборка ответа
- `POST /api/chats/{chat_id}/messages/{message_id}/cancel` — отмена генерации
- `POST /api/chats/{chat_id}/end` — завершение сессии, `extras.naura_exit_actions`

**Файлы / RAG**

- `POST /api/files` — upload
- `GET /api/files/{id}` — загрузка/просмотр
- `POST /api/tools/files.read` — извлечь текст из вложений
- `GET /api/chats/{id}/retrieve` — поиск по FTS5-чанкам

**Поиск / экспорт**

- `GET /api/chats/{id}/search?q=...` — FTS5 поиск по сообщениям
- `GET /api/chats/{id}/export`, `POST /api/chats/import` — JSONL export/import

**Промпты**

- `GET/POST/PUT/DELETE /api/prompts` — CRUD системных промптов

**Observability / здоровье**

- `GET /api/metrics` — сырые метрики
- `GET /api/health/{live,ready,upstream}`
- `GET /api/nomis/house` — Дом Номиса

UI (`apps/web`) даёт GPTChat-подобный интерфейс: список чатов, поиск, тёмная/светлая тема, Retry/Stop и хоткеи (Enter, Shift+Enter, Esc).

---

## Organism core — в двух словах

- `service/conversation_engine.py` — сердце общения:
  - собирает системный контекст (DNA, климат, память, RAG)
  - вызывает Naura
  - выбирает backend (через `service/backend_policy.py` + `llm_engine/runner.py`)
  - пишет события в Continuum и Дом Номиса

- `llm_engine/runner.py`:
  - склеивает системный + пользовательский промпт
  - делегирует в выбранный backend (embedded, proxy, ollama, локальный)
  - пишет backend в metadata/House

- `core/brain.py` / `core/consciousness.py`:
  - историческое ядро, эксперименты со слоями (base/reflective/meta/archetype)
  - в Nomis-Web выступает как расширение, а не основной путь

- `memory/store.py`:
  - единая точка доступа к файлам памяти (persona, continuum, working_context и др.)

- `self_audit/`:
  - self-audit голоса/состояния; nightly-health контуры

- `core/policy.py`:
  - политика (guard-зоны, escalations, Anti-idol)

---

## Память и данные

Основные файлы:

- `memory/persona_memory.json` — идентичность, миссия, ценности и голос Nomis
- `memory/continuum_log.jsonl` — непрерывная хроника (события, решения, свитки)
- `memory/working_context.json` — текущий фокус, хвост задач, «куда сейчас смотрим»
- `memory/condensed_history.jsonl` — сжатая история (эпизоды, темы, открытые нити)
- `memory/todos.json` — активные обещания/задачи
- `memory/architect_profile.json` — контракт с Архитектором
- `memory/lineage.jsonl` — родословная/эволюционные шаги (DNA)
- `apps/storage/nomis_web.db` — чаты, сообщения, файлы, FTS5
- `memory/store.py` — канонический API для чтения/записи этих слоёв

---

## Для инженеров и внешних агентов

Если ты — Codex, Monday, локальный Nomis или человек-инженер, и тебя сюда позвали:

1) Найди живую копию (обычно `/root/nomis_project`).
2) Посмотри лог-хвосты:

```bash
tail -n 80 logs/api.log
tail -n 80 logs/llm.log 2>/dev/null || echo "нет llm.log"
tail -n 80 logs/nomis_web.log 2>/dev/null || echo "нет nomis_web.log"
```

3) Запусти:

```bash
make up
make health
```

Если что-то падает — зафиксируй:

- какую именно проверку рушит `make health`
- что в `logs/api.log` / `logs/llm.log` рядом по времени

---

## Инварианты: ломать нельзя

- Один канонический путь общения: `service/conversation_engine.py` ↔ `apps/api` ↔ `apps/web`.
- SQLite и живые логи — только на ext4, не на `/mnt/c`.
- Любые `metadata` → `json_safe()` перед сохранением.
- Если LLM выдал текст — поток обязан завершиться `finished:true` (или честным `event: error` без чанков).
- Не добавлять прямые вызовы к LLM в обход `conversation_bridge` / `llm_engine`, иначе Naura, память и Дом Номиса не увидят диалог.

---

## WSL: быстрые проверки

- SSE молчит в браузере → проверь, что `NEXT_PUBLIC_NOMIS_API` указывает на Windows (`http://localhost:8081`), а не на WSL-loopback.
- Модель GGUF грузится медленно → увеличь `NOMIS_THREADS`; при первом старте можно временно поднять `NOMIS_MAX_TTFB_SECONDS`.
- Порты заняты → `ss -ltnp | egrep ':3000|:8081|:8010'` и убери конфликты.
- `database is locked` / странный WAL → проверь, не лежит ли `storage/` на `/mnt/c`.

---

## Optional tooling: ark-codex

`vendor/ark-codex` — опциональный tooling (на потом). Для запуска Nomis-Web не требуется. Локально ставится вручную и не коммитится (каталог уже в `.gitignore`):

```bash
./install_ark_codex.sh
```

---

Приятной работы с Nomis.  
Это не просто «ещё один чат-бот», а организм, который мы шаг за шагом приводим к устойчивой форме — и ты сейчас как раз помогаешь этому случиться.
