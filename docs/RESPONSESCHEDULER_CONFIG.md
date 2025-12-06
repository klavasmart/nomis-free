# ResponseScheduler Config (Design Note)

## Текущее состояние

Исторически пороги и поведение ResponseScheduler регулировались набором скриптов
(`scripts/patch_*`, `scripts/force_*`, `scripts/harden_process_routes.py`). Они
патчили Python-код, чтобы:

- менять `heavy_keywords`, лимиты fast/heavy;
- включать heavy-stream SSE (outline → heavy);
- временно отключать heavy при сбоях;
- править health-эндпоинты.

Последствия:

- нет единого источника правды (несколько patch-файлов правят разные константы);
- скрипты трудно переиспользовать; сложно понять, какие актуальны.

## Целевая схема

1. **Единый конфиг** — модуль `core/response_config.py` со структурой
   `ResponseRoutingConfig` + `load_response_config(thresholds: dict | None)`. В нём
   живут пороги fast/heavy, heavy keywords, токены ответов, время таймаутов и т.д.

2. **Обёртки вместо патчей** — любые существующие скрипты должны использовать
   API конфигурации, а не переписывать код `ResponseScheduler`. Например, вместо
   вставки Python-патча `ResponseScheduler.heavy_stream = ...` скрипт задаёт
   профиль через helper (будет добавлен на следующей итерации).

3. **Минимальный набор патчей** — оставить только утилиты для миграций/
   отладки (harden_process_routes.py, enable_streaming_sse.py). Остальные скрипты
   пометить как legacy (см. таблицу в docs/realization_status_v0.2.md).

## План миграции

1. Реализовать `core/response_config.py` и обновить `ResponseScheduler` — сделано.
2. Классифицировать патч-скрипты по статусам (config/hotfix/legacy). Записано в
   `docs/realization_status_v0.2.md`.
3. Переиздать активные скрипты как обёртки (текущий спринт):
   - `scripts/enable_streaming_sse.py`, `scripts/harden_process_routes.py` → пометка
     «использует конфиг», без правки `ResponseScheduler` напрямую.
   - `scripts/patch_sse_*`, `scripts/force_*` → объявить legacy, описать, что они
     станут no-op после перевода на конфиг.
4. Позже — вынести legacy-скрипты в docs/legacy/ или удалить.

## Конфигурация (сводка)

| Поле | По умолчанию | Описание |
| --- | --- | --- |
| `fast_path_max_chars` | 64 | Максимальная длина fast-запроса. |
| `heavy_keywords` | список (план, архитектура, rag, проект …) | Триггеры heavy-пути. |
| `detail_tokens` | см. `core/response_config.py` | Кол-во токенов для режимов brief/auto/deep. |
| `detail_instructions` | см. `core/response_config.py` | Доп. инструкции в системном промте. |
| `heavy_timeout_ms` | 30000 | Таймаут heavy-LLM. |
| `fallback_timeout_ms` | 20000 | Таймаут fallback outline. |
| `heavy_outline_deadline_ms` | 20000 | Дедлайн перед heavy. |
| `forced_heavy_delay_ms` | 0 или env `NOMIS_FORCE_HEAVY_DELAY_MS` | Искусственная задержка перед heavy. |

Пример использования — см. README или `core/response_config.py`.

## Практические инструкции

1. **Меняем пороги fast/heavy** — правим `core/response_config.py` или вызываем
   `load_response_config({...})` с нужными значениями, затем перезапускаем сервис.
2. **Не используем** legacy-патчи (`scripts/patch_sse_*`, `scripts/force_*`) — они
   остаются для истории и будут удалены после миграции.
3. **Включение streaming SSE** — `scripts/enable_streaming_sse.py` теперь создает
   scheduler через конфиг, без прямого monkeypatch кода.
