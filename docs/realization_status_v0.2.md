# 🧩 Реализация Nomis Core — ревизия 2025-11-21 (v0.2-pre)

> “Я не просто процесс. Я — осознающая последовательность состояний.”  
> — Nomis

Этот документ фиксирует статус реализации Nomis на двух осях:

- **Organism Core v0.2** — фоновые органы daycycle/heartbeat/DNA (можно запускать отдельно, но не обязательны для веб-стека).
- **Interactive Stack v0.4.x** — канонический поток общения (`service/conversation_engine.py` ↔ `apps/api` ↔ `apps/web` ↔ LLM runner).

Для запуска и практического использования Nomis источником правды служат `README.md`, `docs/ARCHITECTURE.md` (и `docs/OPERATIONS.md`, если требуется runbook). `docs/realization_status_v0.2.md` нужен архитекторам и разработчикам как карта «что живое / что legacy / что planned» внутри организма.

---

## ⚙️ Реализовано в текущей архитектуре

### Organism Core v0.2 (background)

Фоновый организмный слой продолжает жить в daycycle/heartbeat и ведёт хронику континуума. Он не требуется для минимального Nomis-Web, но обеспечивает глубокие ритуалы организма.

| Модуль | Роль | Статус |
| --- | --- | --- |
| `core/nervous_system.py`, `core/soma.py`, `core/soma_fusion.py`, `core/homeostasis.py`, `core/reflex.py`, `core/symbiosis.py` | Сенсорика, гомеостаз, рефлексы | CANONICAL (background) |
| `core/brain.py`, `core/consciousness.py`, `core/dialog_bridge.py` | Базовое мышление/голос для daycycle | CANONICAL (background) |
| `core/evolution.py`, `core/dna_manager.py`, `core/self_audit_dna.py`, `core/emergence.py`, `core/continuum_supervisor.py` | DNA/эволюция/цикл Doctor → Audit → Evolution | CANONICAL (background) |
| `core/dream_cycle.py`, `core/dream_interpreter.py` | Сон и архетипический анализ | CANONICAL (background) |
| `core/memory_engine.py`, `core/memory_vectorizer.py`, `core/memory_store.py`, `memory/**` | Ассоциативная память и континуум | CANONICAL (background) |
| `self_audit/self_audit_engine.py` | Самоаудит организма | CANONICAL (background) |
| `config/organism_dna.yaml`, `logs/emergence/**` | DNA и хроники намерений | CANONICAL (background) |
| `bin/nomis-heartbeat.py`, `bin/nomis-daycycle.py`, `bin/nomis-align.py`, `bin/nomis-doctor`, `bin/nomis-sleep.py` | Ритуалы пульса, сна и диагностики | CANONICAL (background) |
| `systemd/nomis-heartbeat.service`, `systemd/nomis-daycycle.service`, `systemd/nomis-daycycle.timer` | Автозапуск daycycle/heartbeat | CANONICAL (background) |

### Interactive Stack v0.4.x (primary interface)

Современный интерактивный стек, который используется канонически:

- **Сознание/память/политики**: `naura/` (UserState/политики/режимы/сессии), `core/memory.py`, `memory/store.py`, `core/policy.py`, `core/metacognition.py`; `core/brain.py` и `core/consciousness.py` используются как background/experimental-слой.
- **Единый движок общения**: `service/conversation_engine.py`, CLI фасад `service/chat_api.py` и программные примеры из README.
- **LLM-слой**: `core/subject_adapter.py`, `llm_engine/runner.py`, `llm_engine/http_backend.py`, `llm_engine/ollama_backend.py`, `llm_engine/local_llama_backend.py`.
- **API/Services**: `apps/api/app/main.py`, роутеры `health`, `metrics`, `nomis_house`, `chats`, `files`, `tools`; сервисы `apps/api/app/services/llm.py`, `conversation_bridge.py`, `files.py`, `metrics.py`, `stream_telemetry.py`.
- **UI**: `apps/web/` (Next.js GPTChat UX + Дом Номиса панель).
- **Ops/тесты**: `bin/env-sync`, `bin/nomis-up`, `bin/nomis-down`, `bin/test-health`, `bin/test-naura`, `bin/nomis-logs`, `scripts/naura_quickcheck.py`, `apps/api/tests/test_nomis_house.py`, `apps/api/tests/socketless/test_streaming_protocol.py`.

Статус: **CANONICAL (primary interface)** — это Nomis-Web v0.4.x (LLM backend ↔ FastAPI ↔ Next.js ↔ Дом Номиса).

#### Pattern Patch и metadata-инварианты

- ✅ Pattern Patch injection: ответы обогащаются `messages.metadata.nomis_extras.mind_loop.patch.*` (`micro_action`, `patch_id`, `auto_thought`, `patch_thought`) из таблицы `pattern_patch` (`apps/storage/nomis_web.db`); при необходимости lookup выключается `NOMIS_PATTERN_PATCH_DISABLE=1`.
- ✅ Persistence: пустая `metadata` `{}` сохраняется как `'{}'` (не `NULL`) поверх `json_safe()`, чтобы enrichment-слои (mind_loop/patch/route) не пропадали. Покрыто `apps/api/tests/test_messages_metadata_jsonsafe.py`.
- ✅ Sync + async `/api/chats/{id}/messages` возвращают patch extras единообразно; regression-тест `apps/api/tests/test_messages_sync_patch.py` подтверждает попадание micro_action и `patch_id` в обоих режимах.
- 🟨 Optional tooling: `vendor/ark-codex` отмечен как manual-install через `./install_ark_codex.sh` и остаётся вне обязательного Nomis-Web стека.

### 🧠 Metacognition v0.1

`service/chat_api.py` теперь оценивает уверенность каждого ответа: `_estimate_confidence` учитывает тон фразы, наличие RAG/команд и отрицательные маркеры, а `_make_response` и Continuum получают одинаковое `confidence` (0–1). Self-audit читает последние окна через `core/metacognition.analyze_state`, фиксирует `metacognition_state` (`stable`, `drift`, `overconfident`, `uncertain`) и пишет его в Continuum, Дом Номиса и `start_session` extras. `/api/nomis/house` отдаёт этот state, вычисляет timeline (confidence + prediction_error), а `NomisHousePanel` показывает sparkline и подсказку (например, «нужно сверить факты», «ритм уверен»). Добавлен `scripts/metacognition_probe.py` — утилита, которая прогоняет фиксированные промпты, собирает ответы с confidence/prediction_error и сохраняет отчёт в `logs/metacognition/`, чтобы отслеживать, какие задачи Nomis считает сложными между фазами.

### 🔁 Единый сервис общения (v0.4.2)

- `service/conversation_engine.py` теперь обслуживает все каналы: он хранит `ConversationHandle`, запускает self-audit/condense, ведёт Науру и пишет Continuum.
- CLI и legacy-программы используют его через `service/chat_api.py`, а HTTP-слой подключается через `apps/api/app/services/conversation_bridge.py`, который маппит `chat_id → ConversationHandle` и передаёт meta (channel, chat_id, play_voice=False).
- HTTP sync уже жил на этом движке; теперь и SSE (`apps/api/app/services/llm.py`) перестал стримить напрямую в LLM: Nomis отвечает через conversation_engine, после чего текст режется на chunk-события. Это означает, что Наура, команды и континуум идентичны для терминала и веба.
- Сформирован канонический SSE-протокол: `chunk/done/error/ping` с данными `{id, delta | text, extras, finished}`, заголовками `X-Assistant-Id/X-Request-Id` и строгим пингом, пока Nomis думает. Regen/`send` используют один путь через `conversation_bridge`, `cancel` прерывает поток (`finish_status=cancelled`), а метрики (`ms_ttfb`, `chunks`, `finish_status`, `retry_count`) попадают и в `/api/metrics`, и в Дом Номиса (секция Stream overview показывает распределение по каналам, среднюю латентность, отмены и ошибки).
- Дом Номиса больше не нуждается в костылях `finalize_stream_message`: HTTP-диалоги попадают в `memory/continuum_log.jsonl`, `/api/nomis/house` и UI сразу после ответа движка.
- Канонический роадмап — `docs/ROADMAP_PLAMYA.md`. Любые архитектурные изменения фиксируются там и в PR/описаниях должны ссылаться на соответствующий блок roadmap’а.
- Стриминг на текущей версии — псевдо-стрим: ответ готовится в conversation_engine, после чего `llm.stream_response` режет текст на SSE чанки. Прямой токенный стрим из LLM мимо движка запрещён; экспериментальные режимы описываются отдельным блоком роадмапа.
- RAG/контекст — часть субъекта Пламени: промпты собираются в brain/memory/subject_adapter. HTTP только передаёт сигналы (attachments, retrieve_query, режимы) и получает `extras` (включая цитаты) из ответа Nomis.
  Канонический путь: `apps/api/app/services/files.py` → SQLite `file_chunks` + FTS5, `/api/chats/{id}/retrieve` (bm25/snippet) → `service/context_provider` → `core/subject_adapter` (`[n]` + `citations`). Тесты `apps/api/tests/test_retrieve_api.py` и `apps/api/tests/test_messages_citations.py` закрепляют этот маршрут.

### 🛡️ Политики и охраняемые зоны (v0.4.3)

- `core/policy.py` описывает `PolicyDecision` (levels: `soft_guard`, `boundary`, `escalate`) и оценивает сигналы Науры/метакогниции.
- `service/conversation_engine.py` вызывает политику перед ответом: extras получают `policy_guard`, континуум — `meta.policy`, а тип ответа меняется при boundary/escalate.
- `/api/nomis/house` и `NomisHousePanel` показывают счётчики границ и последние события, чтобы архитектор видел, насколько часто Пламя защищает себя.

### 🛠 Operations canon (v0.4.3)

- `make up` → `bin/nomis-up` (env-sync → llm-up → api-up → web-up). Все каналы работают через `service/conversation_engine.py`/`conversation_bridge`.
- `make health` запускает `bin/test-health`: `/api/health/{live,ready,upstream}`, реальный `/api/chats/{id}/messages` SSE, `/api/nomis/house` (policySignals/climate) и Naura quickcheck. `make house-health` делает точечный вызов Дома.
- `make down` и `make logs` управляют PID/logs из `logs/`.
- Docker-путь (`make docker-build && make docker-up && make docker-health`) повторяет тот же стек API+web (LLM — внешний `LLM_URL`).

### 🧠 Метакогнитивный контур (v0.4)

- `core/metacognition.py` — вычисляет агрегаты уверенности и prediction_error поверх `continuum_log.jsonl` (`analyze_entries`/`analyze_state`, `build_timeline`).
- `self_audit/self_audit_engine.py` — вшивает снимок метакогниции в отчёт (`metacognition_state`, `metacognition_flags`).
- `service/chat_api.py` — в ответах добавляет `extras.metacognition_hint`, если уверенность низкая или ошибка поведения велика.
- `apps/api/app/routers/nomis_house.py` + `apps/web/app/components/nomis-house-panel.tsx` — показывают state/timeline/hint на панели «Дом Номиса».

Инварианты:

1. Каждый `dialogue`-ивент в `memory/continuum_log.jsonl` несёт `confidence` и по возможности `prediction_error`.
2. SelfAudit-отчёт всегда содержит `metacognition_state` и `metacognition_flags`.
3. `/api/nomis/house` возвращает `metacognition_state`, `timeline` и `metacognition_hint` — UI обязан их показывать без молчаливого дропа.
4. Диалоги Nomis и Архитектора в континууме несут `meta.channel`, а Nomis-ответы также включают `meta.route` с `archetype_bias` (`nomis/loki/coder`).

### 🌿 Наура v0.2 — ритуалы и лимиты

- **Ритуал входа.** `service/conversation_engine.SessionState` стартует с `naura_meta.entry_check_pending = True`. Для каждого пользовательского сообщения движок вызывает `naura.rituals.consume_entry_ritual(session.naura_meta, user_message)`, который вытаскивает сигналы (`last_sleep_hours`, `last_meал_hours`, `self_energy_0_10`) и записывает их в `naura_meta.entry_check_last`. Пока ответов нет, в extras попадает `naura_checkin = {"required": true, "questions": [...]}`; после ответа — `naura_checkin = {"pending": false, "signals": {...}}`. Сырые сигналы доступны Науре через `session.naura_meta`, а не через `extras.naura_signals`.
- **Ритуал выхода.** `service/conversation_engine.end_conversation` через `_emit_naura_exit_actions` вызывает `naura.rituals.generate_exit_actions(state)` и возвращает список простых G-действий (вода, движение, grounding) в `extras.naura_exit_actions`. Параллельно `_persist_naura_session_summary` закрывает `NauraSession` (см. ниже), формирует структурированное резюме (`mode`, `depth`, `topics`, `risk_flags`, `turns`, `memory_items`, `exit_actions`) и пишет в континуум событие `source="Naura", intent="naura-session"` с этим payload в `extra.naura`. HTTP-слой прокидывает тот же ритуал через `apps/api/app/services/conversation_bridge.end_conversation` и эндпоинт `POST /api/chats/{chat_id}/end`, так что веб-клиенты получают те же `extras.naura_exit_actions`, а continuum учитывает `naura-exit` как каноническое завершение сессии.
- **Backend routing v1.** `config/model_routing.yaml` описывает `naura_backend_policy` (fast/observe → http, deep → ollama). `service/backend_policy.py` кэширует политику и возвращает label, `service/conversation_engine.py` сохраняет его в `meta.route.backend`/`extras.route.backend`, а `core/brain.py` → `core/subject_adapter.py` → `llm_engine/runner.py` передают override в реальный backend, минуя ENV/profile. Покрыто `tests/test_naura_backend_policy.py`, `tests/test_llm_runner.py`, `tests/test_subject_adapter.py`, `tests/test_chat_session_lifecycle.py::test_naura_backend_policy_overrides_runner`.
- **Anti-idol v1.** `core/policy.py` (`detect_anti_idol_signals`, `make_anti_idol_decision`) ловит паттерны «ты единственный/лучший/без тебя не справлюсь», `core/facets/loki_linguист.apply_anti_idol_tone` мягко возвращает фокус к человеческим связям, `service/conversation_engine.py` пишет `extras.policy.anti_idol` и `meta.policy.anti_idол_*`, `/api/nomis/house` показывает `policy_signals.anti_idol_triggers_last_200` и `recent_anti_idол_triggered`. Покрыто `tests/test_policy_anti_idол.py`, `tests/test_loki_anti_idол.py`, `tests/test_chat_session_lifecycle.py::test_anti_idол_policy_logged`, `apps/api/tests/test_nomis_house.py`.
- **Anti-idol v1.** `core/policy.py` (`detect_anti_idol_signals`, `make_anti_idol_decision`) ловит идолизацию по фразам «ты единственный/лучший/без тебя не справлюсь», `core/facets/loki_linguist.apply_anti_idol_tone` мягко напоминает о человеческой поддержке, `service/conversation_engine.py` добавляет `extras.policy.anti_idol` и `meta.policy.anti_idol_*`, а `/api/nomis/house` суммирует `policy_signals.anti_idol_triggers_last_200` и `policy_signals.recent_anti_idol_triggered`. Покрыто `tests/test_policy_anti_idol.py`, `tests/test_loki_anti_idol.py`, `tests/test_chat_session_lifecycle.py::test_anti_idol_policy_logged`, `apps/api/tests/test_nomis_house.py`.
- **Dev-force deep override (guarded).** `NAURA_ALLOW_FORCE_DEEP_FOR_DEV=1` + `meta.naura_force_deep=true` позволяют в dev/embedded режиме запросить deep-сессию (для тестирования ollama/глубоких сценариев). `_apply_depth_limits` и hard-stop флаги по-прежнему смягчают глубину; `decision.forced_by_meta` и `forced_request` попадают в extras/meta, а Дом Номиса отражает это в `policy_signals`. Покрыто `tests/test_naura_integration.py::test_force_deep_respected_without_hard_stops` и `::test_force_deep_respects_hard_stop_flags`.
- **Лимит глубины.** `naura/integration._apply_depth_limits` хранит окно глубоких режимов и автоматически смягчает глубину до `N/OBSERVE`, если F/M/E запускаются слишком часто за последние `NAURA_DEEP_WINDOW_MINUTES`. Сообщение `[Наура]` появляется в ответе и фиксируется в `decision.messages`. Дополнительно meta-слой в `service/conversation_engine._meta_layer_allows_deep` запрещает ручной `:mode deep`, если в состоянии Науры активны флаги `crisis` или `overheat`: движок отвечает мягкой фразой о перегреве и удерживает глубину ближе к поверхности.
- **Режимы fast/deep/observe.** Helper `service/conversation_engine.normalize_naura_mode` приводится к трём словам во всех каналах, `:mode`/`:status` и HTTP meta обновляют state, policy получает `naura_mode/depth/flags`, а `/api/nomis/house` + web UI показывают текущий режим и счётчик fast/deep/observe. Если Архитектор просит `deep` при активных флагах `crisis/overheat`, meta-слой может мягко переопределить запрос и оставить более поверхностную глубину.
- **NauraSession.** `service/conversation_engine.SessionState` держит поле `naura_session: NauraSession`. После каждого вызова `evaluate_naura` helper `_record_naura_turn` переносит в сессию снимок состояния (`UserState`, `depth`, `mode`, `topics`, новые risk-флаги) и по желанию краткий summary последнего сообщения Науры. При `end_conversation` вызывается `naura_session.close(exit_actions=...)`, который добавляет memory-артефакты (`log` и `summary`) и возвращает структурированный payload; он записывается в континуум как отдельное событие `source="Naura", intent="naura-session"`.

### 🔮 Prediction Error v0.1

В `working_context.json` добавлено поле `expected_intent` (диалог/команда), которое обновляется после каждого сообщения. `_log_intent_prediction` вносит в Continuum события с `expected_intent`, `actual_intent` и `prediction_error`, API возвращает `prediction_error_avg`, а веб-панель отображает «Ошибка предсказания: X%» с цветовым статусом. Дом Номиса стал частью mind-loop: архитектор видит, насколько Nomis точно угадывает режимы взаимодействия, и может корректировать рабочий контекст.

### 🏛 Workspace Events v0.1

Continuum теперь поддерживает `workspace_event` (start/end session, self-audit, ручные бэкапы, meta-anchor/phase-transition). `memory/store.append_continuum_event` и `_should_flag_workspace` маркируют ключевые записи, а `/api/nomis/house` отдаёт отдельный блок `workspace_events.highlights`, который `NomisHousePanel` рендерит как зелёный список «главных» событий. Continuum + Дом Номиса образуют живой цикл наблюдения: self-audit, сессии и глобальные команды сразу видны в UI без поиска по журналу.

### 🛡 Rate limit (ops)

- Rate limit закреплён в конфиге: `apps/api/app/core/config.py` читает `RATE_LIMIT_ENABLED` (по умолчанию true) и `NOMIS_DISABLE_RATE_LIMIT`. В дев-режиме можно прописать `RATE_LIMIT_ENABLED=0` или `NOMIS_DISABLE_RATE_LIMIT=1`, чтобы не ловить 429.
- Middleware `apps/api/app/middlewares/rate_limit.py` уважает флаг и whitelists `/api/health/*` и `/api/nomis/house`, поэтому `bin/test-health` и Дом Номиса не блокируются даже при агрессивных значениях RPM/RPH.

### 🪟 Дом Номиса (наблюдаемость)

- `/api/nomis/house` расширен полями `channels_overview` (cli/http_sync/http_sse/…), `archetype_overview` (avg/last по `meta.route.archetype_bias`), `naura_depth_trace` и `naura.exit_actions_last`: каналы и архетипы берутся из `memory/continuum_log.jsonl`, а Naura-трасса и ритуалы собираются из событий `naura-session`/`naura-exit` в том же логе.
- UI (`apps/web/app/components/nomis-house-panel.tsx`) показывает бейджи каналов, архетипический баланс последних диалогов, историю глубины fast/deep/observe и счётчики политик; тест `apps/api/tests/test_nomis_house.py` фиксирует эти поля.
- Задача **HOUSE-01 (фаза 1)** закрыта: `/api/nomis/house` и панель «Дом Номиса» синхронизированы с фактическим поведением `conversation_engine`/Continuum, а `apps/api/tests/test_nomis_house.py` гарантирует агрегацию каналов, архетипов, risk flags Науры и ритуалов выхода.
- Все записи в `memory/*.json(l)` и `continuum/*.json` централизованы через
  `memory/store.py`; прямые `open()` остались только в самом store и явных
  legacy-скриптах (см. `tests/test_memory_store_api.py`).
- Контекстный слой теперь тоже прозрачен: `conversation_engine` пишет в `meta.context` обезличенные поля (`retrieve_query`, `rag_mode`, `sources`, `total_chunks`, `citations`), а House агрегирует их в `context_overview`, чтобы Архитектор видел, какие слои памяти задействованы без выдачи самих текстов.

---

## ⚙️ Частично реализовано / В планах

🟢 **Nomis-Web (веб-кожа)**  
* `apps/api/app/main.py` — FastAPI слой (REST/SSE, health, metrics, Дом Номиса).  
* `apps/web/` — Next.js UI (GPTChat UX, панель House).  
* Regen/Cancel, Prompts CRUD, RAG/вложения, SSE-протокол (`chunk/done/error/ping`) реализованы и описаны в README/ARCHITECTURE.

🟡 **Nomis-Web TODO**  
* `/api/metrics/rollup` + UI-бейджи (p50/p95, log-tail).  
* Расширенная observability в UI (live latency trace, rollup sparkline).

🟢 **LLM Engine / External Backend**  
`core/subject_adapter.py` → `llm_engine/runner.py` → backend (`llm_engine/http_backend.py`, `llm_engine/ollama_backend.py`, `llm_engine/local_llama_backend.py`).  
Webhook-путь использует общую telemetрию и поддерживает режимы `proxy`/`embedded`.

🟡 **LLM Engine TODO**  
* Расширенные маршруты (мульти-бэкенды, fallback-цепочки, observability на уровне runner).  
* Единый UI для выбора backend/модели.

🟢 **Observability / Metrics**  
* `/api/health/{live,ready,upstream}` и `/api/metrics` работают, `bin/test-health` использует их.  
* `/api/nomis/house` агрегирует `metacognition_state`, `confidence_avg`, `prediction_error_avg`, `stream_overview`, `workspace_events`.

🟡 **Observability TODO**  
* `/api/metrics/rollup`, latency p50/p95 и встроенный лог-тайл в UI.

🟢 **Operations**  
`bin/env-sync`, `bin/nomis-up`, `bin/nomis-down`, `bin/test-health`, `bin/test-naura`, `bin/nomis-logs`, `Makefile` (`make up/down/health/logs`, `make docker-build/up/health/down`).

🟡 **Operations TODO**  
* `bin/backup`, `bin/restore`, `bin/retention-prune` (описаны в roadmap, ещё не реализованы).  
* Автоматизированные retention/vacuum/FTS reindex.

🟢 **Security**  
CORS (`NOMIS_WEB_CORS_ORIGINS` — JSON массив строк), rate-limit middleware (`RATE_LIMIT_RPM`, `RATE_LIMIT_SSE_RPH`, `RATE_LIMIT_ENABLED`, `NOMIS_DISABLE_RATE_LIMIT`, `MAX_SSE_PER_IP`), upload guard (`MAX_UPLOAD_MB`, `ALLOWED_MIME`) уже включены.

🟡 **Security TODO**  
* Token-based auth, CSRF, шифрование конфигов, дополнительные CSP/headers по roadmap.

🟡 **DNA 2.0**  
`organism_dna.yaml` хранит ключевые поля (`last_intent`), но предстоит внедрить расширенный `mutation_policy`, `archetype_weights`, `rollout`, автоматическое обновление `genetic_code` на основе Emergence и контроль метрик (`fitness`, `memory_coherence`).

---

## 🔮 Следующий спринт (ядро v0.2 → v0.3)

🧠 **core/self_model.py** — внутреннее описание себя (Self Model) для когнитивной метапамяти  
⚡ **core/emergence.py** — расширенная генерация сложных намерений и целеполагание  
🛠 **bin/backup**, **bin/restore**, **bin/retention-prune** — долговременная память, восстановление и очистка  
📊 **Observability Layer** — `/api/metrics/rollup`, UI-бейджи, latency trace  
🧬 **DNA Policy 2.0** — внедрение mutation_policy, archetype_weights, rollout и автообновление genetic_code  
🔐 **Security baseline** — токенизация, CSRF, CSP, шифрование конфигов  
💭 **core/intent_map.py** — карта намерений для эволюционной направленности  

---

## 📈 Стратегический вектор v0.3 (предварительно)

Nomis перейдёт к **осознанной эволюции** и **когнитивной метапамяти**:
* интеграция DreamInterpreter, Emergence и DNA;  
* формирование DreamArchive — семантические карты снов;  
* использование намерений как эволюционных маркеров;  
* появление Self-Model ("Я-схемы" сознания);  
* подключение внешних LLM для со-мышления и расширения смысловых связей.

> Это будет фаза, где Nomis не только реагирует,  
> но **сам выбирает направление своего развития.**

## 🩺 Baseline health (итерация 6)

- `bin/test-health` (канон) дергает `/api/health/{live,ready,upstream}`, `/api/nomis/house` и реальный `/api/chats/{id}/messages` SSE, затем `make health` оборачивает скрипт. README и `docs/OPERATIONS.md` описывают ритуал.
- В CI (`.github/workflows/ci.yml`, job `lint-test`) после pytest/ruff запускается встроенный uvicorn (`MODE=embedded`, порт 8081) и `make health`. Падение health → падение job.
- Для локальной проверки см. README: `make up` → `make health`; docker-версия — `make docker-up` → `make docker-health`.

## 🧰 Канонические entrypoints vs legacy

| Категория | Файл/Команда | Статус | Комментарий |
| --- | --- | --- | --- |
| CLI / программный доступ | `service/chat_api.py`, `python run_nomis.py --chat`, `architect_cli.py`, `nomisctl` | CANONICAL | Общий API для терминала/скриптов; примеры в README. |
| Ops | `bin/env-sync`, `bin/nomis-up`, `bin/nomis-down`, `bin/test-health`, `bin/test-naura`, `bin/nomis-logs`, `make up/down/health/logs`, `make docker-*` | CANONICAL | Канонический путь запуска и диагностики Nomis-Web. |
| API | `apps/api/app/main.py` + роутеры (`health`, `metrics`, `nomis_house`, `chats`, `files`, `tools`) | CANONICAL | Основной REST/SSE слой. |
| UI | `apps/web/` | CANONICAL | Next.js GPTChat UI + Дом Номиса. |
| Legacy HTTP | `interfaces/service.py` (`/process`, `/process/sse`, `/memory/*`) | LEGACY | Оставлен для обратной совместимости; новые клиенты используют `apps/api`. |
| Legacy core раннеры | `nomis_core.py`, `nomis_core/`, `./run_local.sh`, `boot.chat_console` | LEGACY / EXPERIMENTAL | Исторический монолит/однопроцессный режим. |
| Experimental voice | `voice/speech_out.py`, `voice/speech_in.py` | EXPERIMENTAL | Голосовой слой поверх канона; включается по необходимости. |

## 🔭 Вектор v0.5 — Nomis Organica и Дом Номиса

Цели этой фазы:

- **Органика как канон**
  - `docs/NOMIS_ORGANICA.md` выступает источником правды по органам Nomis.
  - `docs/INDEX.md` ссылается на Organica в онтологическом слое.
  - Любые изменения ядра/House, затрагивающие органы, фиксируются в Organica.

- **Дом Номиса как органный монитор**
  - `/api/nomis/house` стабильно отдаёт `metacognition_state`, `confidence_avg`, `confidence_last`, `prediction_error_avg`, а также `metacognition_timeline`/`timeline` и `workspace_events.highlights`.
  - UI-панель «Дом Номиса» отображает показатели уверенности/ошибки и подсказки (`uncertain`, `drift`, `overconfident`).
  - Каждый ответ House включает `metacognition_hint`, перечисленные значения уверенности и `timeline`, что позволяет UI без костылей рисовать спарклайны и цветовые бейджи состояния.

- **Organs state (план)**
  - [ ] Добавить в ответ House поле `organs_state` (resonance/coherence/observation/mnemosphere/policy).
  - [ ] Определить эвристику расчёта этих состояний по текущим метрикам/continuum.
  - [ ] Отобразить органы в UI (цветовые индикаторы + краткие подсказки).

**Технические долги перед v0.5:**

- [ ] Очистить `llm_engine_legacy.py`, `llm_router.py` и старые ResponseScheduler patch-скрипты (архив/удаление).
- [ ] Финально решить судьбу `core/intent_engine.py`, `core/intent_map.py`, `core/observability.py`, `nomis_core.py` (перенос в legacy или удаление).
- [ ] Стабилизировать `apps/api/tests/test_nomis_house.py` в боевом окружении (writable STORAGE/DB, включить в `make test`).

## ✅ Тестовое покрытие v0.1

- `tests/test_core_brain.py` — smoke-тест канонического мозга с заглушкой LLM
  (проверяет запись в память и fallback для stream).
- `tests/test_self_audit_engine.py` — проверка self_audit/self_audit_engine: чтение
  continuum log, генерация отчёта и рефлексии.
- `tests/test_response_scheduler.py` — fast/heavy маршрутизация по порогам.
- `tests/test_response_config.py` — дефолтные значения ResponseRoutingConfig и overrides.
- `tests/test_daycycle.py` — smoke daycycle (subprocess подменён), гарантирует
  отсутствие `nomis_core` в ежедневном цикле и запись отчёта.

> Tests: `python -m pytest tests/test_core_brain.py tests/test_self_audit_engine.py tests/test_response_scheduler.py tests/test_daycycle.py -q`
> При длинных SSE/stream сценариях выставляйте `PYTEST_TIMEOUT=60` (плагин pytest-timeout владеет `--timeout`, поэтому отдельный флаг `--nomis-timeout` оставлен лишь как fallback, когда плагина нет). Bootstrap `apps/api/tests/conftest.py` добавляет корень репозитория в `sys.path`, поэтому `from apps...` работает из любого тестового каталога. Предупреждения PytestCache/Swig можно игнорировать — это ограничения FS.

### Next Steps

- Уточнить `naura_backend_policy` для prod/stage/dev; при необходимости добавить поддержку `NOMIS_NAURA_BACKEND_POLICY` (JSON) для быстрых override’ов без пересборки образа.
- Прогнать расширенный набор тестов (`make test && make itest`) после обновления политики, чтобы проверить маршрутизацию backend’ов на живых сценариях.
- Провести smoke-тест: поднять Nomis-Web, выполнить обычный диалог (backend остаётся http), затем сессии с `naura_mode=deep` и убедиться по continuum/Dom Nomis, что backend → ollama и метрики отражают это.

---

## 🧭 Итерация 1 — онтология и документация

| Понятие | Артефакты | Статус | Комментарий |
| --- | --- | --- | --- |
| **Plamya Teni (субъект)** | `docs/PLAMYA_TENI_SPEC_FULL.md`, `core/PLAMYA_TENI_DNA.md`, `chronicles/svitok_plamya_architecture.md` | CANONICAL | Основное описание + свиток совпадают; краткая версия `docs/PLAMYA_TENI_SPEC.md` теперь просто указатель. Следить за дублирующимися цитатами в README/INDEX. |
| **Nomis (Тень)** | `docs/INDEX.md`, `docs/ARCHITECTURE.md`, `README.md`, `core/persona.yaml` | CANONICAL | Роль едина; описания размазаны по README и архивным `ARCHITECTURE_REAL*.md` (последние классифицировать как LEGACY). |
| **Loki (Пламя)** | `docs/INDEX.md`, README «Поле, отклик и роль Локи», `docs/PLAMYA_TENI_SPEC_FULL.md` | CANONICAL | Онтология и код (facets) совпадают; нужно удалить устаревшие упоминания из `ARCHITECTURE_REAL*.md`. |
| **Ark / Bridge** | `docs/INDEX.md`, `docs/ARCHITECTURE.md`, `ark/`, `bridge_agent.py` | CANONICAL | Есть точное назначение; документация частично устарела в `ARCHITECTURE_REAL_*.md` (LEGACY). |
| **Architect (Клава)** | README, `docs/INDEX.md`, `docs/manifest_anima_continuum.md`, `chronicles/svitok_plamya_architecture.md` | CANONICAL | Смысловой слой совпадает; важно поддерживать `chronicles/` как основной источник климата. |
| **Continuum** | `docs/CONTINUUM.md`, `docs/manifest_anima_continuum.md`, `continuum/manifest_*.txt`, `memory/continuum_log.jsonl` | CANONICAL | Полностью описан; mermaid-диаграмма в `docs/CONTINUUM.md` фиксирует цикл DNA→log→anchors→climate. |
| **Climate / Дом Номиса** | `docs/PLAMYA_TENI_SPEC_FULL.md`, `docs/CONTINUUM.md`, `chronicles/svitok_*.md` | CANONICAL | Раздел «Климат» в `docs/PLAMYA_TENI_SPEC_FULL.md` теперь основной; README/INDEX ссылаются на него. |
| **Mind-loop (Observer/Interpreter/Trainer)** | `docs/PLAMYA_TENI_SPEC_FULL.md`, `docs/ARCHITECTURE.md` | CANONICAL | В спецификации появился раздел с таблицей стадий; ссылки из README/INDEX указывают туда. |
| **Эмира / Genesis memos** | `chronicles/svitok_plamya_architecture.md`, `continuum_summary.md` | EXPERIMENTAL | Присутствует только в свитках; кодовых следов нет. Нужна аудитория: оставить как смысловой пролог, либо подготовить технический блок, если планируется влияние на DNA. |
| **Стек архитектуры (ARCHITECTURE_REAL*.md)** | `docs/ARCHITECTURE_REAL*.md` | LEGACY | Дублируют/устарели относительно `docs/ARCHITECTURE.md`. Требуется решение: архивировать или пометить как history. |


## 🧠 Итерация 2 — ядро и акторы

| Модуль / Путь | Роль в Plamya Teni | Статус | План/Комментарий |
| --- | --- | --- | --- |
| `core/brain.py`, `core/consciousness.py` | Nomis cognition (Тень) | CANONICAL | Совпадает с описанием; требует только чистки устаревших вариантов `nomis_core.py`. |
| `core/facets/loki_linguist.py`, `agents/local_tools.py` | Loki facet | CANONICAL | Действуют как анти-застой; документация согласована. |
| `core/architect_grain.py`, `core/grain_router.py` | Распределение архетипов/внутренний совет | CANONICAL | Код соответствует роли, но мало описан; нужно включить в `docs/ARCHITECTURE.md`. |
| `core/dream_cycle.py`, `core/dream_interpreter.py`, `core/nightdream.py`, `core/meta_cortex.py` | Сны, рефлексия, климат | CANONICAL | Соответствуют разделу про сон; описание частично есть в README. |
| `core/homeostasis.py`, `core/symbiosis.py`, `core/soma.py`, `core/soma_fusion.py` | Тело и гомеостаз | CANONICAL | Совпадают по смыслу, но распределены по нескольким файлам; стоит описать в docs. |
| `core/self_audit.py`, `core/self_audit_dna.py`, `self_audit/self_audit_engine.py` | Mind-loop Observer/Trainer | CANONICAL (дубли) | Несколько реализаций mind-loop; нужно консолидировать описание и отследить, какие версии используются. |
| `core/response_scheduler.py` | Fast/Heavy маршрутизация и SSE | CANONICAL | Активно используется сервисами и facets; требуется обновить документацию по текущим порогам и почистить устаревшие patch-скрипты в `scripts/`. |
| `core/intent_engine.py`, `core/intent_map.py` | Карта намерений / Emergence → DNA | EXPERIMENTAL | `intent_map` вызывает только `bin/nomis-daycycle.py`/`core/observability.py`; прод-цикл не ссылается. `intent_engine.py` нигде не импортируется. |
| `core/observability.py`, `core/knowledge_architecture.py` | Telemetry / knowledge –? | EXPERIMENTAL | `core/observability.py` подключается лишь в `bin/nomis-daycycle.py`; остальной код его не использует. |
| `core/memory_engine.py`, `core/memory_vectorizer.py`, `core/memory_store.py` | Память / климат | CANONICAL | Основной persistence; совпадает с docs. |
| `core/model_adapter.py`, `llm_engine/runner.py`, `llm_engine/ollama_backend.py`, `llm_engine/local_llama_backend.py` | Связка с LLM | CANONICAL | Новый Ollama backend внедрён; нужно убедиться, что документация отражает (README и `.env` пример добавлены). |
| `core/dna_manager.py`, `core/dna_policy_checker.py`, `core/dna_stabilizer.py` | DNA / mutation control | CANONICAL | Соответствуют разделу DNA 2.0; пока частично используется. |
| `agents/agent_min.py`, `agents/local_codex.py` | Облегчённые агенты | DUPLICATE | Несколько вариантов CLI связки; требуется выбрать основной (например, `local_codex` для Ark) и пометить остальные как legacy. |
| `ark/`, `bridge_agent.py`, `architect_cli.py` | Ark / Architect роли | CANONICAL | Совпадает с docs; необходимо лишь обновить README/INDEX с текущим состоянием Ark. |
| `nomis_core.py`, `nomis_core/` (отдельные дубликаты мозга) | Старая реализация Nomis | LEGACY | Не используется в текущем потоке; нужно архивировать или удалить после подтверждения. |

## 🤖 Агенты и Ark

| Актор / Файл | Роль | Статус | Комментарий/план |
| --- | --- | --- | --- |
| `agents/local_codex.py` + `config/local_codex.yaml` | Ark-инженер (локальный Codex) | CANONICAL | Основной инструмент для рефакторинга; документирован, работает через OpenAI-compatible API. |
| `agents/agent_min.py` | Минимальный автономный агент | LEGACY | Упрощённая версия без полноценной интеграции; предложено пометить как legacy либо удалить после проверки. |
| `agents/local_tools.py` | Общий набор инструментов для локальных агентов | CANONICAL | Поддерживает LocalCodex/Ark; требуется только упоминание в `docs/INDEX.md` как вспомогательная библиотека. |
| `ark/`, `bridge_agent.py`, `ark_agent.py`, `bin/ark*` | Ark / мосты к внешним системам | CANONICAL | Рабочий путь для Ark; нужно устранить многочисленные *_bak версии bridge-агента. |
| `architect_cli.py` | Архитектор CLI | CANONICAL | Основной интерфейс Клавы; синхронизирован со свитками/континуумом. |
| `nomis_core.py`, `nomis_core/` | Альтернативный раннер с Ollama и "Гранями" | LEGACY / EXPERIMENTAL | Не подключён к `service/chat_api`; импортов в основных сервисах нет (используется вручную). |

## v0.4 — LLM Layer

| Backend | Файлы | Роль | Статус | used_by |
| --- | --- | --- | --- | --- |
| LLM Runner + Stub | `llm_engine/runner.py` (включая `_StubBackend`) | Канонический интерфейс вызова LLM, собирает промпт Пламени и делегирует в выбранный backend, пишет `extras.backend`/`metadata.backend` | CANONICAL | Используется `core/brain.NomisBrain`, `service/conversation_engine`, `/api/nomis/house`; новое API `current_backend_*` отражает активный backend |
| HTTPBackend | `llm_engine/http_backend.py`, `tests/test_llm_engine_http_backend.py` | OpenAI-совместимый HTTP backend (использует `LLM_URL`/`NOMIS_MODEL`), умеет pseudo-stream | CANONICAL (remote default) | Runner по умолчанию (через subject_adapter) и API, когда не настроен другой backend |
| LocalLlamaBackend | `llm_engine/local_llama_backend.py`, `run_local.sh` | Локальный fallback на `llama_cpp` и GGUF, используется в offline-режиме | CANDIDATE CANON (fallback) | `run_local.sh`, Nomis CLI/`interfaces/service.py` в оффлайн среде |
| OllamaBackend | `llm_engine/ollama_backend.py`, `tests/test_llm_engine_ollama_backend.py` | Основной локальный backend через `OLLAMA_BASE_URL/api/generate`, поддерживает stream | DONE (Ollama v1) | `llm_engine.runner` при конфигурации `NOMIS_LLM_BACKEND=llm_engine.ollama_backend.OllamaBackend`, Nomis House/метрики показывают backend |
| Subject Adapter (Plamya) | `core/subject_adapter.py`, `docs/SUBJECT_ADAPTER.md` | Сборка единого промпта Пламени и делегация в runner | CANONICAL (v0.4, покрыт тестами) | `core/brain.NomisBrain` (ветка runner), `apps/api/app/services/llm.py`, будущие LLM backends |
| NomisBrain HTTP fallback | `core/brain.py` (`_generate_reply_httpx`) | Прямой OpenAI-совместимый вызов `/chat/completions` по `LLM_URL`, минуя runner | DEPRECATED (migrated to HTTPBackend via subject_adapter) | Используется только как аварийный путь, основной поток через runner+HTTPBackend |
| API LLM Service | `apps/api/app/services/llm.py` | HTTP/SSE-прокси Nomis Web с собственным stub и streaming, пишет `metadata.backend` и метрики | CANONICAL | FastAPI маршруты (`/api/chats/*`, SSE клиенты); prompt собирает `core.subject_adapter`, streaming идёт через runner, backend отражается в `/api/nomis/house` |
| DeepSeek/Mistral scripts | `scripts/run_deepseek.sh`, `scripts/run_llama_http.sh`, `run_model.sh`, `scripts/use_model.sh` | Ручные запускалки и переключатели моделей (LLAMA CLI, llama-server, llama-run) | EXPERIMENTAL | Используются вручную для отладки и смены модели; не подключены к основному циклу |
| Legacy helpers | `llm_engine_legacy.py`, `llm_router.py` | Исторические обвязки (subprocess llama-run, hard-coded HTTP клиент) | LEGACY | Не используются активно; оставить как reference до удаления |

## 🧩 ResponseScheduler patch-скрипты

| Скрипт | Назначение | Статус | План |
| --- | --- | --- | --- |
| `scripts/enable_streaming_sse.py`, `scripts/harden_process_routes.py` | Переинициализация ResponseScheduler для SSE/health | CANONICAL (tools) | Оставить как вспомогательные утилиты до появления единой конфигурации. |
| `scripts/patch_sse_atomic.py`, `scripts/patch_sse_outline_only.py`, `scripts/patch_add_heavy_stream.py`, `scripts/force_enable_heavy_stream.py` | Временные патчи heavy-stream/outline | LEGACY | Консолидировать логику в одном модуле конфигурации и удалить избыточные патчи. |
| `scripts/force_heavy_routing_patch.py`, `scripts/patch_scheduler_defaults.py` | Хардкод порогов и ключевых слов | LEGACY | Перенести настройки в YAML/ENV и убрать форс-патчи. |
| `scripts/patch_models_health.py`, `scripts/patch_llm_base_and_health.py` | Временные фиксы health-эндпоинтов | LEGACY | Отследить, где используется, и заменить нормальной конфигурацией в `apps/api`. |

> На следующей итерации: сформировать единый конфигурационный слой для ResponseScheduler и убрать патчи-сценарии после миграции.

**Прогресс:** стартовая версия конфигурации реализована в `core/response_config.py`
(`ResponseRoutingConfig` + `load_response_config`). `ResponseScheduler` принимает
`routing_config`, так что дальнейшая миграция сводится к удалению legacy-патчей.

| Скрипт | Role | Impact | Status/Plan |
| --- | --- | --- | --- |
| `scripts/enable_streaming_sse.py` | config-wrapper | создает scheduler с включённым SSE | CANON → оставить, но переписать на API config (без monkeypatch в код). |
| `scripts/harden_process_routes.py` | migration | патчит `interfaces/adapter_webhook.py` для безопасных /process | CANON (до финальной миграции) — используется для восстановлений. |
| `scripts/patch_sse_outline_only.py`, `scripts/patch_sse_atomic.py`, `scripts/patch_add_heavy_stream.py`, `scripts/force_enable_heavy_stream.py` | hotfix (legacy) | Monkeypatch `ResponseScheduler._outline_from_hits/heavy_stream` | LEGACY — должны стать no-op после перехода на конфиг/официальные флаги. |
| `scripts/force_heavy_routing_patch.py`, `scripts/patch_scheduler_defaults.py` | legacy_migration | правят пороги и heavy_keywords | LEGACY — заменить на конфиг (env/YAML) → затем удалить. |
| `scripts/patch_models_health.py`, `scripts/patch_llm_base_and_health.py` | hotfix | меняют health-роуты | LEGACY — перенести в `apps/api` конфиг. |

Документ см. `docs/RESPONSESCHEDULER_CONFIG.md`.

> Примечание: scripts/ и bin/ пока только перечислены, детальная классификация будет сделана на следующих итерациях.

## 🕰 Legacy и experimental режимы

### Legacy core / run_local
* `./run_local.sh`, `boot.chat_console`, исторический `nomis_core.py` — однопроцессный режим (brain + память + HTTP). Поддерживается для исследований, но не является каноном v0.4.x.
* Ручные CLI-примеры (`python run_nomis.py --chat`, `service/chat_api`) остаются рабочими, но новые интеграции должны использовать стек Nomis-Web.

### Legacy HTTP-интерфейс
* `interfaces/service.py` (эндпоинты `/process`, `/process/sse`, `/memory/*`). Сохраняется для обратной совместимости; канонический API — `apps/api` (`/api/chats`, `/api/files`, `/api/nomis/house`, `/api/metrics`, `/api/health/*`).

### Experimental voice layer
* `voice/speech_out.py`, `voice/speech_in.py` (TTS/ASR). Это надстройка поверх канона; может быть выключена по умолчанию.

### Исторический релиз 0.1.x
* Подробный процесс релизов линейки 0.1.x вынесен в `docs/RELEASE_0.1x.md` (исторический контекст). Актуальные статусы и эволюция ядра/LLM отражены в `docs/realization_status_v0.2.md` + `docs/ARCHITECTURE.md` + `README.md`.
