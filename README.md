# Nomis — локальный когнитивный агент

Nomis теперь живёт в одном процессе: LLaMA, долговременная память и HTTP-оболочка работают бок о бок. `core/brain.py` (NomisBrain) собирает контекст из `memory/store.py`, `llm_engine/runner.py` проклеивает промпты, `interfaces/chat_loop.py` даёт локальный диалог, а `interfaces/service.py` отвечает за JSON/SSE и статичный web-чат.

Над ними появился единый сервисный слой общения — `service/chat_api.py` с тройкой функций (`start_session`, `send_message`, `end_session`) и консольный клиент `boot/chat_console.py`. Любой интерфейс теперь использует этот API, чтобы Nomis звучал одинаково в терминале, браузере или голосовом фронте.

Если нужен подробный разбор (циклы размышления, миграции памяти, настройки), смотри `docs/ARCHITECTURE.md`. Ниже — практическое руководство.

## Карта документации

| Когда читать | Документ | Статус |
| --- | --- | --- |
| Быстрый запуск, dev-ритуалы | `README.md`, `docs/OPERATIONS.md`, `docs/RUNBOOK.md` | Канон Nomis-Web (LLM 8010 ↔ API 8081 ↔ Web 3000). |
| Архитектура и органы | `docs/ARCHITECTURE.md`, `docs/NOMIS_ORGANICA.md`, `docs/PLAMYA_TENI_SPEC_FULL.md` | Описывают разговорный движок, Науру, Дом Номиса и органы Пламени Тени. |
| Континуум и климат | `docs/CONTINUUM.md`, `docs/manifest_anima_continuum.md`, `final_manifest.txt` | Журнал состояний, meta-anchors и климат дома. |
| Контракты и API | `docs/API.md`, `docs/HTTP_CONTRACT.md`, `docs/CONTRACTS_v0.1.md`, `docs/SUBJECT_ADAPTER.md` | Формальные payload’ы House, SSE и Subject Adapter. |
| Дорожные карты | `docs/ROADMAP.md`, `docs/ROADMAP_PLAMYA.md`, `docs/realization_status_v0.2.md` | Актуальные спринты, вектор Organica и статус органа/legacy. |
| Историческая архитектура | `docs/ARCHITECTURE_OVERVIEW.md`, `docs/ARCHITECTURE_REAL*.md` | Legacy-снимки (до Nomis-Web v0.4.x); используйте только для ретроспективы. |

`docs/INDEX.md` дублирует этот список с ссылками на каталоги и явно помечает legacy-материалы.

## Codex bootstrap — одна команда

1. Запусти `sudo ./bin/env-sync` один раз, чтобы создать `/etc/nomis.env`. Там лежат все переменные: `API_HOST`, `LLM_URL`, `MODE` (`proxy` включает локальный llama.cpp, `embedded` — готовый апстрим), пути к `storage/`, `logs/`, каталогу моделей. **Важно:** перед `make up` выполни `conda deactivate` — каноничный стек использует `${PROJECT_ROOT}/.venv`, и скрипты завершатся, если `CONDA_PREFIX` активен.
2. Выполни `make up`. Цепочка `env-sync → llm-up → api-up → web-up` создаёт директории, синхронизирует `.env`, поднимает llama.cpp (если надо), FastAPI (`apps/api`) и Next.js (`apps/web`). Логи — в `logs/*.log`, PID'ы — там же.
3. Для остановки используй `make down` (грейсфул по PID + `pkill`). Диагностики: `make health` (curl `/api/health/*`, `/api/metrics`, `/v1/models` + хвосты логов) и `make logs` (`tail -f logs/api.log logs/web.log logs/llm.log`).
4. Если нужен автозапуск в WSL/systemd — положи `systemd/nomis-*.service` в `/etc/systemd/system`, добавь `WantedBy=multi-user.target` и включи `systemctl enable --now nomis-{llm,api,web}`. Они вызывают те же `bin/*-up --foreground`, поэтому остаются идемпотентны.
5. Python-окружение теперь локальное (`.venv`). См. раздел «Python Environment» ниже.

## Python Environment

Nomis 2.0 использует единое виртуальное окружение `.venv` (без Miniconda). Чтобы пересобрать его заново:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
make up
```

Команды `make up`/`make down` автоматически активируют `.venv`, запускают `bin/llm-up` и `bin/api-up` и больше не зависят от `/root/miniconda3/envs/dml-env`.
5. Начиная с Nomis 2.0 `make up` автоматически подн

## Model Assets

Весь стек теперь крутится на одной модели — `models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf`. Симлинки `models/active.gguf`, `models/fast_model/*.gguf` и `models/heavy_model/model.gguf` указывают именно на неё, поэтому `bin/llm-up`, тесты и любые сторонние скрипты всегда читают одинаковый вес. Если нужно обновить модель, положи новый `.gguf` в `models/mistral-7b/`, переключи `models/active/current.gguf` на него и перезапусти `make up` — остальные пути подтянутся автоматически.
имает `service.memory_daemon`, который подписывается на `service/event_bus` и пишет события в `memory/continuum.db`. Логи демона — в `logs/memory.log`; следите, чтобы он был жив перед нагрузочными тестами.

Скрипты в `bin/` используют `set -Eeuo pipefail`, печатают подсказки (`[nomis-*]`) и сами подсказывают, что делать: отсутствует модель — проверяй `NOMIS_MODEL_PATH`, порт 8010 занят — смотри `ss -ltnp | grep 8010`, LLM молчит >90 с — проверь `logs/llm.log` и число потоков.

### Каноничный цикл запуска

Единственный поддерживаемый путь — всегда выполнять `make down && make up` (альтернатива: `./bin/nomis-down && ./bin/nomis-up`). Первая команда гарантированно гасит остаточные PID, вторая последовательно вызывает `env-sync → llm-up → api-up → web-up`, а затем печатает зелёные health-чекпоинты и итоговые адреса сервисов. После каждого старта сверяй, что в `logs/api.log` есть строка `Uvicorn running...`, а `curl -fsS http://127.0.0.1:8081/api/prompts` отвечает `200` — только после этого открывай http://localhost:3000.

### Ручной запуск по сервисам

1. `./bin/env-sync` — синхронизирует `/etc/nomis.env`, `.env`, `.env.local` (в WSL автоматически пропишет `http://wsl.localhost:8081`).
2. `./bin/llm-up --foreground` — поднимает llama.cpp на `127.0.0.1:8010/v1` и следит за моделью.
3. `cd apps/api && ../../.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8081 --log-config ../../logging.ini` — Uvicorn обязан вывести `Uvicorn running...`.
4. `cd apps/web && npm install && npm run dev` — фронтенд слушает `127.0.0.1:3000` и ходит в API через `NEXT_PUBLIC_NOMIS_API`.
5. Проверки: `curl -fsS http://127.0.0.1:8081/api/health/live`, `curl -fsS http://127.0.0.1:8081/api/prompts`, `curl -fsS http://127.0.0.1:8010/v1/models`.
6. Для Web→API связки в WSL открой в браузере `http://localhost:3000` (Windows) — CORS/ERR_CONNECTION_REFUSED исчезают благодаря `wsl.localhost`.
7. Запусти `./bin/diag-runtime.sh`, чтобы убедиться, что health, prompts и `/api/nomis/house` доступны до начала задач.

### Самопроверка и «10 минут тишины»

- `curl -sS --max-time 2 "$LLM_URL/models" | jq . || ./bin/llm-up` — апстрим обязан отвечать JSON'ом ≤2 s в `MODE=proxy`.
- `curl -N -X POST "http://$API_HOST:$API_PORT/api/chats/test/messages" -H 'Content-Type: application/json' -d '{"content":"ping","params":{"temperature":0}}'` — должны прилететь `event: chunk`/`done` либо `event: error upstream_ttfb_timeout` ≤20 s.
- `tail -n 200 "$LOGS_DIR/api.log" | tail -n 50` и `curl -s "http://$API_HOST:$API_PORT/api/metrics" | head -n 3` — быстрый диагноз без UI.
- `make health` — агрегирует все проверки (LLM, `/api/health/*`, SSE, метрики) и выводит PASS/FAIL с подсказками.

#### JSON smoke (doctest)

```python
>>> import os
>>> os.environ['MODE'] = 'embedded'
>>> os.environ['APP_ENABLE_OBS_MW'] = '0'
>>> from fastapi.testclient import TestClient
>>> from apps.api.app.main import create_app
>>> client = TestClient(create_app())
>>> chat = client.post('/api/chats', json={'title': 'Docs chat'}).json()
>>> payload = {'content': 'ping', 'params': {'engine': 'stub'}, 'request_id': 'docs-sync'}
>>> message = client.post(f"/api/chats/{chat['id']}/messages?sync=1", json=payload).json()
>>> message['content'].startswith('stub:ping')
True
```

## RAG + цитаты

- `files.read` теперь нарезает вложения в чанки, пишет их в SQLite (`file_chunks` + `fts5`) и возвращает предпросмотр. Эти же куски попадают в RAG.
- API `/api/chats/{id}/retrieve?q=...` ищет по FTS, отдаёт `[chunk_id, highlight, score]`; `services/context.build_system_with_context` добавляет цитаты `[n]` в system prompt.
- Ассистент сохраняет `metadata.citations` в `messages` и отправляет бейджи `[1] [2] …` — клик раскрывает фрагмент + ссылку «Открыть файл», а панель **Artifacts** показывает последние источники.
- Для unit/diagnostic сценариев не обязательно поднимать HTTP: модуль `apps/api/app/services/files.py` экспортирует `ingest_bytes(...)` и `ingest_path(...)`, которые прогоняют все проверки (`max_upload_bytes`, MIME allowlist, SHA256) и сразу пишут чанки. Пример (доctest, запускается в CI):

  ```python
  >>> import os
  >>> os.environ['MODE'] = 'embedded'
  >>> os.environ['APP_ENABLE_OBS_MW'] = '0'
  >>> from apps.api.app.services.files import ingest_bytes
  >>> res = ingest_bytes(b'hello Nomis!', filename='hello.txt', mime='text/plain', chat_id=None, chunk=256, overlap=32)
  >>> res.bytes > 0
  True
  >>> res.chunks >= 1
  True
  ```

  Такой подход особенно полезен в ограниченных окружениях (без доступа к сокетам) и в тестах `apps/api/tests/socketless`.

## Docker + reverse proxy

1. `./bin/env-sync` теперь дополнительно пишет `.env.docker`. Проверь `LLM_URL` — по умолчанию `http://host.docker.internal:8088/v1`, так что контейнер видит LLM на хосте (Linux: нужен `extra_hosts: host.docker.internal:host-gateway`).
2. `make docker-build && make docker-up` собирают и поднимают `api` (8081) и `web` (3000); данные и логи монтируются в `./storage` и `./logs`.
3. `make docker-health` → curl `/api/health/ready` + `/api/health/upstream`; `make docker-logs` → хвост логов обоих сервисов.
4. Сборки: `apps/api/Dockerfile` ставит зависимости, включает `curl` для healthcheck и стартует `uvicorn app.main:app`; `apps/web/Dockerfile` строит Next.js в `output: 'standalone'` и стартует `node server.js`.

### Reverse-proxy c SSE

**Caddy**
```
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
```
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

## Безопасность и лимиты

- `NOMIS_WEB_MAX_UPLOAD_MB` (20 МБ по умолчанию) и `NOMIS_WEB_UPLOAD_ALLOWLIST` (`text/`, `image/`, `application/pdf`) управляют загрузками. Файлы проверяются через `python-magic`, пересчитывается SHA256, дубликаты reuse'ят существующий файл.
- `NOMIS_WEB_RATE_LIMIT_PER_MIN` (60 rq/min) включает встроенный per-IP лимитер. При флуде SSE вернёт `429` и `Retry-After`.
- CORS управляется `NOMIS_WEB_CORS_ORIGINS` (JSON-массив строк вроде `["http://localhost:3000","http://127.0.0.1:3000"]`). Неизвестный Origin блокируется на входе.
- Логи (`logs/*.log`) держим под `logrotate` (пример: `logs/*.log { rotate 7 daily size 50M copytruncate }`).
- Для `python-magic` на WSL установи `libmagic`: `sudo apt install libmagic1`.
- Ограничения upload: `MAX_UPLOAD_MB`, `ALLOWED_MIME`; ошибки отдаются 413/415. Browse использует `BROWSE_ALLOWLIST` (CSV доменов, только `https`) и кэш `storage/browse_cache`. Стримы защищены: `RATE_LIMIT_RPM`, `RATE_LIMIT_SSE_RPH`, `MAX_SSE_PER_IP` → честные 429 при фуде.

### Quick debug: готовность

- Прямой вызов функции (без сервера) проверяет, что импорт `health_ready` не тянет тяжёлые зависимости:
  ```bash
  python - <<'PY'
  from apps.api.app.routers.health import health_ready
  print(health_ready())
  PY
  ```
- ASGITransport без `TestClient` — та же техника используется в юнит-тестах, таймаут не зависает:
  ```bash
  python - <<'PY'
  import anyio, httpx
  from fastapi import FastAPI
  from apps.api.app.routers.health import router
  app = FastAPI(lifespan=None); app.include_router(router)
  async def main():
      async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as ac:
          resp = await ac.get('/api/health/ready', timeout=2.0)
          print(resp.status_code, resp.json())
  anyio.run(main)
  PY
  ```
- `bin/test-health` дёргает `live`, `ready`, `upstream` с учётом `/etc/nomis.env`; цель `make health` вызывает именно его.

## CI/CD и локальные проверки

- GitHub Actions (`.github/workflows/ci.yml`) гоняют два job: Python lint+pytest и Next.js build+lint (`node 20`). Результаты должны быть зелёными перед PR.
- Локально повторяем пайплайн:
  ```bash
  make test            # pytest + ruff для backend
  make e2e             # npm ci && npm run lint для web
  make docker-build    # собрать docker-образы, проверить, что они вообще собираются
  ```
- `make docker-up && make docker-health` — smoke-тест контейнеров (API на 8081, Web на 3000). `make docker-down` останавливает.
- Перед пушем убедись, что `make health` (native) и `make docker-health` (compose) возвращают `{ok:true}` — так мы ловим регрессии readiness/upstream.

## Release v0.1.x

- Текущая версия хранится в файле `VERSION`. После мерджа значимых фич обнови цифру и добавь запись в `CHANGELOG.md`.
- `make release-tag` создаст аннотированный тег `v$(VERSION)` и отправит его в origin; это триггерит workflow `.github/workflows/release.yml`, который собирает и (при наличии секретов) пушит образы `nomis-api` и `nomis-web` с тегами `vX.Y.Z` и `latest`.
- `make release-notes` собирает дельту коммитов в `RELEASE_NOTES.md` для описания релиза.
- После публикации можно задеплоить docker-compose на целевой хост: `docker compose pull && docker compose up -d`, затем `make docker-health` — оба запроса должны возвращать `ok:true`.

## CI и локальные проверки

- `make test` — pytest (`apps/api/tests`) + ruff. `make e2e` — `npm ci && npm run lint` для фронта.
- GitHub Actions (`.github/workflows/ci.yml`) прогоняет оба job'а по каждому PR.
- `make docker-up` / `make docker-down` дают prod-like окружение, `make logs` следит за API/Web/LLM.
- Чтобы повторить pipeline локально: `python3 -m pytest -q apps/api/tests && ruff check apps/api && cd apps/web && npm ci && npm run lint`.
- Быстрая проверка health-тестов (не висят, таймаут 2 c задаётся в `pytest.ini`):
  ```bash
  pip install -U pytest pytest-timeout httpx anyio
  pytest apps/api/tests/test_health_import.py apps/api/tests/test_health_call.py -q
  pytest apps/api/tests/test_health_asgi.py -q
  TESTCLIENT=1 pytest apps/api/tests/test_health_testclient.py -q || true
  ```

### MR чеклист

Принять изменения можно, если: (1) `make up` поднимает веб до стрима ≤90 s, (2) `make health` зелёный, (3) при падении апстрима UI видит `error: upstream_ttfb_timeout` ≤20 s, (4) `MODE=embedded` не трогает сеть, (5) `bin/env-sync` идемпотентен и даёт корректный `NEXT_PUBLIC_NOMIS_API`, (6) метрики содержат `rid, chat_id, ms_ttfb, ms_total, chunks, chars, finish, upstream`.

Возврат на доработку: отсутствие SSE событий > `NOMIS_UPSTREAM_TTFB_SECONDS`, рассинхрон `NEXT_PUBLIC_NOMIS_API`, форкающиеся процессы в systemd-режиме или ручные правки `.env`, которые ломают единый источник `/etc/nomis.env`.

## Быстрый запуск

```bash
# добавь в ~/.bashrc, чтобы не повторять
export NOMIS_HOST=0.0.0.0          # открыть 8090 из Windows/локалки
export NOMIS_ALLOW_ORIGIN=*        # CORS для web/chat.html и других клиентов

conda activate dml-env             # окружение с llama_cpp и зависимостями
./run_local.sh                     # brain + память + HTTP на http://127.0.0.1:8090
```

Команда грузит модель (`models/active/current.gguf`) и оставляет логи в терминале. Если хочешь менять модель — обнови symlink или переменную `NOMIS_MODEL_PATH` и перезапусти сервис.

### Новый веб-стек (MVP Foundations → UX Core)

В `apps/api` и `apps/web` лежит свежий стек для GPTChat-подобного интерфейса.

1. `pip install -r requirements.txt`
2. Экспортируй окружение LLM (пример):
   ```bash
   export LLM_URL=http://127.0.0.1:8010/v1
   export NOMIS_MODEL=nomis
   export NOMIS_BACKEND_MODE=proxy  # embedded — для офлайн-заглушки
   export NOMIS_MAX_STREAM_SECONDS=180
   export NOMIS_MAX_COMPLETION_CHARS=16000
   ```
3. `cd apps/api && alembic upgrade head && uvicorn app.main:app --reload --host 0.0.0.0 --port 8081`
4. `cd apps/web && npm install && NEXT_PUBLIC_NOMIS_API=http://localhost:8081 npm run dev`

Получишь Next.js-приложение с левой колонкой чатов, лентой сообщений (markdown+кодовые блоки, копирование), композером с drag&drop вложениями, панелью настроек и живым стримингом через `/v1/chat/completions` (SSE). Бэкенд проксирует OpenAI/llama.cpp совместимый API, сохраняет сообщения, экспорт/импорт JSONL и полнотекстовый поиск.

Для текстового диалога без HTTP используй `python3 -m boot.chat_console` (или скрипт `python3 run_nomis.py`). Запуск строится на `service/chat_api`: `start_session()` возвращает словарь с `session_id` и первым ответом, `send_message(session_id, text)` классифицирует команды, прогоняет NomisBrain и отдаёт структурированный ответ, `end_session(session_id)` фиксирует закрытие в `memory/session_active.txt`. Команды `:status`, `:backup`, `:debug on/off`, `:exit` работают через этот слой и не засоряют Continuum, а обычные реплики продолжают вести историю отношений. Запрос `memory/...` (даже с опечатками) возвращает краткую сводку слоя памяти и логируется как `memory-request`/`memory-report`. В normal-режиме Nomis озвучивает ответы тёплым голосом, а при включённом debug выдаёт полный внутренний контекст без лишних записей в Continuum.

## Голос

Nomis говорит через `voice/speech_out.speak_text(text, privacy_mode=False)`: в обычном диалоге голос тёплый, а сервисные подтверждения (`:status`, `:backup`, `:debug on/off`) используют `privacy_mode=True`, чтобы не зачитывать пути и внутренние детали. Путь `voice/speech_in.capture_and_transcribe()` оставлен заглушкой под будущий ASR — голос Архитектора и текстовые команды идут из одного источника воли.

## Локальная Python-сессия

Если нужен прямой программный доступ, работай через `service/chat_api`:

```python
from service import chat_api

session = chat_api.start_session()
session_id = session['session_id']
print(session['reply']['text_for_architect'])
reply = chat_api.send_message(session_id, 'привет, Nomis! focus: уточнить план')
print(reply['text_for_architect'])
chat_api.end_session(session_id)
```

Ответы возвращаются в едином формате (type, text_for_architect, voice_text, voice_privacy, continuum_logged, debug_mode, extras), поэтому любой фронт может отображать их одинаково. Для низкоуровневой работы с NomisBrain по-прежнему доступен `interfaces/chat_loop`, но основной слой общения — chat_api.

## HTTP-интерфейс

| Метод/URL                           | Описание |
|------------------------------------|----------|
| `POST /process`                    | Синхронный ответ `{ "ok": true, "text": ... }` |
| `POST /process/sse`                | Потоковый ответ (SSE, событие `delta` содержит `token`) |
| `GET  /memory/recent?n=10`         | Последние записи памяти |
| `GET  /memory/search?q=...&k=5`    | Поиск по FTS/LIKE |
| `GET  /chat`                       | Встроенный web-чат (отправляет JSON на `/process`) |
| `GET  /ready`                      | Состояние: модель, длина ленты, degraded-статус |

### Nomis-Web (GPTChat UI)

Новый веб-стек (`apps/api` + `apps/web`) даёт полноценный GPTChat-подобный UX, поверх REST/SSE API:

| Метод/URL                                 | Описание |
|------------------------------------------|----------|
| `GET /api/chats` / `POST /api/chats`     | CRUD диалогов (SQLite, auto-save) |
| `POST /api/chats/{id}/messages`          | SSE-стрим (`chunk`/`done`), проксирует `LLM_URL` (`/v1/chat/completions`) |
| `POST /api/chats/{id}/messages?sync=1`   | Синхронное выполнение (для скриптов/тестов) |
| `POST /api/files` / `GET /api/files/{id}`| Вложения (drag&drop в UI, превью image/md/pdf) |
| `GET /api/chats/{id}/search?q=...`       | FTS5 поиск с подсветкой (`snippet`, `bm25`) |
| `GET /api/chats/{id}/export` / `POST /import` | JSONL экспорт/импорт |
| `GET /api/models` / `GET|PATCH /api/settings` | Модели, дефолты сессии |
| `POST /api/tools/files.read`             | Извлечение текста из вложений (txt/md/pdf), выдаёт чанки для RAG |
| `POST /api/tools/browse`                 | Безопасный предпросмотр https-страниц (html/text, кэш, allowlist) |
| `GET /api/metrics`                       | Последние события стрима/запросов (JSON) |
| `GET /api/health/{live,ready,upstream}`  | Жив/готов/апстрим LLM |

### Observability

FastAPI-приложение включает `RequestLogMiddleware`: для каждого запроса пишется JSON (
`rid`, `path`, `status`, `ms`) и в ответ добавляется `x-request-id`. Можно подключить
собственный `logging.ini`, чтобы писать в `logs/web.jsonl` или отправлять в `journald`.
SSE-стримы логируют длительность и оценку токенов; `/api/metrics` отдаёт последние события.

### Hotkeys

* **Enter** — отправить, **Shift+Enter** — новая строка.
* **Esc / Stop** — прерывание генерации (AbortController + `/cancel`).
* **Ctrl/⌘+L** — фокус композера, **Ctrl/⌘+K** — поиск в чате.

Фронт (`apps/web`) работает на Next.js 14 (App Router), Zustand, Tailwind. Он стримит токены, рендерит markdown/код с кнопкой «Copy», поддерживает drag&drop вложения, правую панель настроек, тёмную/светлую темы, хоткеи и кнопки Stop/Retry.

> **SSE-порог**. Поведение стрима регулируют переменные `NOMIS_SSE_MIN_EMIT_CHARS` и `NOMIS_SSE_MAX_LATENCY` (с запасными именами `NOMIS_STREAM_MIN_EMIT`, `NOMIS_STREAM_MAX_LATENCY`). По умолчанию 40 символов / 0.20 секунды.

## Примеры

```bash
# обычный JSON-ответ
curl -s http://127.0.0.1:8090/process \
  -H 'Content-Type: application/json' \
  -d '{"text":"привет, Nomis"}' | jq .

# потоковый ответ
curl -N http://127.0.0.1:8090/process/sse \
  -H 'Content-Type: application/json' \
  -d '{"text":"расскажи о памяти"}' \
  | sed -n '1,20p'

# память
curl -s 'http://127.0.0.1:8090/memory/recent?n=5' | jq .
curl -s 'http://127.0.0.1:8090/memory/search?q=Nomis&k=3' | jq .
```

#### Browse /api/tools/browse

```python skip
>>> import requests
>>> payload = {
...     'url': 'https://example.com/docs',
...     'mode': 'text',
...     'max_bytes': 50000,
... }
>>> resp = requests.post('http://127.0.0.1:8081/api/tools/browse', json=payload, timeout=5)
>>> data = resp.json()
>>> data['cached'], data['status'], data['preview'][:40]
(False, 200, 'Example Domain This domain is for use')
```

## Что нового в ядре

### `core/brain.py`
- Класс `NomisBrain` собирает персональный контекст через `memory/store.py`, подмешивает последние блоки из `memory/condensed_history.jsonl` и возвращает ответ вместе с draft-записью для Continuum.
- Класс `Brain` продолжает обслуживать LLaMA через llama_cpp для режимов с потоковой генерацией.

### `memory/store.py`
- Даёт стабильный API: `load_identity()`, `append_continuum()`, `load_focus()/save_focus()`.
- Работает поверх простых файлов (`persona_memory.json`, `continuum_log.jsonl`, `working_context.json`) без внешних сервисов.

### `llm_engine/runner.py`
- Собирает системный и пользовательский промпт, приклеивает вырезки памяти и делегирует выбранному backend'у.
- По умолчанию использует заглушку `_StubBackend`, но можно указать `NOMIS_LLM_BACKEND=package.Class`.

### `interfaces/chat_loop.py`
- Локальный диалоговый цикл: `start_session()` проговаривает роли, `user_input()` пишет обе реплики в Continuum и обновляет рабочий контекст.

### `self_audit/check_identity.py`
- Сравнивает заявленный голос из `persona_memory.json` с последними записями Continuum, проверяет тишину (60 минут) и формирует `policy_status`; отчёт `intent="self-audit"` попадает в Continuum и `memory/self_audit_last.txt`.
- Фиксирует эскалации: если Nomis пытается затронуть охраняемую область без разрешения, пометка отражается в отчёте.

### `core/policy.py`
- Описывает охраняемые зоны и экспортирует `raise_escalation(action)`, который логирует попытку критического действия, обновляет `self_audit_last.txt` и ждёт явного решения Архитектора.

## Память и данные

- `memory/persona_memory.json` — идентичность, миссия, ценности и голос Nomis; обновляется только осознанно.
- `memory/continuum_log.jsonl` — непрерывная хроника с полями `timestamp/source/summary/intent/decision`.
- `memory/working_context.json` — текущий фокус, следующий шаг и заметки; `chat_loop` автоматически обновляет и нормализует его (без дубликатов, максимум 10 заметок).
- `memory/session_active.txt` — отметки о запуске/завершении живых сессий и итог self-audit.
- `memory/condensed_history.jsonл` — смысловые сводки (time_range, key_events, emotional_tone, open_threads, condensed_at) для быстрого восстановления траектории без чтения всего Continuum.
- `memory/todos.json` — текущие обещания и задачи, которые Nomis напоминает через `:status`.
- `memory/backup_manifest.json` — журнал ручных капсул памяти: timestamp, имя архива, включённые слои и состояние `policy_ok` на момент съёмки.
- `memory/architect_profile.json` — контракт с Архитектором; обновляется только через `save_architect_profile(explicit=True)`.
- `memory/store.py` — единая точка для загрузки/сохранения этих слоёв.
- `python3 core/memory.py --stats --limit 5` проверяет состояние SQLite; `--reindex` пересобирает FTS после изменений схемы.

## Советы контрибьюторам

- Стиль: PEP 8, `snake_case`, импорты относительно пакетов. Shell-скрипты держим POSIX, имена с дефисом.
- Тесты: минимум `python3 -m pytest -q`. Если трогаешь память/агентов — обнови фикстуры в `tests/fixtures/`.
- Документация: все изменения в архитектуре или API отражай в `docs/ARCHITECTURE.md` и `AGENTS.md`.
- Коммиты: `verb scope: кратко`, в теле — что проверял (`curl`, `pytest`, `/chat`).
- Самоаудит: при крупном обновлении голоса запусти `python -m self_audit.check_identity`, чтобы записать отчёт о тоне.
- Если Nomis сообщает о «дрейфе связи» — это телеметрия из `core/state.get_internal_state()`: предупреждение звучит один раз за сессию, продолжать диалог безопасно.

## Где читать дальше

- `docs/ARCHITECTURE.md` — поток данных, HTTP интерфейс, настройки окружения.
- `AGENTS.md` — чек-лист для контрибудторов.
- `docs/ROADMAP.md` — открытые задачи и планы эволюции.

### WSL: быстрые проверки

- SSE молчит в браузере → проверь, что `NEXT_PUBLIC_NOMIS_API` указывает на Windows (`http://localhost:8081`), а не на WSL-loopback.
- GGUF грузится медленно → увеличь `NOMIS_THREADS`, держи модель на SSD и, если нужно, подними `NOMIS_UPSTREAM_TTFB_SECONDS=60` для первого старта.
- Порты заняты → `ss -ltnp | egrep ':3000|:8081|:8010'` и освободи конфликтующие процессы.

Приятной работы с Nomis! Если расширяешь API, не забывай: `/chat` сразу почувствует изменения.
