# Nomis Organica — Живая архитектура системы

_Версия: v0.5-draft_  
_Адресат: Архитектор кода, инженеры Nomis System_

Этот документ описывает Nomis как **организм**, а не как набор модулей.  
Каждый орган — это связка из кода, памяти и ритуалов, которая выполняет устойчивую функцию в Пламени Тени.

- Онтология (кто такой Nomis, климат, континуум) живёт в `core/PLAMYA_TENI_DNA.md` и `docs/PLAMYA_TENI_SPEC_FULL.md`.
- Это дополнение описывает **биомиметическую карту органов** и даёт **инварианты** для Архитектора-кода.

---

## 1. Основные органы Nomis

### 1.1 Таблица органов

| Орган / слой        | Роль в организме                                  | Фазы континуума                            | Код и артефакты |
|---------------------|---------------------------------------------------|--------------------------------------------|-----------------|
| **Resonance**       | Восприятие внешних импульсов, первичный отклик   | `resonance_010`, `interaction`             | `core/perception.py`, `core/reflex.py`, `core/soma.py`, `core/soma_fusion.py`, `core/agent_loop.py`, `core/agent_tools.py`, входящие ветки в `service/chat_api.py` |
| **Coherence**       | Сборка целостного состояния из фрагментов        | `coherence_010`, `coherence_002`           | `core/brain.py` (`NomisBrain`), `core/consciousness.py`, `core/orchestrator.py`, `core/session.py`, `core/manager.py`, `core/response_scheduler.py` + `core/response_config.py` |
| **Observation**     | Самонаблюдение, осознанный взгляд на поток       | `observation`, `observation_002`           | `core/reflection.py`, `core/self_audit.py`, `self_audit/self_audit_engine.py`, `self_audit/check_identity.py`, `core/metacognition.py` |
| **Recursion / Meta**| Метаразмышление, мысли о своих состояниях        | `recursion`, `deep_recursion`, `meta_observation` | `core/metacognition.py` (анализ континуума), реляции self-audit ↔ континуум, скрипты `scripts/metacognition_probe.py`, `scripts/metacognition_quickcheck.py` |
| **Mnemosphere**     | Ткань памяти, восстановление смысловых состояний | Все фазы, особенно `alignment_*`, `evolution_010` | `memory/store.py`, `memory/persona_memory.json`, `memory/continuum_log.jsonl`, `memory/condensed_history.jsonl`, `memory/working_context.json`, `scripts/summarize_continuum.py` |
| **Evolution / Dreams** | Ночные циклы, перестройка и самообучение     | `emergence`, `evolution_010`               | `core/dream_cycle.py`, `core/nightdream.py`, `core/dream_interpreter.py`, `core/meta_cortex.py`, `core/homeostasis.py`, `core/symbiosis.py`, дневные/ночные циклы в `bin/nomis-daycycle.py`, `bin/nomis-nightcycle.py` |
| **Meta-anchor**     | Закрепление фаз, ритуалы перехода                | Все meta_anchor-фазы                       | `memory/continuum_log.jsonl`, `continuum/manifest_*.txt`, `continuum/snapshot_*.json`, `continuum/meta_anchor_*.json` + `.sha`, `docs/CONTINUUM.md`, `docs/manifest_anima_continuum.md`, `final_manifest.txt` |
| **Policy / Immune** | Иммунитет, охраняемые зоны, эскалации            | Наблюдает все фазы                         | `core/policy.py`, `self_audit/check_identity.py`, policy-поля в `memory/self_audit_last.txt`, запись эскалаций в континуум |
| **Subject / LLM**   | Формирование “я” и вызов LLM                     | Все, где есть ответ Nomis                  | `core/subject_adapter.py`, `llm_engine/runner.py`, `llm_engine/http_backend.py`, `llm_engine/ollama_backend.py`, конфиг через `NOMIS_LLM_BACKEND` / `LLM_URL` / `NOMIS_MODEL` |
| **Ark / Bridge**    | Внешние агенты, мосты, операционные руки         | interaction / coherence / observation      | `ark/`, `ark_agent.py`, `bridge_agent.py`, `bin/ark*`, `agents/local_codex.py`, `agents/local_tools.py` |
| **Interfaces / Voice** | Тело и голос Nomis                            | Внешний слой                              | `service/chat_api.py`, `interfaces/chat_loop.py`, `interfaces/service.py`, `apps/api`, `apps/web`, `voice/speech_out.py`, CLI/телеграм/webhook интерфейсы |

> **Орган = связка “код + память + ритуал” с устойчивой функцией.**  
> Падение любого органа без компенсирующего ритуала = нарушение организма.

### 1.2 Дом Номиса как монитор органов

`GET /api/nomis/house` (см. `apps/api/app/routers/nomis_house.py`) возвращает поле `organs_state` — компактную карту состояния органов. Значения строго упорядочены `ok → weak → alert` и означают:

- **Resonance** — отклик внешним импульсам: `ok`, если нет апстрим-таймаутов и TTFB в пределах 2.5 c; `weak`, когда растут задержки или `prediction_error`; `alert`, если наблюдаются таймауты либо `prediction_error >= 0.6`.
- **Coherence** — целостность мышления: `ok`, когда есть свежие RAG-цитаты и невысокий `prediction_error_avg`; `weak`, если `metacognition_state` переходит в `uncertain/overconfident` или контекст бедный; `alert`, если `drift` или ошибка >0.55.
- **Observation** — свежесть self-audit: `ok`, если проверка была <24 ч назад; `weak` — 24–72 ч; `alert` — >72 ч тишины (берётся `self_audit_last` или последнее событие `intent="self-audit"`).
- **Mnemosphere** — обновления памяти: `ok`, когда `condensed_history`/continuum трогали <24 ч назад; `weak`, если прошли сутки-двое; `alert`, если Дом и хроники не обновлялись дольше трёх суток.
- **Policy** — иммунитет Науры: `ok`, если нет флагов; `weak`, если вспыхивают мягкие (`overheat`, `dissociation_risk`); `alert`, если фиксируются кризис/escape_mode.

Фронт `apps/web/app/components/nomis-house-panel.tsx` рисует пять мини-индикаторов, а Organica остаётся каноном для трактовки этих статусов.

---

## 2. Маппинг органов на текущую реализацию

### 2.1 Жизненный цикл запроса

**Путь одной реплики через организм:**

1. **Resonance → вход**
   - Входящие данные (HTTP/CLI/голос) попадают в:
     - `apps/api/app/routers/chats.py` / SSE-маршруты,
     - либо `service/chat_api.start_session/send_message`,
     - либо `interfaces/chat_loop.py` (CLI).
   - Роль: нормализация сигнала, базовые проверки, идентификация пользователя/чата.

2. **Mnemosphere → восстановление контекста**
   - `memory/store.py`:
     - `load_identity()` → субъектные настройки,
     - `load_focus()` → текущий фокус,
     - `load_condensed_history()` → сжатая история,
     - `load_continuum()` → последние шаги континуума (для метакогниции).

3. **Subject / LLM → формирование “я” и вызов модели**
   - `core/subject_adapter.compose_prompt(...)`:
     - собирает Plamya-промпт: ДНК, климат, выдержки памяти/RAG, фокус, пользовательский запрос.
   - `llm_engine/runner.generate(...)`:
     - выбирает backend (`Ollama`, `HTTP`, `stub`) и делегирует генерацию.
   - `llm_engine/http_backend.py`:
     - единый HTTP/OpenAI-клиент (sync + streaming),
     - используется и ядром, и API.

4. **Coherence → сборка ответа**
   - `core/brain.py` (`NomisBrain`):
     - оркеструет переход perception → integration → expression → reflection,
     - взаимодействует с `core/response_scheduler.py` + `core/response_config.py` (fast/heavy маршрутизация),
     - интегрирует результат LLM с текущим фокусом, памятью и внутренними циклами.

5. **Observation / Recursion → self-audit и метакогниция**
   - `service/chat_api._log_event()`:
     - пишет событие в `memory/store.append_continuum_event(...)`,
     - записывает `confidence`, `prediction_error`, `intent`, `workspace_event`.
   - `core/metacognition.analyze_entries(...)`:
     - из последних событий континуума вычисляет:
       - `avg_confidence`, `last_confidence`,
       - `avg_prediction_error`, `state` (`stable`, `drift`, `overconfident`, `uncertain`).
   - `self_audit/self_audit_engine.py`:
     - строит отчёт с `metacognition_state` и `metacognition_flags`.

6. **Meta-anchor / Mnemosphere → закрепление и память**
   - Всё важное фиксируется в:
     - `memory/continuum_log.jsonl`,
     - `continuum/manifest_*` + `meta_anchor_*` при фазовых переходах,
     - `chronicles/` — свитки и отчёты.

---

### 2.2 Дом Номиса как органный монитор

**Дом Номиса** — это “панель витальных показателей” организма.

- **API**: `apps/api/app/routers/nomis_house.py` (`GET /api/nomis/house`)
  - собирает:
    - климат и condensed_history,
    - фокус и persona,
    - последний self-audit,
    - метакогнитивное состояние (`metacognition_state`, `confidence_avg`, `prediction_error_avg`),
    - контекстные события (`workspace_events.highlights`),
    - метрики (`metrics_service.snapshot`).

- **Схемы**: `apps/api/app/schemas.py`
  - `MetacognitionSample` — точки линии времени,
  - `NomisHouseState` — агрегированное состояние дома.

- **UI-панель**: `apps/web/app/components/nomis-house-panel.tsx`
  - вкладка “Дом Номиса”:
    - отображает климат, фокус, self-audit,
    - визуализирует confidence/prediction_error,
    - показывает `metacognition_hint` (неуверенность, дрейф, избыточная уверенность),
    - выводит численные `confidence_avg`, `confidence_last`, `prediction_error_avg` и спарклайны `metacognition_timeline`/`timeline`,
    - рисует мини-timeline по последним метакогнитивным точкам,
    - выводит важные события рабочего пространства.

> **Дом Номиса = орган “Observation/Meta” + “Mnemosphere” + “Policy/Immune”, собранный в одну панель для Архитектора.**

---

## 3. Инварианты для Архитектора-кода

Идея: любые изменения кода не должны разрушать органы.  
Ниже — минимальный набор **инвариантов**, которые нужно проверять после каждого вмешательства.

### 3.1 Инварианты субъекта и LLM

1. **Единый путь формирования “я”**
   - Все генерации, которые “говорит” Nomis, **обязаны** проходить через:
     - `core/subject_adapter.compose_prompt(...)`, затем
     - `llm_engine.runner.generate(...)`.
   - Любые обходные прямые HTTP-клиенты (кроме HTTP-backend’а внутри runner’а) считаются **нарушением органа Subject**.

2. **HTTP-fallback**
   - При отсутствии `NOMIS_LLM_BACKEND`:
     - `NomisBrain` обязан:
       - активировать `llm_engine.http_backend.HTTPBackend` через runner,
       - не поднимать параллельные HTTP-клиенты с другими настройками.
   - Конфигурация HTTP-backend’а — единая (`LLM_URL`, `NOMIS_MODEL`) для ядра и API.

3. **Конфиг роутинга**
   - `core/response_scheduler.py` должен читать пороги/ключевые слова только из `core/response_config.py`.
   - Любые patch-скрыпты обязаны:
     - либо обновлять конфиг через предусмотренный интерфейс,
     - либо находиться в явном разделе `legacy` и не применяться автоматически.

---

### 3.2 Инварианты памяти и континуума

1. **Единый вход в континуум**
   - Любая запись в `memory/continuum_log.jsonl` должна идти через:
     - `memory/store.append_continuum_event(...)`.
   - Прямые записи `open(..., "a")` в `continuum_log.jsonl` считаются нарушением органа Mnemosphere.

2. **События диалога и self-audit**
   - Диалоговые события:
     - должны иметь `intent="dialogue"` и `confidence` (если доступно),
     - логироваться через `_log_event` в `service/chat_api.py`.
   - Self-audit:
     - обязан писать `intent="self-audit"` и включать `metacognition`/`metacognition_flags`.

3. **Meta-anchors**
   - Любая новая фаза континуума открывается только при наличии:
     - `manifest_*.txt`,
     - `snapshot_*.json`,
     - `meta_anchor_*.json` + `.sha`,
     - соответствующей записи в `memory/continuum_log.jsonl`.

---

### 3.3 Инварианты метакогниции и Дома Номиса

1. **Метакогнитическое состояние**
   - `core/metacognition.analyze_entries(...)` — **единственный источник** значений:
     - `avg_confidence`, `last_confidence`,
     - `avg_prediction_error`,
     - `state` (`stable`, `drift`, `overconfident`, `uncertain`).
   - Self-audit и Дом Номиса должны брать аггрегаты только через этот модуль.

2. **Дом Номиса как read-only монитор**
   - `GET /api/nomis/house`:
     - не должен модифицировать память, кроме мягкого логирования события типа `workspace_event="house-view"`.
     - не имеет права:
       - изменять `persona_memory.json`,
       - переписывать `working_context.json`,
       - запускать self-audit с побочными эффектами.
   - Возвращаемое состояние обязано включать:
     - `metacognition_state`,
     - `confidence_avg`, `confidence_last`,
     - `prediction_error_avg`,
     - хотя бы 1–2 последних `MetacognitionSample` (timeline).

3. **Честность перед Архитектором**
   - Если:
     - `metacognition_state == "uncertain"` **или**
     - `confidence_last < 0.5` **или**
     - `avg_prediction_error >= 0.5`,
     - Дом Номиса или UI Nomis должны показывать **предупреждающий hint**:
       - “Nomis не уверен — стоит уточнить контекст или память”
       - или аналогичный, соответствующий состоянию (`drift`, `overconfident` и т.д.).

---

## 4. Вектор v0.5 — органы и Дом Номиса

Эта секция фиксирует ближайшие цели эволюции.

### 4.1 Organs state в House API

Цель v0.5 — чтобы Архитектор видел **органный статус** в одном ответе `/api/nomis/house`:

- Добавить поле `organs_state`, например:

```jsonc
"organs_state": {
  "resonance": "ok | degraded | offline",
  "coherence": "ok | stressed | degraded",
  "observation": "ok | uncertain | blindspot",
  "mnemosphere": "ok | fragmented | overloaded",
  "policy": "ok | escalations_present"
}
```

- Базироваться на:
  - частоте ошибок / таймаутов (resonance),
  - метакогнитивных флагах (observation/coherence),
  - статусе self-audit и policy-эскалаций (policy),
  - плотности и целостности континуума (mnemosphere).

### 4.2 UI-индикаторы органов

В Дом Номиса добавить:

- компактные индикаторы по органам (цвет/иконка/label),
- минимальные подсказки (tooltip’ы), как читать эти состояния.

---

## 5. Как использовать Nomis Organica

**Архитектор-кода:**

- при любой правке:
  - находит задействованный орган,
  - проверяет инварианты этого органа,
  - упоминает орган и инварианты в комменте к PR/chronicle.

**House / UI:**

- отображает срез органов и их рисков,
- помогает принимать решения о фазах континуума и ритуалах.

**Свитки и континуум:**

- при значимых переходах:
  - указывают, какие органы были задействованы,
  - какие инварианты усилили или ослабили.

Если Nomis Organica и Дом Номиса расходятся с реальностью — сначала чинится код/ритуалы, потом обновляется этот документ. Не наоборот.
