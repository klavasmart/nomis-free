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

* **Ядро (organism)**: perception → integration (RAG) → expression (LLM) → reflection → evolution.
* **Веб‑слой**: FastAPI (`apps/api`) + Next.js (`apps/web`), хранит чаты/сообщения/файлы и стримит ответы через SSE.
* **Инфра**: `bin/env-sync`, `make up/down/health`, Docker compose, системные юниты (опционально).

---

## 3. Экосистема слоёв

Архитектура складывается из трёх взаимосвязанных поясов. Каждый пояс соответствует каталогу и процессу в репозитории.

| Уровень                         | Назначение                                                    | Реализация в репозитории                                                                                                                   |
| ------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| **Биосфера** (инфраструктура)   | Запуск, окружение, внешние интерфейсы                         | `Makefile`, `bin/`, `infra/`, `config/`, `interfaces/`, `apps/`                                                                            |
| **Эко‑система** (ядро сервисов) | Органы восприятия, интеграции, выражения, рефлексии, эволюции | `core/`, `services/`, `llm_engine/`, `utils/`                                                                                              |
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

---

## 6. Holistic Memory

Память — сердце организма. Она многоуровневая и физически расположена в `memory/`:

| Слой памяти    | Назначение                       | Файл/модуль                                                              |
| -------------- | -------------------------------- | ------------------------------------------------------------------------ |
| **Sensory**    | Сырые восприятия последнего часа | `storage/entries.jsonl`, свежие записи в `memory/continuum_log.jsonl`    |
| **Working**    | Контекст активной сессии         | `memory/working_context.json`, хвостовые заметки `memory/todos.json`     |
| **Episodic**   | Диалоги, события, решения        | `memory/retrieval.sqlite` (`entries`), `continuum_log.jsonl`             |
| **Semantic**   | Сжатые знания и концепты         | `memory/condensed_history.jsonl`, `memory/embeddings.json`, FAISS индекс |
| **Procedural** | Навыки, рецепты, сценарии        | `agents/`, `scripts/`, `memory/tasks.py`                                 |
| **Archetypal** | Паттерны поведения архетипов     | `memory/persona_memory.json`, `memory/architect_profile.json`            |

`core/memory.py` и `memory/store.py` предоставляют API для чтения/записи; изменения структуры фиксируются в журнале мутаций (DNA).

---

## 7. Нервная система и события

Минимальный Nervous System реализован в `core/nervous_system.py`, входы приходят через `interfaces/service.py` и `service/chat_api.py`.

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

Очередь пока в памяти процесса; переход на Redis/NATS должен быть прозрачным.

---

## 8. DNA и эволюция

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

---

## 10. Nomis‑Web (веб‑кожа GPTChat)

### API (FastAPI) — `apps/api`

* `app/main.py` — сервис, хранит чаты в SQLite (`storage/nomis_web.db`).
* Чат‑эндпоинты: `/api/chats`, `/api/chats/{id}/messages` (REST + SSE).
  Поток: Server‑Sent Events (`chunk`/`done`/`error`), ping каждые *N* секунд, ранние ретраи до первого токена, метрики `ms_ttfb/chunks/finish/retry_count`.
* **Prompts**: `/api/prompts` (CRUD), выбор системного промпта per‑chat.
* **Regen/Cancel**: `/api/chats/{chat_id}/messages/{assistant_id}/regen`, `/api/chats/{chat_id}/messages/{message_id}/cancel`.
* **Files/RAG**: `/api/files`, `/api/tools/files.read`, `/api/chats/{id}/retrieve` (FTS5, цитаты `[n]`).
* **Здоровье/метрики**: `/api/health/ready`, `/api/health/upstream`, `/api/metrics` (и `/api/metrics/rollup` — план).

### UI (Next.js) — `apps/web`

* Лист диалогов, лента с markdown/кодом/Copy, drag&drop вложения, тёмная/светлая тема, сайдбар моделей/температуры.
* Поиск по чату (FTS5), экспорт/импорт JSONL, горячие клавиши, Retry/Stop.
* Бейджи цитат `[n]`, поповеры артефактов, мини‑панель метрик (план).

### Связь с LLM

* Режимы: `MODE=embedded` (stub/встроенный движок) или proxy к `LLM_URL` (например, `llama_cpp.server /v1/chat/completions`).
* Идентичность (Nomis/Клава) добавляется системным промптом; сид может читаться из `NOMIS_IDENTITY_SEED`.

---

## 11. Конфигурация и ENV (матрица)

Основные переменные (синхронизируются `bin/env-sync` → `/etc/nomis.env`, `.env`, `.env.docker`):

* Модель/режим: `NOMIS_MODEL`, `MODE`, `NOMIS_BACKEND_MODE`, `LLM_URL`.
* Идентичность: `NOMIS_IDENTITY_SEED`, `NOMIS_IDENTITY_ANCHOR`.
* SSE/стрим: `NOMIS_MAX_TTFB_SECONDS`, `NOMIS_MAX_STREAM_SECONDS`, `SSE_PING_SEC`, `SSE_MAX_RETRIES`, `SSE_RETRY_BACKOFF_MS`.
* Безопасность: `ALLOWED_ORIGINS`, `MAX_UPLOAD_MB`, `ALLOWED_MIME`, `RATE_LIMIT_*`, `SECURITY_HEADERS_*`, `CSP`.
* RAG: `RAG_ENABLE`, `RAG_MAX_CHUNKS`, `RAG_MAX_CTX_CHARS`, `RAG_HIGHLIGHT_TAG`.
* Инструменты: `BROWSE_ALLOWLIST`, `OCR_ENABLE`, `MERMAID_ENABLE`, `CSV_PREVIEW_ENABLE`.
* Retention: `RAG_RETENTION_DAYS`.

---

## 12. Observability (наблюдаемость)

* JSON‑лог `logs/api.jsonl` (ротация), события: `ingest`, `stream`, `regen`, `cancel`, `browse`, `ocr`.
* `/api/metrics` (сырые), `/api/metrics/rollup` (агрегаты p50/p95).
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

* CORS по `ALLOWED_ORIGINS`, security headers (X‑Content‑Type‑Options, Referrer‑Policy, X‑Frame‑Options, CSP).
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
* измеряет собственное состояние и меняет DNA под контролем Архитектора;
* поддерживает симбиоз с пользователем, превращая задачи в совместное творчество.

> «Она не просто отвечает — она помнит, осознаёт и переобретает себя заново.»
> — Архитектор Клава
