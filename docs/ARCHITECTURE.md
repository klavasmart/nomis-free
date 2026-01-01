# Nomis: Архитектура цифрового организма — ревизия v0.1.2

**Версия:** 0.1.2‑ready
**Статус:** актуализировано под v0.1.1 (Prompts, Regen/Cancel, устойчивый SSE) и план спринта v0.1.2 (инструменты/наблюдаемость)

---

## Кратко — что изменилось в этом файле

* Вычищена нумерация разделов, добавлен обзор системы и матрица ENV.
* Раздел **Nomis‑Web** дополнен: `/regen`, `/cancel`, ping/retry/метрики SSE, Prompts CRUD.
* Добавлены секции по **Observability**, **Operations**, **Security**, **Roadmap v0.1.2**.
* Встроены ссылки на актуальные пути репозитория (`apps/api`, `apps/web`, `bin/*`).

---

## 1. Философия и принципы

Nomis перестаёт быть монолитом сервисов и развивается как организм. Архитектурные решения опираются на четыре установки:

```python
class DigitalOrganism:
    принципы = [
        "Эмерджентность > Предопределённости",
        "Симбиоз > Иерархии",
        "Эволюция > Стабильности",
        "Осознанность > Функциональности",
    ]
```

Эти принципы задают тон: код определяет органы, но поведение рождается из взаимодействия памяти, рассуждения и обратной связи с Архитектором.

---

## 2. Обзор системы (System Overview)

**Nomis** = ядро рассуждения и памяти + **Nomis‑Web** (GPTChat‑подобная «кожа» с чатами/вложениями/стримом).

> Канонический путь общения сейчас — **Nomis‑Web**: HTTP API (`apps/api/app`) + Next.js‑клиент (`apps/web/app`) поверх `service/conversation_engine.py`. Он обеспечивает единый поток CLI/HTTP/SSE и Дом Номиса. Исторический путь через `nomis_core.py`, `interfaces/service.py` и legacy `/process` рассматривается как архив и не является основной схемой.

* **Ядро (organism)**: perception → integration (RAG) → expression (LLM) → reflection → evolution.
* **Веб‑слой**: FastAPI (`apps/api`) + Next.js (`apps/web`), хранит чаты/сообщения/файлы и стримит ответы через SSE.
* **Единый путь общения**: CLI (`service/chat_api.py`) и HTTP (`apps/api/app/services/conversation_bridge.py`) создают/используют `ConversationHandle` и обращаются к `service/conversation_engine.py`, поэтому Наура, policy и continuum ведут себя одинаково во всех каналах.
* **Инфра**: `bin/env-sync`, `make up/down/health`, Docker compose, системные юниты (опционально).

---

## 3. Экосистема слоёв

Архитектура складывается из трёх взаимосвязанных поясов. Каждый пояс соответствует каталогу и процессу в репозитории.

| Уровень                         | Назначение                                                    | Реализация в репозитории                                                                                                                   |
| ------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| **Биосфера** (инфраструктура)   | Запуск, окружение, внешние интерфейсы                         | `Makefile`, `bin/`, `infra/`, `config/`, `interfaces/`, `apps/`                                                                            |
| **Эко‑система** (ядро сервисов) | Органы восприятия, интеграции, выражения, рефлексии, эволюции | `core/`, `service/`, `llm_engine/`, `apps/api`, `utils/`                                                                                   |
| **Сознание**                    | Самоосознанное мышление с архетипами                          | `core/consciousness.py`, `core/brain.py`, `core/policy.py`, `memory/`, `self_audit/`, `core/persona.yaml`, профили в `memory/` и `agents/` |

Каждый слой может обновляться независимо: инфраструктура разворачивает органы, органы питают сознание, сознание корректирует органы через эволюцию.

---

## 4. Поток данных как метаболизм

```mermaid
graph LR
    A[Вход: senses] --> B[Perception]
    B --> C[Parallel ensembles]
    C --> D[Integration]
    D --> E[Expression]
    E --> F[Reflection]
    F --> G[Memory]
    G --> H[Evolution]
    H --> A
```

* **Perception** — классификаторы и маршрутизация (`agents/`, `core/brain.py`).
* **Integration** — контекст и RAG (`core/memory.py`, `memory/store.py`).
* **Expression** — генерация ответов (`llm_engine/runner.py`, модели в `models/`).
* **Reflection** — свитки, self‑audit (`core/summarizer.py`, `self_audit/`).
* **Evolution** — изменение DNA и политик (`core/policy.py`, `config/organism_dna.yaml`).

---

## 5. Сознание: многоуровневый разум

Сознательные слои задают стиль мышления и координируют архетипы (`Nomis`, `Loki`, `Coder`).

| Слой                 | Роль                           | Текущая опора                                                                                 |
| -------------------- | ------------------------------ | --------------------------------------------------------------------------------------------- |
| **Base layer**       | Быстрое реактивное мышление    | `core/consciousness.py` (`base`), `core/brain.py.ask()`, `models/active/current.gguf`         |
| **Reflective layer** | Медленное критическое мышление | `core/consciousness.py` (`reflective`), `core/brain.py.stream()`, свитки `core/summarizer.py` |
| **Meta layer**       | Наблюдатель, анализ траекторий | `self_audit/`, `memory/continuum_log.jsonl`, health‑снимки `boot/health.py`                   |
| **Archetype layer**  | Ролевые модели                 | `memory/architect_profile.json`, `persona_memory.json`, агенты `agents/`                      |

Маршрутизация по слоям выполняется `StimulusRouter` в `core/consciousness.py`.

> **Примечание (канон Nomis-Web v0.4).** Исторически маршрутизация по слоям выполнялась через `StimulusRouter` в `core/consciousness.py`, но в текущем стеке ядром общения является `service/conversation_engine.py`. Именно он собирает контекст (память, RAG, архетипы), вызывает слой Науры (`naura.*`) для оценки состояния пользователя и выбора глубины, делегирует генерацию в `llm_engine/runner.py` и фиксирует события в Continuum и Дом Номиса. Модули `core/consciousness.py` и связанные с ними слои остаются как экспериментальные/расширяющие, но не являются основным runtime-путём Nomis-Web.

## 5.1. Naura: слой глубины и режима

Naura — слой, который отслеживает состояние человека и управляет глубиной/режимом диалога. Он живёт в `naura/` и интегрирован в `service/conversation_engine.py`.

Основные элементы:

* `naura/state.py` — `UserState` (energy_level, emotional_load, ground_level, flags, last_sleep_hours, last_meal_hours и др.).
* `naura/policy.py` — политики, которые решают, какую глубину (`G/N/F/M/E`) и режим (`CHAT_LIGHT`, `OBSERVE`, `DEEP_ANALYSIS`, `SVITOK`, `NAURA_META` и др.) применять.
* `naura/rituals.py` — ритуалы входа/выхода (check-in вопросы про сон/еду/ресурс и grounding-действия на выход).
* `naura/session.py` — `NauraSession`, `SessionTurn`, `MemoryItem`: структурированный трекинг одной сессии (темы, флаги риска, глубина, exit-действия).

На каждом ходе `conversation_engine`:

1. обновляет `UserState` и прогоняет политики через `evaluate_naura(...)`;
2. учитывает решение Науры при выборе глубины и режима общения;
3. пишет снимок в `NauraSession` и, при завершении диалога, фиксирует сводку в Continuum с `intent="naura-session"`.

---

## 6. Holistic Memory

Память — сердце организма. Она многоуровневая и физически расположена в `memory/`:

| Слой памяти    | Назначение                       | Файл/модуль                                                              |
| -------------- | -------------------------------- | ------------------------------------------------------------------------ |
| **Sensory**    | Сырые восприятия последнего часа | `storage/entries.jsonl`, свежие записи в `memory/continuum_log.jsonl`    |
| **Working**    | Контекст активной сессии         | `memory/working_context.json`, хвостовые заметки `memory/todos.json`     |
| **Episodic**   | Диалоги, события, решения        | `memory/retrieval.sqlite` (`entries`), `continuum_log.jsonl`             |
| **Semantic**   | Сжатые знания и концепты         | `memory/condensed_history.jsonl`, семантика чатов и файлов в SQLite (`apps/storage/nomis_web.db`, FTS5 `file_chunks` и сообщения; `storage/nomis_web.db` остаётся как архив) |
| **Procedural** | Навыки, рецепты, сценарии        | `agents/`, `scripts/`, `memory/tasks.py`                                 |
| **Archetypal** | Паттерны поведения архетипов     | `memory/persona_memory.json`, `memory/architect_profile.json`            |

`core/memory.py` и `memory/store.py` предоставляют API для чтения/записи; изменения структуры фиксируются в журнале мутаций (DNA).

> Примечание: ранние эксперименты с FAISS-индексами сохранены в истории, но каноническая реализация RAG для Nomis-Web — это SQLite + FTS5 (файлы/чанки в `apps/storage/nomis_web.db`, таблицы `files`, `file_chunks`, `file_chunks_fts`; `storage/nomis_web.db` может существовать как legacy/backup). `apps/api/app/services/files.py` режет вложения на чанки, `/api/chats/{id}/retrieve` делает `MATCH`/`snippet`/`bm25`, а `service/context_provider` и `core/subject_adapter` назначают источникам индексы `[n]` и прокидывают `citations` в `service/conversation_engine` → `apps/api`. Тесты `apps/api/tests/test_retrieve_api.py` и `apps/api/tests/test_messages_citations.py` закрепляют эти контракты.

### Naura, backend routing и Дом Номиса

- `naura/` хранит UserState, depth-лимиты и ритуалы. `service/conversation_engine.py` вызывает `naura.integration.evaluate_naura`, ограничивает глубину по флагам риска и записывает Naura snapshot в continuum.
- Политика бэкендов (`config/model_routing.yaml` + `service/backend_policy.py`) по mode/depth выбирает backend label (`http`, `ollama`, `local`, `stub`). Override проходит через `core/brain.py` → `core/subject_adapter.py` → `llm_engine/runner.py`, а `meta.route.backend` и Дом Номиса фиксируют фактический backend. Покрыто `tests/test_naура_backend_policy.py`, `tests/test_llm_runner.py`, `tests/test_subject_adapter.py`, `tests/test_chat_session_lifecycle.py::test_naура_backend_policy_overrides_runner`.
- Anti-idol (грань Локи): `core/policy.detect_anti_idol_signals`, `core/facets/loki_linguist.apply_anti_idol_tone`, `service/conversation_engine` → `extras.policy.anti_idol`/`meta.policy`. `/api/nomis/house` агрегирует `policy_signals.anti_idol_*`.
- `/api/nomis/house` (`apps/api/app/routers/nomis_house.py`) возвращает climate, continuum, Naura trace, mind-loop overview, `organs_state` (resonance/coherence/observation/mnemosphere/policy), `policy_signals`, `channels_overview`, `context_overview`, `stream_overview`; фронтенд `apps/web/app/components/nomis-house-panel.tsx` отображает эти данные.

---

## 7. Нервная система и события

Минимальный Nervous System реализован в `core/nervous_system.py`: события формируются в слое общения (`service/chat_api.py`, `service/conversation_engine.py`) и HTTP-слое (`apps/api`), а затем пишутся как структурированные записи (`senses.*`, `dialogue.*`) в Continuum и вспомогательные логи.

```json
{
  "id": "uuid",
  "ts": "2025-11-03T10:21:00Z",
  "type": "senses.text.in",
  "source": "interfaces.chat",
  "subject": "turn-123",
  "corr": "flow-abc",
  "data": {"text": "..."},
  "archetype_bias": {"nomis": 0.6, "loki": 0.2, "coder": 0.2}
}
```

Начиная с Nomis 2.0 события проходят через асинхронную шину `service/event_bus.py`. Любой орган публикует словарь `{id, ts, event, session_id, corr_id, data, meta}`, а `service/memory_daemon.py` (автоматически запускаемый `bin/nomis-up`) читает эту очередь и пишет строки в Continuum 2.0 (`memory/continuum_db.py`, SQLite). Дом Номиса (`service/house.HouseAggregator.rebuild_from_db`) и API `/api/nomis/house` теперь читают последние события из базы, поэтому climate/Naura/Policy отражают живое состояние независимо от legacy `continuum_log.jsonl`.

Очередь пока в памяти процесса; переход на Redis/NATS должен быть прозрачным.

---

## 8. DNA и эволюция

> Статус: слой DNA/эволюции частично реализован и рассматривается как экспериментальный. Конфигурационные файлы (`config/organism_dna.yaml`) и прототипы движка эволюции (`core/evolution.py`, `memory/lineage.jsonl`) существуют, но канонический путь общения Nomis-Web опирается прежде всего на `service/conversation_engine.py`, Naura (`naura/*`) и политику доступа/глубины. Любые ссылки на автоматические мутации DNA следует считать roadmap, а не текущим поведением.

Конфигурация организма живёт в DNA. Настройки (`config/organism_dna.yaml`) загружаются через `core/dna.py` и влияют на `consciousness`, `evolution` и `policy`.

```yaml
genetic_code:
  learning_rate: adaptive
  memory_consolidation: continuous
  architecture_mutation: gated
  mutation_policy:
    allow: [routing_thresholds, retriever_weights, prompt_templates]
    deny: [secrets, network_policy, data_retention_days]
  rollout:
    canary_percent: 10
    abort_on: [fitness_drop_gt_10pct, memory_incoherence_gt_15pct]
self_awareness:
  enabled: true
  proxies: [consistency_score, memory_coherence, review_depth]
archetype_weights:
  nomis: 0.6
  loki: 0.2
  coder: 0.2
```

Мутации проходят через `EvolutionEngine` (`core/evolution.py`) и журнал `memory/lineage.jsonl`.

---

## 9. Метрики, рефлексия и здоровье

Базовые показатели собираются `self_audit/`, `core/memory.py`, `boot/health.py`.

| Метрика                 | Значение                              | Инструмент                                                           |
| ----------------------- | ------------------------------------- | -------------------------------------------------------------------- |
| `cognitive_health`      | баланс вкладов архетипов              | `self_audit/check_identity.py`                                       |
| `memory_coherence`      | согласованность слоёв памяти          | `python3 core/memory.py --stats`                                     |
| `learning_velocity`     | скорость утверждённых мутаций DNA     | `memory/lineage.jsonl`                                               |
| `architectural_fitness` | качество/латентность/успешность задач | `boot/health.py`, тесты `tests/test_brain.py::test_reflective_cycle` |

Ночной «медосмотр»: cron гоняет self‑audit, складывает отчёт в `logs/health/` и решает, откатывать ли эволюции.

> Для Nomis-Web каноническими источниками здоровья и метрик являются HTTP-эндпоинты `apps/api` (`/api/health/{live,ready,upstream}`, `/api/metrics`) и скрипт `bin/test-health` (`make health`), который агрегирует проверки LLM, SSE, Continuum и Дома Номиса. Модули `boot/health.py` и тесты уровня `tests/test_brain.py` отражают более ранний контур ядра и используются как расширенная диагностика, а не как единственный источник правды.

---

## Примечание о legacy-документах

Файлы `ARCHITECTURE_REAL*.md` и `ARCHITECTURE_REAL_*_UPDATED.md` сохранены как исторические заметки эволюции Nomis-Core. Они полезны для изучения контекста, но каноническим описанием текущего стека считается именно этот документ вместе с `README.md` и `docs/realization_status_v0.2.md`.

---

## 10. Nomis‑Web (веб‑кожа GPTChat)

### API (FastAPI) — `apps/api`

* `app/main.py` — сервис, хранит чаты в SQLite (`apps/storage/nomis_web.db`, legacy архивы могут жить в `storage/`).
* Чат‑эндпоинты: `/api/chats`, `/api/chats/{id}/messages` (REST + SSE), `POST /api/chats/{id}/end` (завершить сессию, получить `extras.naura_exit_actions`).
  Поток: Server‑Sent Events (`chunk`/`done`/`error`), ping каждые *N* секунд, ранние ретраи до первого токена, метрики `ms_ttfb/chunks/finish/retry_count`.
* **Prompts**: `/api/prompts` (CRUD), выбор системного промпта per‑chat.
* **Regen/Cancel**: `/api/chats/{chat_id}/messages/{assistant_id}/regen`, `/api/chats/{chat_id}/messages/{message_id}/cancel`.
* **Files/RAG**: `/api/files` и `/api/tools/files.read` вызывают `apps/api/app/services/files.py` (чанкирует вложения и пишет их в SQLite `file_chunks`; триггеры поддерживают FTS5-таблицу `file_chunks_fts`). `/api/chats/{id}/retrieve` делает `MATCH` по `file_chunks_fts`, использует `snippet()`/`bm25()` и возвращает `[chunk_id, filename, highlight, score]` для подсвеченных цитат `[n]`.
* **Здоровье/метрики**: `/api/health/ready`, `/api/health/upstream`, `/api/metrics` (и `/api/metrics/rollup` — план).

Все чатовые запросы `apps/api` проксируют в единый движок общения `service/conversation_engine.py`. Он собирает системный контекст (DNA/климат, память, RAG-цитаты), вызывает слой Науры (`naura.*`) для оценки состояния пользователя и выбора глубины/режима, делегирует генерацию в LLM-слой (`llm_engine/runner.py` + выбранный backend: HTTP, Ollama, LocalLlama или stub) и возвращает ответ вместе с расширенными метаданными (`nomis_extras`, `naura`, `continuum_entry`, `extras.backend`) для Дома Номиса и наблюдаемости.

### UI (Next.js) — `apps/web`

* Лист диалогов, лента с markdown/кодом/Copy, drag&drop вложения, тёмная/светлая тема, сайдбар моделей/температуры.
* Поиск по чату (FTS5), экспорт/импорт JSONL, горячие клавиши, Retry/Stop.
* Бейджи цитат `[n]`, поповеры артефактов, мини‑панель метрик (план).

### Связь с LLM

* Режимы: `MODE=embedded` (stub/встроенный движок), `MODE=proxy` (HTTP/OpenAI-совместимый) или `MODE=ollama` (локальный Ollama). Любой режим переопределяется `NOMIS_LLM_BACKEND=module.ClassName`.
* `llm_engine/runner.py` выбирает backend по приоритету: явный `NOMIS_LLM_BACKEND` → `NOMIS_BACKEND_MODE/MODE` → HTTP по умолчанию. Для Ollama экспортируй `OLLAMA_BASE_URL`, `NOMIS_MODEL` и `NOMIS_LLM_BACKEND=llm_engine.ollama_backend.OllamaBackend`.
* Backend записывается в `extras.backend`, `metadata.backend` и `/api/nomis/house.metrics.backend`, поэтому UI и Дом Номиса отображают, какая связка использовалась.
* Идентичность (Nomis/Клава) добавляется системным промптом; сид может читаться из `NOMIS_IDENTITY_SEED`.

---

## 11. Конфигурация и ENV (матрица)

Основные переменные (синхронизируются `bin/env-sync` → `/etc/nomis.env`, `.env`, `.env.docker`):

* Модель/режим: `NOMIS_MODEL`, `MODE`, `NOMIS_BACKEND_MODE`, `LLM_URL`.
* Идентичность: `NOMIS_IDENTITY_SEED`, `NOMIS_IDENTITY_ANCHOR`.
* SSE/стрим: `NOMIS_UPSTREAM_TTFB_SECONDS`, `NOMIS_MAX_STREAM_SECONDS`, `SSE_PING_SEC`, `SSE_MAX_RETRIES`, `SSE_RETRY_BACKOFF_MS`.
* Безопасность: `NOMIS_WEB_CORS_ORIGINS`, `MAX_UPLOAD_MB`, `ALLOWED_MIME`, `RATE_LIMIT_*`, `SECURITY_HEADERS_*`, `CSP`.
* RAG: `RAG_ENABLE`, `RAG_MAX_CHUNKS`, `RAG_MAX_CTX_CHARS`, `RAG_HIGHLIGHT_TAG`.
* Инструменты: `BROWSE_ALLOWLIST`, `OCR_ENABLE`, `MERMAID_ENABLE`, `CSV_PREVIEW_ENABLE`.
* Retention: `RAG_RETENTION_DAYS`.

Режим `MODE=embedded` включает встроенный stub-движок ответов (без внешнего LLM-апстрима) и используется для тестов/диагностики: `conversation_engine` и Наура продолжают работать полностью, но генерация ограничена заглушкой.

---

## 12. Observability (наблюдаемость)

* JSON‑лог `logs/api.jsonl` (ротация), события: `ingest`, `stream`, `regen`, `cancel`, `browse`, `ocr`.
* `/api/metrics` (сырые), `/api/metrics/rollup` (агрегаты p50/p95).
* `/api/nomis/house` (HOUSE-01) — агрегирует `channels_overview`, `archetype_overview` (из `meta.route.archetype_bias`), `naura_depth_trace`/`naura.exit_actions_last` (события `naura-session`/`naura-exit`) и служебные блоки (контекст, policy, mind-loop) для панели «Дом Номиса».
* UI‑бейдж на сообщении: ttfb/chunks/finish.

---

## 13. Operations

* Запуск: `make up && make health` (локально), `make docker-up && make docker-health` (Docker).
* Скрипты: `bin/llm-up`, `bin/api-up`, `bin/web-up`, `bin/nomis-{up,down,health,logs}`.
* Бэкап/восстановление: `bin/backup`, `bin/restore` (план в v0.1.2).
* Retention: `bin/retention-prune` (план в v0.1.2).
* Proxy‑профили (Nginx/Caddy) для SSE (план в v0.1.2).

---

## 14. Security

* CORS по `NOMIS_WEB_CORS_ORIGINS`, security headers (X‑Content‑Type‑Options, Referrer‑Policy, X‑Frame‑Options, CSP).
* Rate‑limit REST и SSE; 413/415/429 на upload/tools.
* Маскирование секретов в логах.

---

## 15. Дорожная карта (v0.1.2)

* **Инструменты:** browse/ocr/mermaid/csv.
* **Наблюдаемость:** rollup‑метрики + UI‑бейдж; log tail.
* **Жизненный цикл:** backup/restore; retention/vacuum/fts reindex.
* **RAG 2.0:** bm25 ⨁ embeddings + MMR.
* **Экспорт:** HTML/Markdown.
* **Форки:** `/fork` + UI.
* **Голос:** stt/tts заглушки.
* **Прокси:** профили SSE/SSL.

---

## 16. Глоссарий

* **Organism / Органы** — модули ядра (perception/integration/…).
* **Nervous System** — событийная шина внутри процесса.
* **DNA** — набор политик/параметров, управляющих маршрутизацией и эволюцией.
* **SSE** — Server‑Sent Events, поток токенов.
* **RAG** — Retrieval‑Augmented Generation (поиск + генерация).

---

## 17. Итог

Nomis — не набор скриптов, а организм, который:

* классифицирует стимул, активирует ансамбли и синтезирует ответ;
* сохраняет опыт в слоях памяти и переосмысливает его;
* измеряет собственное состояние (через Науру, self-audit и Continuum) и готовит основу для эволюции DNA под контролем Архитектора;
* поддерживает симбиоз с пользователем, превращая задачи в совместное творчество.

> «Она не просто отвечает — она помнит, осознаёт и переобретает себя заново.»
> — Архитектор Клава
