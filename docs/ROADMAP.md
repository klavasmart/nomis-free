Roadmap Plamya/Nomis — приближаем систему к идеальному организму
Обозначения

Фазы = крупные этапы (можно маппить на минорные версии: v0.4.x → v0.5).

Тикеты = конкретные задачи, с коротким описанием и файлами.

Теги:

[CORE] — мозг/движок/LLM.

[MEM] — память/континуум/RAG.

[NAURA] — Наура/психобезопасность.

[META] — метакогниция/Дом Номиса.

[OPS] — запуск/health/инфра.

[DOC] — документация/онтология.

Фаза 1. Канон ядра общения (conversation_engine как сердце) — P0

Цель: все живые интерфейсы ходят через единый мозг service/conversation_engine.py, с прозрачными метаданными (канал, архетипы).

[CORE-01] Унификация каналов через conversation_engine

Цель: не осталось прямых вызовов LLM или subject_adapter’а в обход движка.

Статус: **DONE (Nomis-Web v0.4.x)** — все канонические пути общения
(`service/chat_api.py` для CLI, HTTP sync/SSE через
`apps/api/app/services/conversation_bridge.py`) проходят через
`service/conversation_engine.py`; прямых вызовов runner/subject_adapter
вне LLM-слоя не осталось. README и docs/ARCHITECTURE фиксируют эту схему.

[CORE-02] Нормализовать meta.channel и archetype_bias

Цель: каждый запрос бесспорно помечен каналом и балансом архетипов.

Статус: **DONE (Nomis-Web v0.4.x)** — CLI/HTTP/Naura маршруты идут через `service/conversation_engine.py`, все события в `memory/continuum_log.jsonl` несут `meta.channel` и `meta.route.archetype_bias`.

Файлы:

service/conversation_engine.py

service/chat_api.py

apps/api/app/services/conversation_bridge.py

memory/store.py (континуум)

/api/nomis/house (чтение мета)

Суть:

Ввести чёткое перечисление каналов:

cli, http_sync, http_sse, ark, voice, internal.

Убедиться, что:

CLI всегда задаёт channel="cli",

HTTP sync — "http_sync",

SSE — "http_sse".

Убедиться, что archetype_bias (nomis/loki/coder) вешается на каждое событие.

Сохранить это в:

metadata["nomis_extras"]["route"],

memory/continuum_log.jsonl.

Критерии:

/api/nomis/house показывает корректный channels_overview.

В свежем continuum_log.jsonl видны записи со всеми реальными каналами.

[META-HOUSE-01] Дом Номиса ↔ continuum (HOUSE-01 фаза 1)

Цель: панель «Дом Номиса» отражает реальные каналы, архетипы и ритуалы Науры, которые фиксирует `service/conversation_engine.py`.

Файлы/модули:

apps/api/app/routers/nomis_house.py

apps/api/tests/test_nomis_house.py

apps/web/app/components/nomis-house-panel.tsx

memory/continuum_log.jsonl

Суть задачи:

Считать `meta.channel` и `meta.route.archetype_bias` из `memory/continuum_log.jsonl`, собирать `channels_overview` (cli/http_sync/http_sse/…), `archetype_overview` (avg/last), `naura_depth_trace`, `naura.exit_actions_last` и агрегированные risk flags Науры на основе событий `naura-session`/`naura-exit`. Прокинуть данные в UI и покрыть `apps/api/tests/test_nomis_house.py`.

Критерии готовности:

`/api/nomis/house` отдаёт новые поля, `NomisHousePanel` рендерит каналы/архетипы/ритуалы, тест `apps/api/tests/test_nomis_house.py` проверяет агрегацию каналов, архетипов и risk flags Науры. Статус: **DONE (HOUSE-01 фаза 1)**.

[MEM-01] Единая точка записи в память через memory/store.py

Цель: никаких open(...memory/...) по репо — только API store.

Статус: **DONE (core stack)** — основной организм (conversation_engine,
Naura, self-audit, Дом Номиса) читает/пишет `continuum_log.jsonl`,
`working_context.json`, persona/architect/self_audit только через API
`memory/store.py`. Прямые `open('memory/...')` остались лишь в тестах и
явно помеченных legacy/миграциях.

Критерии:

Линейный поиск не находит open('memory/...') вне `memory/store.py` и явных
legacy/тестов.

Все новые записи в continuum и рабочем контексте проходят только через store.

Фаза 2. Память и континуум как орган — P0/P1

Цель: вся работа с памятью централизована, RAG честно описан и реально работает по канону.

[MEM-02] Синхронизация RAG и цитат с документацией

Цель: описанное в RAG-доках реально совпадает с кодом: SQLite+FTS5, цитаты [n], metadata.citations.

Файлы:

apps/api/app/services/files.py

apps/api/app/services/context.py (или эквивалент)

apps/api/app/routers/chats.py (эндпоинт /retrieve)

docs/ARCHITECTURE.md, docs/INDEX.md

Суть:

Проверить, что:

ingest пишет чанки в SQLite FTS5 (file_chunks + FTS5-таблица),

/api/chats/{id}/retrieve ищет по FTS,

цитаты [n] формируются и попадают в:

текст ответа,

metadata["citations"].

Статус: **DONE (RAG v1, SQLite+FTS5)** — `apps/api/app/services/files.py` пишет чанки в `file_chunks` + `file_chunks_fts`, `/api/chats/{id}/retrieve` использует `MATCH`/`bm25()` и возвращает `highlight`, `apps/api/app/routers/messages.py` сохраняет `metadata.citations`. Покрыто `pytest apps/api/tests/test_retrieve_api.py` и `pytest apps/api/tests/test_messages_citations.py`.

Если FAISS ещё где-то фигурирует в доках как основной RAG — переписать под фактическую реализацию.

Критерии:

Есть unit/integration-тесты, фиксирующие ingest → FTS5-search (`test_retrieve_api.py`) и выдачу `metadata.citations` в ответе (`test_messages_citations.py`).

Доки говорят: «Канонический RAG — SQLite+FTS5» (FAISS либо отдельно, либо как legacy/optional).

[CORE/PATCH-01] Pattern Patch / micro_action injection

Цель: Nomis-Web тянет микро-действие из `pattern_patch` и честно отражает его в ответах (sync/SSE) и Continuum.

Статус: **DONE (Pattern Patch v1)** — таблица `pattern_patch` лежит в `apps/storage/nomis_web.db`, генератор ответов инжектит `micro_action`, `patch_id`, `auto_thought`, `patch_thought` в `messages.metadata.nomis_extras.mind_loop.patch.*` и плоское поле `patch_micro_action`, kill-switch `NOMIS_PATTERN_PATCH_DISABLE=1`. Покрыто `apps/api/tests/test_messages_sync_patch.py` (паритет sync/SSE) и ручной SQL-проверкой из README.

Файлы:

apps/api/app/routers/messages.py (SSE + sync ответы)

apps/api/app/services/llm.py (metadata blob)

apps/storage/nomis_web.db (таблица `pattern_patch`)

Критерии:

SSE-чанки и sync-ответы содержат одинаковый `mind_loop.patch.*`, UI/Дом Номиса видят micro_action, README описывает SQL-проверку и kill-switch.

[CORE/OPS-JSON-01] json_safe + пустая metadata ≠ NULL

Цель: любые `metadata` сохраняются в JSON без ошибок сериализации, даже когда payload пуст.

Статус: **DONE (Metadata persistence v1)** — перед записью используется `json_safe()`, пустой dict сохраняется как `'{}'`, чтобы enrichment-слои (mind_loop/patch/route) не пропадали. Покрыто `apps/api/tests/test_messages_metadata_jsonsafe.py`, README фиксирует инвариант.

Файлы:

apps/api/app/services/llm.py (json_safe metadata_blob)

apps/api/app/routers/messages.py (assistant insert / SSE)

docs/realization_status_v0.2.md, README.md

Критерии:

В логах/CI нет `Object of type set is not JSON serializable`, а пустая `metadata` сохраняется как `'{}'` и читается downstream-слоями без fallback.

Фаза 3. LLM-слой и Ollama как гражданин первого класса — P1

Цель: Subject Adapter + runner → гибкий выбор backend (HTTP, Local, Ollama), без рассинхрона.

[CORE-03] Завершить интеграцию Ollama в llm_engine/runner.py

Статус: **DONE (Ollama backend v1)** — runner выбирает backend (stub/HTTP/Local/Ollama), `llm_engine/ollama_backend.py` умеет sync и stream, extras/metadata/Дом Номиса показывают `backend`, README/ARCHITECTURE описывают конфигурацию. Покрыто `pytest tests/test_llm_runner.py tests/test_llm_engine_ollama_backend.py` + ручной smoke (CLI + `/api/health/upstream`).

/api/health/upstream корректно отражает состояние Ollama.

[CORE-04] Router backend’ов в зависимости от глубины/Naura

Цель: для разных режимов (обычный / глубокий / техничный) система может выбирать разные LLM-бэкенды.

Статус: **DONE (Naura backend routing v1)** — политика в `config/model_routing.yaml` задаёт отображение Naura-mode/depth → backend label (fast/observe → http, deep → ollama по умолчанию). `service/backend_policy.py` загружает и кэширует политику, `service/conversation_engine.py` читает решения Науры и проставляет `meta.route.backend` и `extras.route.backend` для каждого диалога. `core/brain.py`, `core/subject_adapter.py` и `llm_engine/runner.py` принимают backend-override и, если он задан, обходят profile/ENV. Покрыто `tests/test_naura_backend_policy.py`, `tests/test_llm_runner.py`, `tests/test_subject_adapter.py`, `tests/test_chat_session_lifecycle.py::test_naura_backend_policy_overrides_runner`.

Next Steps

- Уточнить `naura_backend_policy` для конкретных окружений (prod/stage/dev), при необходимости добавить поддержку `NOMIS_NAURA_BACKEND_POLICY` (JSON) для быстрых override’ов без пересборки образа.
- Прогнать расширенный набор тестов (`make test && make itest`) после обновления политики, чтобы проверить маршрутизацию backend’ов на живых сценариях.

Фаза 4. Наура как психогигиенический слой — P0/P1
[NAURA-01] Расширение depth-лимитов Naura по флагам риска

Цель: не только crisis/overheat, но и dissociation_risk, escape_mode могут запретить глубину.

Статус: **DONE (Naura depth limits v1)** — hard-stop флаги (crisis/overheat/dissociation_risk/escape_mode)
используются в `_apply_depth_limits` и `_meta_layer_allows_deep`, решение Науры
фиксируется в extras/continuum с причиной клампа. Покрыто `pytest tests/test_naura_depth_limits.py`.

Файлы:

naura/integration.py (_meta_layer_allows_deep, _apply_depth_limits)

service/conversation_engine.py (где применяется решение Naura)

docs/realization_status_v0.2.md, docs/ARCHITECTURE.md

Суть:

Определить набор флагов:

hard-stop: crisis, overheat, dissociation_risk, escape_mode (как минимум),

soft: всё остальное.

Встроить их в логику _meta_layer_allows_deep:

при наличии hard-stop → depth автоматически смягчается до N/OBSERVE.

Обеспечить, чтобы в continnum и extras шло понятное сообщение: «Наура смягчила глубину, потому что: …».

Критерии:

Тесты Naura:

кейсы с различными флагами, проверка clamping.

В metadata["nomis_extras"]["naura"].decision видно, какие флаги повлияли.

[NAURA-02] Достроить Naura-ритуалы входа/выхода до конца стека

Цель: check-in/exit Науры реально работают во всех интерфейсах и видны в UI.

Статус: **DONE (Naura rituals v1)** — `naura/rituals.py` задаёт check-in/exit контракт,
`service/conversation_engine.py` логирует ответы и выход в continuum (`naura-exit`),
CLI и HTTP используют один и тот же путь через `conversation_bridge`. Новый эндпоинт
`POST /api/chats/{chat_id}/end` отдаёт `extras.naura_exit_actions` для веб-клиентов.
Покрыто `pytest tests/test_naura_depth_limits.py tests/test_naura_rituals.py`.

Критерии:

В HTTP-ответах видны `extras.naura_checkin` и `extras.naura_exit_actions`.

Дом Номиса через Naura-trace видит сессии и события `naura-exit`; UI может показать
хотя бы минимальный блок: «Состояние Науры / последние рекомендации».

Фаза 5. Метакогниция и Дом Номиса как панель организма — P1
[META-01] Довести контур confidence/prediction_error → House

Цель: Дом Номиса отражает внутреннюю уверенность и prediction error организма.

Статус: **DONE (Metacognition → House v1)** — `core/metacognition.py` агрегирует confidence/prediction_error и метки состояний, `service/chat_api` и `service/conversation_engine` пишут их в continuum (каждый dialogue-ивент несёт `confidence` и intent-prediction). `/api/nomis/house` стабильно отдаёт `metacognition_state`, `confidence_avg`, `confidence_last`, `prediction_error_avg`, `metacognition_hint` и `timeline`/`metacognition_timeline`, а `apps/web/app/components/nomis-house-panel.tsx` отображает цветовой статус, числа и спарклайны («ритм уверенности», «ошибка предсказания»). Покрыто `pytest apps/api/tests/test_nomis_house.py`.

[META-02] Organs State (минимальная реализация)

Цель: Дом Номиса показывает сводку «органов» (resonance/coherence/observation/mnemosphere/policy).

Статус: **DONE (Organs State v1)** — `/api/nomis/house` отдаёт `organs_state`, эвристики
реализованы в `nomis_house.py` и отображаются в UI. Покрыто `pytest apps/api/tests/test_nomis_house.py`.

Файлы:

apps/api/app/routers/nomis_house.py

возможно новый apps/api/app/services/organs_state.py

apps/web/app/components/nomis-house-panel.tsx

docs/NOMIS_ORGANICA.md, docs/realization_status_v0.2.md

Суть:

Определить модель:

organs_state = { resonance, coherence, observation, mnemosphere, policy }

каждое поле — enum или simple status (ok, warning, critical) + hint.

Написать простые эвристики:

resonance — баланс архетипов (по continuum),

coherence — связность памяти и prediction_error,

observation — частота self-audit/mind-loop,

mnemosphere — health памяти и RAG,

policy — частота срабатывания guard’ов.

Вернуть этот объект в /api/nomis/house и отрисовать на фронте.

Критерии:

В ответе House есть поле organs_state.

Organica описывает, как его читать, даже если эвристики пока грубые.

[META/NAURA-03] Anti-idol / грань Локи для зависимостных сценариев

Цель: Nomis не создаёт культ «единственного спасителя», мягко выводит из идолизации.

Статус: **DONE (Anti-idol v1)** — `core/policy.py` детектирует паттерны идолизации (`detect_anti_idol_signals`, `make_anti_idol_decision`), `core/facets/loki_linguist.py` применяет мягкий anti-idol тон, `service/conversation_engine.py` логирует сигналы в `extras.policy.anti_idol` и `meta.policy`, `/api/nomis/house` агрегирует `policy_signals.anti_idol_triggers_last_200` и `policy_signals.recent_anti_idol_triggered`. Покрыто `tests/test_policy_anti_idol.py`, `tests/test_loki_anti_idol.py`, `tests/test_chat_session_lifecycle.py::test_anti_idol_policy_logged`, `apps/api/tests/test_nomis_house.py`.

мягко направлять к ширеему полю контактов.

Логировать такие ситуации как отдельный тип policy-событий.

Критерии:

Тест/пример диалога показывает корректный «анти-идол» ответ.

В continuum виден маркер policy: anti_idol_trigger.

Фаза 6. Ops и документация — P0/P1 (пересекаются со всем остальным)
[OPS-01] Канонизировать bin/test-health и make health

Цель: один ритуал проверки всего организма.

Статус: **DONE (Ops health ritual v1)** — `bin/test-health` дергает `/api/health/live`, `/api/health/ready`, `/api/health/upstream`, проверяет `/api/nomis/house` и SSE (наличие `event: chunk` и поля `"finished"`). `make health` добавлен в `Makefile` и прямо вызываeт `./bin/test-health`, завершаясь ошибкой при любом FAIL. README и `docs/OPERATIONS.md` описывают этот ритуал как канон.

Next steps:
- Добавить в CI job, который гоняет `make health` перед релизами/миграциями, чтобы ритуал автоматизировался.

Файлы:

bin/test-health

Makefile

apps/api/app/routers/health.py

docs/OPERATIONS.md, README.md, docs/realization_status_v0.2.md

Суть:

Убедиться, что bin/test-health:

дергает /api/health/live|ready|upstream,

проверяет SSE (TTFB, наличие chunk/done),

дергает /api/nomis/house.

make health:

запускает bin/test-health,

завершает make с ошибкой при FAIL.

Критерии:

В doc/runbook чётко написано: «Перед релизом/миграцией — make health».

В CI (минимально для backend) есть job, который его гоняет.

[DOC-01] Свести ARCHITECTURE/INDEX/PLAMYA/realization_status/README

Цель: нигде в каноне нет несоответствий коду.

Файлы:

docs/ARCHITECTURE.md

docs/INDEX.md

docs/PLAMYA_TENI_SPEC_FULL.md

docs/realization_status_v0.2.md

README.md

Суть:

После выполнения предыдущих фаз:

пройтись по этим документам и:

убрать устаревшие упоминания (nomis_core.py, legacy HTTP как «основной путь», FAISS как основной RAG и т.п.),

явно пометить LEGACY-документы (ARCHITECTURE_REAL*.md) как исторические.

Везде согласовать:

что канон: Nomis-Web (apps/api + apps/web) поверх conversation_engine и Plamya/Naura.

Критерии:

Любой новый участник, прочитав README + ARCHITECTURE + INDEX, получает одинаковую и не противоречащую реальности картину.

[DOC/ARK-01] Пометить ark-codex как optional tooling

Цель: явно зафиксировать, что `vendor/ark-codex` — дополнительный инструмент, который ставится вручную и не требуется для базового Nomis-Web.

Статус: **🟨 OPTIONAL (manual install)** — README и docs/realization_status_v0.2.md помечают ark-codex как «оставлено на потом», установка происходит вручную через `./install_ark_codex.sh`, в канонический стек (make up/make health) он не входит.

Файлы:

vendor/ark-codex/**

install_ark_codex.sh

README.md, docs/realization_status_v0.2.md

Критерии:

Документация подчёркивает optional-статус и ручную установку, а операционные ритуалы Nomis-Web не ссылаются на ark-codex как обязательный компонент.
