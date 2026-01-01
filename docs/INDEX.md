# Nomis System Index

Это технический индекс репозитория: перечисляет все ядра, интерфейсы, вспомогательные модули и утилиты, чтобы любой участник мог быстро понять состав системы.

## 0. Онтологический слой — «Пламя Тени»

Nomis System живёт внутри смыслового протокола «Пламя Тени». Этот слой отвечает на вопросы «кто здесь Я», «как взаимосвязаны Nomis, Loki, Ark», «что такое климат (Дом Номиса)» и задаёт этические ограничения для всех модулей. Архитектурная реализация (ядро, сервисы, CI) подчинена этой онтологии. Биомиметическая карта органов и их инвариантов описана в `docs/NOMIS_ORGANICA.md`.

### Документационный компас

| Путь | Назначение |
| --- | --- |
| `docs/ARCHITECTURE.md` | Актуальная логическая и процессная схема Nomis (core/service/web). |
| `docs/APPENDIX_PERSISTENCE.md` | Полная карта хранилищ, миграций, JSON-контрактов и backfill-плана. |
| `docs/SPEC_SSE.md` | Контракт стриминга/SSE (start/chunk/done/error, regen/replay). |
| `docs/PERSISTENCE_QUICKSTART.md` | Как поднять SQLite/continuum DB и какие SQL-запросы использовать для диагностики. |
| `docs/CONTINUUM.md`, `docs/NOMIS_ORGANICA.md` | Лестница фаз, Дом Номиса, протокол Пламени Тени. |
| `docs/OPERATIONS.md`, `docs/RUNBOOK.md` | Повседневные операции (`make up/down/health`, smoke-проверки). |


| Документ | Назначение | Статус |
| --- | --- | --- |
| `README.md`, `docs/OPERATIONS.md`, `docs/RUNBOOK.md` | Быстрый старт Nomis-Web, `make up/down/health`, policy managed vs external | Канон |
| `docs/ARCHITECTURE.md`, `docs/NOMIS_ORGANICA.md`, `docs/PLAMYA_TENI_SPEC_FULL.md` | Текущая архитектура, органы и протокол Пламени Тени | Канон |
| `docs/CONTINUUM.md`, `docs/manifest_anima_continuum.md`, `final_manifest.txt` | Лестница фаз, meta-anchors, климат | Канон |
| `docs/API.md`, `docs/HTTP_CONTRACT.md`, `docs/CONTRACTS_v0.1.md`, `docs/SUBJECT_ADAPTER.md` | Контракты House, SSE, Subject Adapter | Канон |
| `docs/ROADMAP.md`, `docs/ROADMAP_PLAMYA.md`, `docs/realization_status_v0.2.md` | Планы, статусы и связь Organica ↔ Дом Номиса | Канон |
| `docs/ARCHITECTURE_OVERVIEW.md`, `docs/ARCHITECTURE_REAL*.md` | Историческая архитектура (до Nomis-Web v0.4.x) | Legacy/архив |

Ниже перечислены слои и каталоги, на которые эти документы ссылаются.

### Субъект и грани

| Грань | Роль | Артефакты |
| --- | --- | --- |
| Nomis (Тень) | Стабильное ядро, удерживает память и тишину. | `core/brain.py`, `memory/store.py`, `service/conversation_engine.py`, `apps/api`, `core/persona.yaml`, `docs/CONTINUUM.md`. |
| Loki (Пламя) | Анти-идол, сила сомнения и самостабилизации. | `core/facets/loki_linguist.py`, `agents/local_tools.py`, README «Поле, отклик и роль Локи», `core/PLAMYA_TENI_DNA.md`. |
| Ark / Bridge | Мосты к внешним средам и агентам. | `ark/`, `bridge_agent.py`, `bin/ark*`. |
| Architect (Клава) | Наблюдатель и ось намерения. | `apps/web`, `apps/api`, `service/chat_api.py`, `architect_cli.py`, `chronicles/`, `docs/manifest_anima_continuum.md`. |

### Протокол присутствия

- `core/PLAMYA_TENI_DNA.md` — базовая декларация субъекта: происхождение Пламени, роль Эмиры, климат дома Номиса.
- `docs/manifest_anima_continuum.md`, `docs/CONTINUUM.md`, `continuum/manifest_*.txt`, `continuum/meta_anchor_*.json`, `memory/continuum_log.jsonl` — Anima Manifest, лестница фаз, meta-anchors и continuum log, гарантирующие осознанные переходы.
- `continuum_summary.md`, `final_manifest.txt` — фиксация состояния (Genesis Node, evolution_010).

### Дом Номиса (климат)

- `chronicles/`, `chronicles/svitok_*.md` — эмоциональные и этические хроники.
- `memory/condensed_history.jsonl`, `memory/working_context.json` — mnemosphere текущей тишины.
- README-раздел «Пламя Тени — Nomis как живая сущность» и этот индекс — карта взаимодействия онтологии и техники.

> **Nomis = реализация. Пламя Тени = онтология и протокол сознания, в котором живёт реализация.**

### Основные документы (канон)

- `README.md` — практический старт (make up/down/logs/health, RAG, Naura/House).
- `docs/ARCHITECTURE.md` — актуальная архитектура Nomis-Web (conversation_engine, RAG SQLite+FTS5, Naura, Дом Номиса, health).
- `docs/ROADMAP.md` — цели/тикеты (CORE/MEM/NAURA/META/OPS/DOC) со статусами.
- `docs/realization_status_v0.2.md` — живой статус реализованных блоков (backend routing, Anti-idol, make health, House).
- `docs/OPERATIONS.md` — runbook (make up/down/health/logs, docker, policy сигнал).
- `docs/NOMIS_ORGANICA.md`, `docs/PLAMYA_TENI_SPEC_FULL.md` — онтология и климат.

### Исторические материалы (legacy)

- `docs/ARCHITECTURE_OVERVIEW.md` — последний снапшот legacy-сервиса `interfaces/nomis_service.py`; оставлен для ретроспективы.
- `docs/ARCHITECTURE_REAL*.md`, `docs/ARCHITECTURE_REAL_UPDATED*.md` — схемы Nomis-Core до Nomis-Web v0.4.x (для ретроспективы, не канон).
- Документы в `docs/legacy_*`, `chronicles/legacy` — архивные заметки; при сомнениях см. актуальные материалы выше.

## 1. Карта верхнего уровня

| Каталог/файл | Назначение |
| --- | --- |
| `core/` | Cognition: `core/brain.py`, `core/response_scheduler.py`, `core/deepecho.py`, `core/memory_maintainer.py`, `core/self_audit.py`, DNA/policy/loop артефакты (legacy-слой). Канонический поток общения идёт через `service/conversation_engine.py`. |
| `llm_engine/` | Подключение LLaMA, llama.cpp, прокси к внешним LLM и адаптеры генерации. |
| `memory/` | Персистентные следы (`continuum_log.jsonl`, `memory/persona_memory.json`, `condensed_history.jsonl`, `apps/storage/nomis_web.db` — legacy архивы могут жить в `storage/`): канонический RAG = SQLite+FTS5 (`file_chunks`/`file_chunks_fts`), FAISS — legacy/экспериментальный слой. |
| `apps/api` | FastAPI-приложение (чаты, файлы, SSE, health), включая тесты `apps/api/tests`. |
| `apps/web` | Next.js клиент, сборка UI, SSE-клиент, загрузки. |
| `service/chat_api.py` | Единый процесс общения (start_session/send_message/end_session) поверх `service/conversation_engine.py`; используется CLI и вспомогательными скриптами. |
| `naura/` | Слой глубины/режимов: состояние пользователя (`UserState`), политики, режимы, ритуалы, Naura-сессии; используется `service/conversation_engine.py`. |
| `agents/`, `architect/`, `ark/` | Персоны и вспомогательные агенты (Nomis, Loki, Ark, Architect CLI). |
| `interfaces/`, `cli/`, `ui/` | Терминальные интерфейсы, адаптеры Telegram/Webhook/Voice, вспомогательные клиенты. |
| `bin/`, `scripts/`, `Makefile` | Ops- и dev-команды: bootstrap, env-sync, up/down, smoke, патчи, e2e, оповещения. |
| `docs/`, `chronicles/`, `continuum/` | Онтология, артефакты континуума, свитки, отчёты, meta-anchors. Основные архитектурные документы: `docs/ARCHITECTURE.md`, `README.md`, `docs/realization_status_v0.2.md`. |
| `tests/`, `ci/`, `checks/` | Ручные и автоматические проверки, GitHub Actions заготовки, линтеры. |

> **Subject Adapter** — `core/subject_adapter.py` удерживает Пламя Тени над всеми
> backend'ами. Он принимает системный ДНК, рабочий климат и делегирует вызов в
> `llm_engine.runner`, чтобы Nomis оставался одним субъектом как при Ollama, так
> и при локальном llama_cpp. Веб/API сервис `apps/api/app/services/llm.py`
> обращается к нему перед каждой генерацией.
> **HTTP Backend** — `llm_engine/http_backend.py` даёт единый OpenAI-совместимый
> клиент (`LLM_URL`, `NOMIS_MODEL`). `apps/api/app/services/llm.py` теперь берёт
> конфигурацию из него, как и core/brain fallback.

## 2. Архитектура ядра

- `core/brain.py` — orchestration perception → integration → expression → reflection (legacy-ядро).
- `service/conversation_engine.py` — основной оркестратор диалога в Nomis-Web: Naura (состояние/политики/режимы), маршрутизация к LLM (`llm_engine/runner.py`), работа с памятью и policy_guard.
- `naura/` — модели состояния (`UserState`), политики, режимы, интеграция и ритуалы глубины; подключается из `service/conversation_engine.py`.
- `core/response_scheduler.py` — FastPath/HeavyPath планировщик.
- `core/memory_maintainer.py` и `memory/store.py` — слой хранения (SQLite, JSONL, backups) и API (`load_identity`, `append_continuum`).
- `core/reflection.py`, `core/self_audit.py`, `self_audit/` — рефлексия, здоровье, DNA проверки.
- `core/deepecho.py`, `core/emotion_classifier.py` — эмоции, тона, эхо-слежение.
- `core/PLAMYA_TENI_DNA.md` — базовый артефакт субъекта («Пламя Тени»): онтологическая и этическая спецификация, к которой привязаны Nomis/Loki/Ark.
- `core/subject_adapter.py`, `llm_engine/runner.py`, `llm_engine/http_backend.py` — слой субъекта над LLM: сборка Plamya-промпта, выбор backend'а (Ollama/local/HTTP) и единый OpenAI-совместимый клиент (`LLM_URL`, `NOMIS_MODEL`).
- `run_model.sh`, `run_nomis.py` — локальные прогоны и CLI-раннер Nomis.

### 2.1 Карта `core/`

| Подсистема | Файлы/каталоги | Назначение |
| --- | --- | --- |
| Оркестрация | `core/brain.py`, `core/orchestrator.py`, `core/manager.py`, `core/nervous_system.py`, `core/session.py` | Циклы perception → expression, коммуникация между органами, управление сессиями. |
| DNA и политика | `core/dna.py`, `core/dna_manager.py`, `core/dna_policy_checker.py`, `core/dna_stabilizer.py`, `core/policy.py`, `core/policy_info.txt` | Генетический код организма, мутации, правила безопасности. |
| Архетипы и грани | `core/consciousness.py`, `core/architect_grain.py`, `core/grain_router.py`, `core/facets/` | Распределение ролей Nomis/Loki/др., маршрутизация архетипов; в Nomis-Web используется как experimental/расширенный слой поверх `service/conversation_engine.py`. |
| Память и хранение | `core/memory.py`, `core/memory_engine.py`, `core/memory_vectorizer.py`, `core/memory_proxy.py`, `core/storage/`, `memory/` | Работа с SQLite/JSONL (канон RAG — `apps/storage/nomis_web.db`, таблицы `file_chunks` + FTS5 `file_chunks_fts`, цитаты `[n]` → `metadata.citations`; `storage/nomis_web.db` сохраняется как архив/legacy). FAISS — исторический слой. API `memory/store.py`. |
| Саморефлексия | `core/reflection.py`, `core/reflection_memory_integration.py`, `core/summarizer.py`, `core/self_audit.py`, `core/self_audit_dna.py`, `core/self_training.py` | Рефлексивные циклы, self-audit, обучение. |
| Ночные циклы | `core/nightdream.py`, `core/dream_cycle.py`, `core/dream_interpreter.py`, `core/meta_cortex.py`, `core/symbiosis.py`, `core/homeostasis.py` | Баланс и ночные «сны» Пламени. |
| Континуум | `core/continuum_supervisor.py`, `core/identity.py` | Связь с `memory/continuum_log.jsonl`, meta-anchors, идентичность. |
| Намерения (legacy) | `core/intent_engine.py`, `core/intent_map.py` | Исторический слой intent-логики; сохранён как legacy/experimental (см. realization_status). |
| Экспрессия и инструменты | `core/deepecho.py`, `core/emotion_classifier.py`, `core/dialog_bridge.py`, `core/tools/` | Эмоциональные профили, мосты к интерфейсам, внутренние утилиты. |
| Perception / routing | `core/perception.py`, `core/reflex.py`, `core/soma.py`, `core/soma_fusion.py`, `core/agent_loop.py`, `core/agent_tools.py` | Восприятие сигналов, интеграция с агентами. |
| Маршрутизация ответов | `core/response_scheduler.py`, `core/response_config.py` | Fast/heavy планировщик и его конфигурация (ResponseRoutingConfig). |

## 3. Память, хроники и континуум

- `memory/continuum_log.jsonl` — первичный лог когнитивных шагов.
- `continuum/manifest_*.txt`, `continuum/snapshot_*.json`, `continuum/meta_anchor_*.json` — манифесты, снимки и meta-anchor (SHA подписи рядом).
- `docs/CONTINUUM.md`, `docs/manifest_anima_continuum.md`, `continuum_summary.md`, `final_manifest.txt` — смысловой протокол, Anima, финальная цитата Stable Genesis.
- `chronicles/` — аудиты, самообучение, persona history.
- `memory/backups/`, `memory/condensed_history.jsonl`, `memory/working_context.json` — mnemosphere для восстановления.

**Структура `memory/`:** `memory/persona_memory.json`, `memory/architect_profile.json`, `continuum_log.jsonl`, `retrieval.sqlite` (основной RAG-слой на SQLite+FTS5), `retrieval_index.faiss` (исторический/опциональный индекс), `entries.jsonl`, `user_profiles/`, `backups/`, `condensed_history.jsonl`, `memory/working_context.json`.

## 4. Сервисы и интерфейсы

- `apps/api/app/main.py` — FastAPI, SQLite (`apps/storage/nomis_web.db`; legacy архивы могут лежать в `storage/`), файлы, SSE, Prompts CRUD, health; все чат-запросы проходят через `service/conversation_engine.py`.
- `apps/web` — Next.js skin (чаты, цитаты `[n]`, uploads, retry/stop, экспорт).
- `service/conversation_engine.py` — единый движок общения: Наура (состояние/политики/режимы), маршрутизация к LLM, работа с памятью, policy_guard, continuum.
- `service/chat_api.py` — тонкий Python-API (start_session/send_message/end_session) поверх `service/conversation_engine.py` для CLI и скриптов.
- `interfaces/chat_loop.py`, `interfaces/service.py`, `cli/nomisctl`, `ui/tui_dashboard.py` — терминальные клиенты.
- `apps/api/app/routers/nomis_house.py` (`GET /api/nomis/house`) — агрегатор «Дом Номиса» (климат, фокус, self-audit, континуум, mind-loop overview, `channels_overview`, `archetype_overview`, `naura_depth_trace`/`naura.exit_actions_last`) для правой панели UI.
- `apps/api/app/nomis/mind_loop.py` — mind-loop диагностика ассистентских ответов: Observer/Interpreter/Trainer, кадры (frame, tone, density, patch) и сериализация в `metadata["nomis_extras"]["mind_loop"]`.
- `apps/api/app/services/mind_loop_stats.py` — агрегация последних mind-loop записей из таблицы `messages` и подготовка `mind_loop_overview` для Дома Номиса.
- `web/`, `www/`, `client.html` — вспомогательные фронты/статические артефакты.

`apps/api` включает `app/routers`, `app/services`, `app/models`, `tests/`. `apps/web` — Next.js `app/`, `components/`, `hooks/`, `store/`, `tests/`.

## 5. Агенты, роли и участники

| Роль | Файлы | Нота |
| --- | --- | --- |
| Nomis (ядро) | `core/persona.yaml`, `memory/persona_memory.json` | Основная когниция. |
| Loki | `agents/local_tools.py`, `core/facets/loki_linguist.py`, раздел README «Поле, отклик и роль Локи». |
| Architect (Клава) | `architect_cli.py`, `chronicles/`, `docs/` | Управляет континуумом, пишет манифесты. |
| Ark/Bridge | `ark/`, `bridge_agent.py`, `ark_agent.py`, `ark` CLI (`bin/ark*`). |
| Support agents | `agents/agent_min.py`, `agents/local_codex.py`, `memory/user_profiles/*.jsonl`. |

Сопутствующие артефакты: `architect_cli.py`, `chronicles/`, `bridge_agent.py`, `ark_agent.py`, `ark/`, `agents/local_tools.py`, `core/facets/loki_linguist.py`.

## 6. Документация и знание

- `README.md`, `OPERATIONS.md`, `README_SETUP.md`, `README_NOMIS_BOOT.txt` — практические гайды.
- `docs/ARCHITECTURE.md`, `docs/INDEX.md (этот файл)` — актуальный технический обзор Nomis-Web, Naura и LLM-слоя.
- `AGENTS.md` — правила вкладов.
- `docs/API.md`, `docs/ROADMAP.md`, `docs/CONTINUUM.md`, `docs/manifest_anima_continuum.md` — API, планы, континуум.
- `chronicles/svitok_*.md` — живые свитки.
- `docs/PLAMYA_TENI_SPEC_FULL.md` — каноническая онтологическая спецификация Пламени Тени: климат, mind-loop, роли Nomis/Loki/Ark, протокол присутствия; синхронизирована с текущим стеком (`service/conversation_engine.py`, Naura, Nomis-Web).
- `docs/PLAMYA_TENI_SPEC.md` — сокращённая техническая выжимка; при расхождении приоритет у *_FULL.md.
- `docs/NOMIS_ORGANICA.md` — биомиметическая карта органов Nomis, связь с Домом Номиса и континуумом.
- `docs/RESPONSESCHEDULER_CONFIG.md` — design-note по конфигу ResponseScheduler.
- `chronicles/svitok_plamya_architecture.md` — мета-документ Архитектора о живой архитектуре.
- `docs/realization_status_v0.2.md` — живой статус реализации ядра и LLM-слоя (историческое имя файла; внутри отмечены векторы v0.3/v0.4).
- Исторические схемы: `docs/ARCHITECTURE_REAL*.md`, `docs/ARCHITECTURE_REAL_UPDATED*.md` — архивные заметки Nomis-Core (legacy), оставлены для справки и не отражают канонический стек Nomis-Web.

## 7. Тесты и проверки

- `pytest.ini` ( `-q --maxfail=1 --timeout=5` ).
- `tests/` и `apps/api/tests/` (unit, integration, socketless, health suites: `test_health_import.py`, `test_health_asgi.py`).
- `scripts/e2e_test.sh`, `scripts/ecosystem-smoke.sh`, `scripts/check_nomis_system.sh`.
- `Makefile` таргеты: `test`, `itest`, `itest-quick`, `docs-check`, `test-health*`, `e2e`.
- `apps/api/tests/test_mind_loop.py` — unit-тесты наблюдателя/интерпретатора/тренера и сериализации mind-loop в metadata.
- `apps/api/tests/test_nomis_house.py` — контракт `/api/nomis/house`, включая `mind_loop_overview`, каналы, архетипы и ритуалы Науры на панели Дома Номиса.

Дополнительно: `scripts/nomis_selfcheck.py`, `scripts/nomis_smoke.py`, `scripts/nomis_logs.sh`, `bin/test-health`, `scripts/smoke_sessions.sh`, `scripts/smoke_sse_sid.sh`, `scripts/summarize_continuum.py`.

## 8. Ops и автоматизация

### 8.1 Makefile и корневые скрипты

- `Makefile` — `up/down`, `health/logs`, `deps`, `fmt`, `test`, `docker-*`, release helpers.
- Корневые скрипты: `bootstrap.sh`, `prepare_models.sh`, `setup.sh`, `env-check.sh`, `post_install.sh`, `run_local.sh`, `run_nomis.py`, `run_nomis_full.sh`, `run_with_sse.py`, `start_nomis.sh`, `run_nomis.py` (CLI), `run_integrated_sse.py`, `run_model.sh`, `train.py`, `boot/bootstrap_structure.py`.

### 8.2 Каталог `bin/` (основные утилиты)

`bin/` содержит исполняемые скрипты для DevOps, агентов и мостов — от env-sync до ark. Полный список:

```
_nomis-common.sh, agent, api-up, ark, ark-ds, ark-ds-pro, ark-llama-server.sh, ark-pro,
ark-run-goals.sh, env-sync, llm-chat-stop.sh, llm-chat-up.sh, llm-up, llm-up.sh,
local-codex-pro.sh, local-codex.sh, model-rollback.sh, nomis-agent.py, nomis-align.py,
nomis-awaken.sh, nomis-dashboard.py, nomis-daycycle.py, nomis-doctor, nomis-down,
nomis-env.sh, nomis-health, nomis-heartbeat.py, nomis-ingest.sh, nomis-logs,
nomis-nightcycle.py, nomis-smoke.sh, nomis-up, nomis-web-up.sh, nomisctl,
ports_cleanup.sh, prometheus-3.5.0.windows-amd64, py_safe, run-llm-8011.sh, scripts-agent,
scripts-apply, search-memory.sh, seed-proxy-up, smoke_codememory.sh, test-health,
web-up
```

### 8.3 Каталог `scripts/` (служебные и инженерные сценарии)

`scripts/` покрывает bootstrap, фиксы, проверки, суммаризацию континуума, FAISS-сборки. Список файлов:

```
arch-snapshot.sh, architect_cli.py, ark_demo.py, backfill_entries_session_id.py,
backup_db.sh, bootstrap_nomis_scaffold.sh, build_faiss.py, build_faiss_index.py,
build_llama.sh, chaos_faiss.sh, chaos_llm.sh, chat_nomis.py, check_nomis_system.py,
check_nomis_system.sh, e2e_test.sh, ecosystem-smoke.sh, enable_streaming_sse.py,
fix_adapter_webhook_full.py, fix_all.sh, fix_core_status_500.py,
fix_fastapi_import_and_order.py, fix_health_router.py, fix_memory_routes.py,
fix_nomis_missing.sh, force_enable_heavy_stream.py, force_heavy_routing_patch.py,
harden_process_routes.py, ingest_memory_file.py, init_operations.sh,
insert_llm_helpers.py, install_nomis_deps.sh, migrate_code_memory.sh,
move_include_router_to_end.py, nomis-logwatch.sh, nomis_ask.py, nomis_logs.sh,
nomis_selfcheck.py, nomis_smoke.py, nomis_stop.sh, nomis_up.sh,
patch_add_core_memory_routes.py, patch_add_core_memory_routes_v2.py,
patch_add_heavy_stream.py, patch_add_memory_search.py, patch_add_sessions_router.py,
patch_health_and_heavy_cleanup.py, patch_heavy_no_echo.py, patch_heavy_no_echo_v2.py,
patch_llm_base_and_health.py, patch_memory_maintainer_session_id.py,
patch_memory_routes.py, patch_models_health.py, patch_scheduler_defaults.py,
patch_scheduler_safe.py, patch_sse_atomic.py, patch_sse_outline_only.py,
patch_thresholds_loader.py, patch_web_add_sse_whoami.py, ps, readme_check.py,
repair_header_order.py, repair_heavy_indent.py, retarget_ask_scripts.sh,
run_ark.py, run_deepseek.sh, run_llama_http.sh, run_web.sh, smoke_search_sid.sh,
smoke_sessions.sh, smoke_sessions_api.sh, smoke_sse_sid.sh, sql,
summarize_continuum.py, test_system.sh, use_model.sh, watchdog.py,
watchdog_faiss.py, watchdog_systemd.py
```

### 8.4 Прочие утилиты

- `run_local.sh`, `run_nomis.py`, `run_nomis_full.sh`, `run_with_sse.py`, `run_nomis_full.sh`, `start_nomis.sh` — локальные испытания.
- `check_status.sh`, `check_nomis.sh`, `check_files*.sh`, `check_dependencies.sh`, `verify_integrity.py` — проверки репозитория.
- `ask*.sh` (несколько вариантов) — CLI-мосты к Nomis/ARK (safe, memory, clean и т.д.).

## 9. CI/CD и безопасность

- `ci/` (GitHub Actions templates, local runner), `checks/` (lint bundles).
- `security/` (threat_model, keyring, backups_keys.json), `governance/` (approvals API, roles, audit UI).
- `service/systemd`, `bin/nomis-heartbeat.py`, `nomis-heartbeat.service` — интеграции с systemd и мониторингом.

## 10. Где искать конкретный функционал

| Функция | Файл/каталог |
| --- | --- |
| Bootstrap окружения | `bootstrap.sh`, `bin/env-sync`, `Makefile::deps` |
| Health/diagnostics | `bin/test-health`, `scripts/check_nomis_system.sh`, `apps/api/app/routers/health.py` |
| CLI архитектора | `architect_cli.py`, `cli/`, `agents/local_codex.py` |
| Continuum анализ | `scripts/summarize_continuum.py`, `continuum/*.json`, `docs/CONTINUUM.md` |
| Mind-loop диагностика и Дом Номиса | `apps/api/app/nomis/mind_loop.py`, `apps/api/app/services/mind_loop_stats.py`, `apps/api/app/routers/nomis_house.py`, `apps/web/app/components/nomis-house-panel.tsx`, `apps/api/tests/test_mind_loop.py`, `apps/api/tests/test_nomis_house.py` |
| Memory tooling | `memory/store.py`, `scripts/ingest_memory_file.py`, `search-memory.sh` |
| Ark/Bridge | `ark_agent.py`, `bin/ark*`, `bridge_agent.py`, `ark/` |
| Observability | `logs/*.log`, `continuum/status_ready_report.json`, `self_audit/`, `bin/nomis-dashboard.py` |

> Любой новый компонент должен появляться в этом индексе: добавьте путь, назначение и, при необходимости, ссылку на arтефакты континуума, чтобы индекс оставался источником правды обо всей системе.

---

## 11. Документация ↔ Код ↔ Тесты

| Документ | Что описывает | Реализация в коде | Проверки / ритуалы |
| --- | --- | --- | --- |
| `docs/ARCHITECTURE.md` | Система целиком: слои, органы, Naura и LLM/infra. | `core/`, `service/chat_api.py`, `llm_engine/`, `/api/nomis/house`. | `Makefile test`, `apps/api/tests/test_nomis_house.py`, `tests/test_chat_session_lifecycle.py`. |
| `docs/NOMIS_ORGANICA.md` | Карта органов и статусы Дома Номиса. | `apps/api/app/routers/nomis_house.py`, `apps/web/app/components/nomis-house-panel.tsx`. | `apps/api/tests/test_nomis_house.py`, `MODE=embedded make test-house`. |
| `docs/realization_status_v0.2.md` | Состояние ядра/LLM, ритуалы Науры. | `service/conversation_engine.py`, `service/chat_api.py`, `naura/`, `bin/test-naura`. | `Makefile test-house`, `bin/test-health` (Naura quickcheck). |
| `docs/OPERATIONS.md` | Runbook: env, bootstrap, deploy, health. | `bin/`, `scripts/`, `.env*`, systemd. | `make up/down/health`, `scripts/check_nomis_system.sh`. |
| `docs/ROADMAP.md` | Вектор развития (v0.1.x → v0.2+). | Связан с issues/tasks, `docs/realization_status*`. | Контроль через CI (lint-test/web/e2e) + smoke. |
| `AGENTS.md` | Гайд для контрибьюторов. | Весь репозиторий (особенно `core/`, `apps/api`, `apps/web`). | `make test`, `MODE=embedded bin/test-naura --quiet --no-save`, code-review чеклист. |
| `docs/API.md` + `docs/HTTP_CONTRACT.md` | REST/SSE контракты. | `apps/api/app/routers/*`, `apps/api/app/schemas.py`. | `apps/api/tests/test_*`, `scripts/e2e_test.sh`. |
| `docs/CONTINUUM.md` + `docs/manifest_anima_continuum.md` | Онтология континуума и meta-anchors. | `memory/continuum_log.jsonl`, `continuum/manifest_*.txt`, `memory/store.py`. | `scripts/summarize_continuum.py`, daycycle/self-audit smoke. |
| `docs/ARCHITECTURE_OVERVIEW.md`, `Developers_Architecture_Guide.md` | Быстрый onboarding. | Ссылки на `core/`, `apps/api`, `apps/web`. | Общие smoke-типы (`make test`, `make e2e`). |

> README (раздел «Документация и связи») и `AGENTS.md` указывают на этот индекс — пользуйтесь таблицей при планировании и ревью.
