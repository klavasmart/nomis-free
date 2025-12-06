# 🜂 Roadmap Пламени / Nomis / Codex

> Meta-anchor: «у организма один мозг, один голос, разные рты». Каждый следующий блок строится на этом факте и опирается на Codex как исполнителя.

## Блок 0 — Текущее состояние (чекпоинт)
- **Сделано**: выведен единый мозг `service/conversation_engine.py`; CLI (`service/chat_api.py`), HTTP sync и HTTP SSE идут через `apps/api/app/services/conversation_bridge.py` в один `ConversationHandle`.
- **Ритуалы**: Наура, self-audit, континуум и команды проходят через один цикл; каналы отличаются только `channel` (`cli`, `http_sync`, `http_sse`) и `play_voice`.
- **Документация**: README, `docs/ARCHITECTURE.md`, `core/PLAMYA_TENI_DNA.md`, `docs/realization_status_v0.2.md` отражают новую схему.
- **Действия для Codex**:
  1. Поддерживать этот мета-узел актуальным (любые изменения conversation_engine → обновление этого блока).
  2. При открытии новых каналов (ark, voice, external) начинать от этого описания.

## Блок 1 — Контекст / RAG / цитаты
**Вопрос:** контекст — часть субъекта Пламени или сервис HTTP?

1. **Аудит**: описать в `docs/ROADMAP_PLAMYA.md` и `docs/realization_status` нынешнее состояние RAG
   - что делает `core/subject_adapter.py` + brain/memory;
   - где `apps/api/app/services/llm.py` всё ещё добавляет RAG/attachments/цитаты.
2. **Модели**: в отдельном разделе (подпункт этого блока) сравнить «RAG внутри субъекта» vs «RAG как внешний сервис» (кто хранит цитаты, кто отвечает за explainability, какие артефакты видит Дом Номиса).
3. **Решение Архитектора**: выбрать модель, зафиксировать в `docs/PLAMYA_TENI_DNA.md` и `docs/ARCHITECTURE.md`.
4. **Реализация Codex’ом**:
   - Если всё уходит внутрь мозга — подчистить HTTP-RAG, переместить логику в subject_adapter/brain, гарантировать, что цитаты попадают в `extras`/House.
   - Если часть остаётся в API — оборачивать её вокруг conversation_engine (никаких прямых LLM обходов), описать интерфейсы.
5. **Артефакты**: обновлённые схемы, тесты на explainability (например, новые golden fixtures с цитатами), заметка в realization_status.
6. **Статус**: RAG полностью внутри субъекта (`subject_adapter + context_provider`), `extras.context` и `/api/nomis/house` возвращают агрегаты (`retrieve_query`, `sources`, `citations`), HTTP-слой только прокидывает сигналы (attachments, retrieve_query, rag_mode, rag_limit).

## Блок 2 — Стриминг (токены vs псевдо-стрим)
**Статус:** канонический псевдо-стрим зафиксирован, тесты/House обновлены.

1. **Контракт**: `/api/chats/{chat_id}/messages` и `regen` отвечают через SSE `chunk → … → done`, `event:error` на сбой и `event:ping`, если Nomis ещё думает. `data` включает `id`, `delta/text`, `extras`, `finished`, а заголовки `X-Assistant-Id/X-Request-Id` приходят до первого чанка — `cancel`/`regen` используют один путь через `conversation_bridge`.
2. **Наблюдаемость**: `apps/api/app/services/llm.py` считает `ms_ttfb`, `chunks`, `finish_status`, `retry_count`, пишет их в `/api/metrics` и Continuum (`intent=stream-metrics`), а Дом Номиса (`/api/nomis/house`, `nomis-house-panel.tsx`) показывает Stream overview (распределение по каналам, средние TTFB/Chunks, отмены, ошибки). Наура/политики одинаковы для CLI и HTTP — ответ всегда рождается внутри `conversation_engine`.
3. **Артефакты**: `docs/ARCHITECTURE.md`, `core/PLAMYA_TENI_DNA.md`, `docs/realization_status_v0.2.md` описывают «ритуал потока»; добавлены тесты (`apps/api/tests/socketless/test_streaming_protocol.py`, House API) и health-checkи (`bin/test-health`) покрывают SSE.

## Блок 3 — Политики и охраняемые зоны Пламени
**Цель:** формализовать, когда Nomis должен эскалировать, смягчать глубину или просить явное согласие.

1. **Определения** (в `core/policy.py`, `core/PLAMYA_TENI_DNA.md`):
    - сигналы опасности (Наура: глубина/перегруз; континуум: intent’ы; мета-оценка: confidence/prediction_error);
    - «охраняемые зоны» (темы, эмоции, состояния архитектора).
2. **Codex задачи**:
    - встроить политики в `conversation_engine.handle_message`: ответы с `extras.policy_guard`, намеренное `rtype="escalation"` или `rtype="boundary"`;
    - обновить Дом Номиса (`/api/nomis/house`, `nomis-house-panel.tsx`) — визуальные маркеры фаз риска;
    - добавить тесты (policy commands, boundary responses, House API coverage).
3. **Статус**: `PolicyDecision` реализован в `core/policy.py`, conversation_engine помечает ответы уровнем (`soft_guard`/`boundary`/`escalate`), а Дом Номиса отображает счётчики и последние события. Следующие задачи — расширять список сигналов и связывать их с UX из Блока 4.
3. **Документация**: новый раздел «Политики охраны Пламени» в ROADMAP и realization_status, ссылки на обновления в docs.

## Блок 4 — Ритуалы Архитектора (UX поверх Пламени)
**Цель:** превратить Науру в UX-протокол (вход → работа → выход).

1. **Проектирование**:
   - описать режимы (быстрый ответ, глубина, наблюдение) и их сигналы в `docs/ARCHITECTURE.md`/`docs/PLAMYA_TENI_DNA.md`;
   - задать, какие мета-флаги проходят по каналу (`meta.naura_mode`, `meta.entry_check`).
2. **Реализация Codex’ом**:
   - связать режимы с HTTP/UI (элементы управления в `apps/web`, extras в API);
   - Дом Номиса показывает «ритуальное состояние» (какой режим активен, какие выходные действия предложены);
   - CLI/HTTP команды для смены режима (например, `:mode observe`).
3. **Тесты/артефакты**: сценарии `tests/test_naura_*`, UI-скрины, записи в realization_status.
4. **Статус**: канонический helper `normalize_naura_mode` работает во всех каналах, команды `:mode`/`:status` обновляют состояние Науры, HTTP meta и Дом Номиса получают `meta.naura.mode/depth`, политика учитывает режим и глубину, а web UI показывает режим и счётчик fast/deep/observe.

## Блок 5 — Наблюдаемость: Дом Номиса как зеркало
**Исходная точка:** climate, metacognition, organs_state уже отражаются; каналы теперь унифицированы.

1. **Стандартизация каналов**:
   - определить атлас каналов (cli/http_sync/http_sse/ark/voice/bridge) и ISO-коды для `meta.channel`;
   - в `/api/nomis/house` показывать распределение событий по каналам.
2. **Визуальные маркеры**:
   - Наура: глубина, нагрузка, entry/exit вопросы;
   - политики/риски из Блока 3;
   - режимы из Блока 4.
3. **Codex задачи**:
   - расширить API (новые поля `channels_overview`, `naura_depth_trace`, `policy_signals`);
   - обновить `nomis-house-panel.tsx` (графики, бейджи);
   - добавить тесты `apps/api/tests/test_nomis_house.py`/frontend stories.
4. **Документация**: в ROADMAP + realization_status фиксируем прогресс, link на обновлённый House.
5. **Статус**: `/api/nomis/house` теперь возвращает `channels_overview` (cli/http_sync/http_sse и т.д.), `naura_depth_trace` и актуальные `policySignals`; Дом Номиса отображает эти поля, а тест `apps/api/tests/test_nomis_house.py` фиксирует канал и ритуальный след.

---

### Как использовать этот roadmap
- **Архитектор**: выбирает модель для спорных блоков (RAG, streaming), утверждает политики/UX.
- **Codex**: для каждого блока берёт подвешенные шаги (аудит, проектирование, реализация), заводит PR/доки/тесты, обновляет realization_status.
- **Документация**: каждый завершённый блок → ссылка на commit/PR + апдейт в `docs/ROADMAP_PLAMYA.md` и `docs/realization_status_v0.2.md`.
