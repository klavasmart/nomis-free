# Реальная архитектура проекта (сгенерирована из merge manifest)

Проект расположен в: `~/nomis_project`

Ниже — каталог и файлы с краткими пояснениями.

## Makefile

- `~/nomis_project/Makefile` — Шаблон команд для сборки/запуска/тестов.  _(статус: EXISTS)_

## README.md

- `~/nomis_project/README.md` — Общее описание проекта.  _(статус: EXISTS)_

## bootstrap.sh

- `~/nomis_project/bootstrap.sh` — Бутстрап (инициализация сервиса).  _(статус: EXISTS)_

## chronicles

- `~/nomis_project/chronicles/audit_log.md` — Лог аудита (append-only).  _(статус: EXISTS)_
- `~/nomis_project/chronicles/persona_history` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/chronicles/persona_history/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/chronicles/self_training_reports` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/chronicles/self_training_reports/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_

## ci

- `~/nomis_project/ci/github_actions_templates/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/ci/local_runner.sh` — Файл/ресурс проекта  _(статус: EXISTS)_

## cli

- `~/nomis_project/cli/commands` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/cli/commands/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/cli/nomisctl` — CLI-утилита управления Nomis (контроллер).  _(статус: EXISTS)_

## config

- `~/nomis_project/config/bootstrap.yaml` — Конфиг bootstrap.  _(статус: EXISTS)_
- `~/nomis_project/config/service_config.yaml` — Конфигурация сервисов.  _(статус: EXISTS)_
- `~/nomis_project/config/thresholds.yaml` — Пороговые значения/параметры.  _(статус: EXISTS)_

## core

- `~/nomis_project/core/deepecho.py` — Композиция памяти + тональности (deepecho).  _(статус: EXISTS)_
- `~/nomis_project/core/emotion_classifier.py` — Классификатор эмоций / тональности.  _(статус: EXISTS)_
- `~/nomis_project/core/integrity_check.py` — Проверки целостности системы.  _(статус: EXISTS)_
- `~/nomis_project/core/memory_maintainer.py` — Доступ/поддержка памяти (SQLite + FAISS).  _(статус: EXISTS)_
- `~/nomis_project/core/persona.schema.json` — Схема для persona.yaml.  _(статус: EXISTS)_
- `~/nomis_project/core/persona.yaml` — Декларация 'персоны' Nomis.  _(статус: EXISTS)_
- `~/nomis_project/core/persona_meta.json` — Метаданные персоны.  _(статус: EXISTS)_
- `~/nomis_project/core/reflection.py` — Механизмы самооценки/рефлексии.  _(статус: EXISTS)_
- `~/nomis_project/core/response_scheduler.py` — Scheduler FastPath / HeavyPath (основная логика ответов).  _(статус: EXISTS)_
- `~/nomis_project/core/self_audit.py` — Самостоятельный аудит/логика ревью.  _(статус: EXISTS)_
- `~/nomis_project/core/self_training.py` — Цикл self-training / дообучения.  _(статус: EXISTS)_

## docs

- `~/nomis_project/docs/API.md` — Markdown документ  _(статус: EXISTS)_
- `~/nomis_project/docs/ARCHITECTURE.md` — Markdown документ  _(статус: EXISTS)_
- `~/nomis_project/docs/OPERATIONS.md` — Markdown документ  _(статус: EXISTS)_
- `~/nomis_project/docs/ROADMAP.md` — Markdown документ  _(статус: EXISTS)_

## env-check.sh

- `~/nomis_project/env-check.sh` — Проверка окружения/зависимостей.  _(статус: EXISTS)_

## governance

- `~/nomis_project/governance/approvals_api.py` — API для утверждений/проверок.  _(статус: EXISTS)_
- `~/nomis_project/governance/audit_review_ui.py` — Python-скрипт  _(статус: EXISTS)_
- `~/nomis_project/governance/roles.yaml` — Роли и права (governance).  _(статус: EXISTS)_

## infra

- `~/nomis_project/infra/backup` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/infra/backup/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/infra/health_aggregator.py` — Агрегатор состояния сервисов.  _(статус: EXISTS)_
- `~/nomis_project/infra/supervisord.conf` — Конфигурация supervisord.  _(статус: EXISTS)_
- `~/nomis_project/infra/watchdog.py` — Health checks и рестарт-политики.  _(статус: EXISTS)_

## interfaces

- `~/nomis_project/interfaces/adapter_telegram.py` — Python-скрипт  _(статус: EXISTS)_
- `~/nomis_project/interfaces/adapter_voice.py` — Python-скрипт  _(статус: EXISTS)_
- `~/nomis_project/interfaces/adapter_webhook.py` — Python-скрипт  _(статус: EXISTS)_

## logs

- `~/nomis_project/logs/env_check.json` — Результат проверки окружения.  _(статус: EXISTS)_
- `~/nomis_project/logs/setup-report.json` — Отчёт установки.  _(статус: EXISTS)_

## media

- `~/nomis_project/media/generated` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/media/generated/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/media/generator/media_generator.py` — Генерация медиа (audio/video/image).  _(статус: EXISTS)_
- `~/nomis_project/media/manifest.json` — Манифест сгенерированных файлов.  _(статус: EXISTS)_

## memory

- `~/nomis_project/memory/entries.jsonl` — Файл/ресурс проекта  _(статус: EXISTS)_
- `~/nomis_project/memory/macro_summaries.json` — JSON файл/конфигурация  _(статус: EXISTS)_
- `~/nomis_project/memory/migrations` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/memory/migrations/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/memory/retrieval.sqlite` — SQLite база данных  _(статус: EXISTS)_
- `~/nomis_project/memory/retrieval_index.faiss` — FAISS индекс  _(статус: EXISTS)_
- `~/nomis_project/memory/trading_entries.jsonl` — Файл/ресурс проекта  _(статус: EXISTS)_
- `~/nomis_project/memory/trading_index.faiss` — FAISS индекс  _(статус: EXISTS)_

## models

- `~/nomis_project/models/fast_model/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/models/heavy_model/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/models/lora/candidate_YYYYMMDD_x/metadata.json` — JSON файл/конфигурация  _(статус: EXISTS)_
- `~/nomis_project/models/lora/candidate_YYYYMMDD_x/weights.pt` — Вес модели (PyTorch)  _(статус: EXISTS)_
- `~/nomis_project/models/lora/registry.json` — JSON файл/конфигурация  _(статус: EXISTS)_
- `~/nomis_project/models/trading_dl` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/models/trading_dl/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/models/trading_ml` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/models/trading_ml/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_

## observability

- `~/nomis_project/observability/grafana/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/observability/metrics_exporter.py` — Экспорт метрик для observability.  _(статус: EXISTS)_
- `~/nomis_project/observability/structured_logging.py` — Структурированный логгер.  _(статус: EXISTS)_

## plugins

- `~/nomis_project/plugins/plugin_spec.yaml` — YAML конфигурация  _(статус: EXISTS)_
- `~/nomis_project/plugins/sample_plugin.py` — Python-скрипт  _(статус: EXISTS)_

## post_install.sh

- `~/nomis_project/post_install.sh` — Шаги после установки.  _(статус: EXISTS)_

## prepare_models.sh

- `~/nomis_project/prepare_models.sh` — Скачивание/подготовка моделей.  _(статус: EXISTS)_

## security

- `~/nomis_project/security/backups_keys.json` — JSON файл/конфигурация  _(статус: EXISTS)_
- `~/nomis_project/security/keyring/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/security/threat_model.md` — Markdown документ  _(статус: EXISTS)_

## setup.sh

- `~/nomis_project/setup.sh` — Скрипт начальной установки.  _(статус: EXISTS)_

## tests

- `~/nomis_project/tests/e2e/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: EXISTS)_
- `~/nomis_project/tests/fixtures/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: EXISTS)_
- `~/nomis_project/tests/integration/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: EXISTS)_
- `~/nomis_project/tests/unit/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: EXISTS)_

## tools

- `~/nomis_project/tools/load_test.py` — Нагрузочное тестирование.  _(статус: EXISTS)_
- `~/nomis_project/tools/lora_ab_test.py` — Инструмент AB-тестирования LoRA.  _(статус: EXISTS)_
- `~/nomis_project/tools/reindex_embeddings.py` — Переиндексация embedding'ов (FAISS).  _(статус: EXISTS)_

## trading

- `~/nomis_project/trading/backtesting.py` — Backtest симуляции стратегий.  _(статус: EXISTS)_
- `~/nomis_project/trading/data_ingest.py` — Сбор котировок и новостей (Binance/Forex/RSS).  _(статус: EXISTS)_
- `~/nomis_project/trading/execution.py` — Execution (paper/live trade) симулятор.  _(статус: EXISTS)_
- `~/nomis_project/trading/feature_engine.py` — Построение признаков (TA, sentiment).  _(статус: EXISTS)_
- `~/nomis_project/trading/ml_models.py` — Обучение/инференс ML-моделей (XGBoost, RF и т.д.).  _(статус: EXISTS)_
- `~/nomis_project/trading/portfolio_manager.py` — Управление портфелем и риск-модуль.  _(статус: EXISTS)_

## translation_engine

- `~/nomis_project/translation_engine/audio` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/translation_engine/audio/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/translation_engine/config.json` — JSON файл/конфигурация  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/db/nomis_translation.sqlite` — SQLite база данных  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/models_cache` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/translation_engine/models_cache/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/translation_engine/requirements.txt` — Список Python-зависимостей.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/api.py` — API для translation engine.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/asr.py` — ASR (speech->text).  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/embeddings.py` — Генерация/индексация embedding'ов.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/faiss_index.py` — FAISS индекс и работа с ним.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/postedit_llm.py` — Постредактирование переводов LLM'ом.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/self_train_loop.py` — Цикл для self-training моделей.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/semantic_check.py` — Семантические проверки (косинус).  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/telegram_bot.py` — Интеграция Telegram для переводов/загрузок.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/train_lora.py` — Скрипт тренировки LoRA.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/translate.py` — Машинный перевод (MT).  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/tts.py` — TTS wrapper (Coqui или др.).  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/src/utils.py` — Вспомогательные функции.  _(статус: EXISTS)_
- `~/nomis_project/translation_engine/training_pool` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/translation_engine/training_pool/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
- `~/nomis_project/translation_engine/uploads` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/translation_engine/uploads/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_

## ui

- `~/nomis_project/ui/tui_dashboard.py` — TUI дашборд (в консоли).  _(статус: EXISTS)_
- `~/nomis_project/ui/web` — Файл/ресурс проекта  _(статус: DIR_OK)_
- `~/nomis_project/ui/web/.gitkeep` — Технический placeholder-файл для пустых директорий.  _(статус: COPIED_FILE)_
