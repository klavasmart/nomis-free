# Nomis — живая архитектура и экосистема

> ⚠️ **Legacy reference.** Этот файл фиксирует состояние до Nomis-Web v0.4.x (интерфейсы `interfaces/nomis_service.py`, порты 8090/8088). Для актуальной архитектуры, Дом Номиса и ритуалов используйте `docs/ARCHITECTURE.md`, `docs/OPERATIONS.md` и `README.md`. Оставлен для ретроспективы и сравнения.

*Актуализация:* 2025-09-25 10:22 UTC

> Жизненный цикл: **персона → планировщик → память/RAG → LLM → рефлексия → запись в память**.  
> Все сервисы слушают только `127.0.0.1` (loopback). Для внешнего доступа используется reverse-proxy с аутентификацией.  
> Основной принцип — минимальная связность, прозрачные интерфейсы, лёгкая заменяемость компонентов.

---

## 1) Картина целиком (high-level)

```text
[UI (web/chat, Telegram, voice)] ──HTTP/SSE──▶ [interfaces/nomis_service.py (nomis-web, :8090)]
      │                                           │ health / metrics / openapi / static
      │                                           ▼
      │                                   [core/architect_grain.py]
      │                                           │
      │                                           ▼
      │                                [core/response_scheduler.py]
      │                   ┌───────────────┬───────────────┬───────────────┐
      │                   ▼               ▼               ▼               ▼
      │         [core/deepecho.py] [core/model_adapter.py] [core/reflection.py]
      │                   │              │ (OpenAI API)    │
      │                   │              ▼                 │
      │                   │     llama_cpp.server (nomis-llm, :8010)
      │                   │              ▲    alias=model "nomis"
      │                   ▼              │
      │            RAG-контекст          │
      │                   │              │
      │                   ▼              │
      │         [core/memory_maintainer.py] ◀── [memory/short_term.json, macro_summaries.json]
      │                   │
      │   storage/entries.jsonl, memory/retrieval.sqlite, memory/retrieval_index.faiss
      │
   logs/metrics ──▶ observability/*, grafana/*


Системные процессы:

nomis-llm — llama_cpp.server на 127.0.0.1:8088/v1, модель доступна под алиасом nomis.

nomis-web — HTTP-сервис (nomis_service.py) на 127.0.0.1:8090.

observability stack — логи (logs/), метрики (observability/metrics_exporter.py), при желании Grafana.

2) Интерфейсы и I/O

interfaces/nomis_service.py — основной веб-сервис (SSE, /process, /memory/*, /models/health, /chat).

interfaces/adapter_webhook.py — FastAPI-вариант (legacy).

interfaces/adapter_telegram.py — Telegram-адаптер.

interfaces/adapter_voice.py — заготовка для голосовых интеграций.

web/ — минималистичный чат-UI (HTML+JS).

3) Оркестратор

core/architect_grain.py — точка инициализации (конфиги, персона, память, планировщик).

core/response_scheduler.py — решает fast|heavy, управляет потоками, fallback outline.

core/deepecho.py — конструирует system prompt: персона + RAG-хиты.

core/model_adapter.py — OpenAI API-совместимый клиент к LLM (/v1/chat/completions).

core/reflection.py — чистит эхо, служебные теги, штампы.

4) Память и RAG

Слои памяти:

storage/entries.jsonl — источник истины (лента user/assistant/system/tool).

memory/retrieval.sqlite — полнотекстовый индекс (FTS5).

memory/retrieval_index.faiss + memory/retrieval_meta.json — векторное представление.

memory/short_term.json — краткосрочный буфер.

memory/macro_summaries.json — агрегированные свитки.

API MemoryMaintainer:

add_entry(role, text, meta?)

recent(n)

search(q, top_k) (объединяет sqlite + FAISS)

5) Идентичность и эволюция

Персона: core/persona.yaml, core/persona_meta.json, core/persona.schema.json.

Сессии: core/session.py (периодические саммари).

Self-training и self-audit: core/self_training.py, core/self_audit.py.

Integrity check: core/integrity_check.py.

6) Observability

observability/structured_logging.py — структурированные логи.

observability/metrics_exporter.py — экспорт метрик (Prometheus).

logs/ — хранение логов (nomis-web.log, llama_cpp.server.log).

observability/grafana/ — готовые дашборды.

7) Конфиги и ENV

config/service_config.yaml — llm_url, model_name.

config/thresholds.yaml — fast/heavy пороги, лимиты RAG.

Переменные окружения:

LLM_URL=http://127.0.0.1:8088/v1

NOMIS_MODEL=nomis

NOMIS_PORT=8090

8) Контракты API

GET /models/health → {ok: true|false, error?}

GET /core/status → PID, cwd, конфиги, URL модели

POST /process {text, meta?} → {ok, route, text}

POST /process/sse → потоковый heavy-ответ или outline-fallback

GET /memory/search?q=...&k=...

GET /memory/recent?n=...

POST /memory/append

9) Жизненный цикл запроса

Клиент (CLI, web, Telegram) отправляет /process.

nomis_service пишет событие в entries.jsonl.

ResponseScheduler.route() решает fast|heavy.

MemoryMaintainer.search() достаёт хиты.

deepecho строит system prompt.

model_adapter вызывает llama_cpp.server.

reflection.clean() убирает лишнее.

Ответ сохраняется в память.

10) Анти-эхо, стрим и fallback

Проверка эха (_is_echo) и указание «не повторяй вопрос».

Потоковый режим через SSE (/process/sse).

При таймауте heavy-пути → outline-fallback (цели, шаги, риски, метрики).

Все пороги и лимиты управляются в thresholds.yaml.

11) Runbook
Запуск
# 1. Поднять LLM
python -m llama_cpp.server \
  --model models/active/current.gguf \
  --model_alias nomis \
  --chat_format chatml \
  --n_ctx 4096 --n_threads 8 \
  --host 127.0.0.1 --port 8010

# 2. Запустить веб
./bin/nomisctl start

Проверка
curl -s http://127.0.0.1:8090/models/health | jq .
curl -s -XPOST http://127.0.0.1:8090/process \
  -H 'Content-Type: application/json' \
  -d '{"text":"ping"}' | jq .

Наблюдаемость
tail -n 20 logs/nomis-web.log
tail -n 20 logs/llama_cpp.server.log

12) Файловая карта
core/

architect_grain.py, response_scheduler.py, deepecho.py, model_adapter.py, reflection.py

memory_maintainer.py, memory_proxy.py

session.py, persona.yaml, persona_meta.json, persona.schema.json

self_training.py, self_audit.py, integrity_check.py

interfaces/

nomis_service.py (основной web-сервис)

adapter_webhook.py (legacy)

adapter_telegram.py, adapter_voice.py

memory/ и storage/

storage/entries.jsonl

memory/retrieval.sqlite

memory/retrieval_index.faiss, memory/retrieval_meta.json

memory/short_term.json, memory/macro_summaries.json

cli/

nomisctl, cli/commands/*.py

observability/

structured_logging.py, metrics_exporter.py, grafana/

web/

chat.html, chat.js, chat.css

13) Live snapshot (2025-09-25)

Команда `./nomis-ecosystem-snapshot.sh` агрегирует живые проверки и пишет лог в `snapshots/eco_YYYY-MM-DD_HH-MM.log`. Последний прогон зафиксировал:

- Процессы: `llama_cpp.server` слушает `127.0.0.1:8088`, uvicorn (`nomis-web`) — `127.0.0.1:8090`.
- Активная модель: `models/active/current.gguf → /root/models/mythomax-l2-13b.Q5_K_M.gguf`, алиас `nomis`.
- `/models/health` вернул `{ "ok": true }`; индикатор `(✘)` в карте сигнализирует о расхождении — проверьте watchdog, если симптом повторяется.
- Память: `storage/entries.jsonl` — 116 строк, `memory/retrieval.sqlite` — 79 записей, FAISS-индекс обновлён (118 КБ).

```mermaid
graph TD
  UI[UI: web/chat, Telegram] --> WEB[nomis-web :8090]
  WEB --> AGR[architect_grain.py]
  AGR --> RS[response_scheduler.py]
  RS --> D[deepecho]
  RS --> MA[model_adapter]
  RS --> R[reflection]
  MA --> LLM[llama_cpp.server :8010]
  LLM --> MEM[memory_maintainer]
  MEM -->|jsonl/sqlite/faiss| STORAGE[(storage + memory)]
```

14) Мини-чек-лист здоровья

/models/health отвечает ok:true.

/process обрабатывает ping.

В storage/entries.jsonl появляются новые записи.

sqlite3 memory/retrieval.sqlite 'select count(*) from entries;' растёт.

FAISS-индекс доступен и пересобирается при изменениях.
