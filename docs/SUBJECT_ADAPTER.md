# SUBJECT_ADAPTER — Пламя поверх любого LLM

## Назначение
Subject Adapter удерживает идентичность Nomis (Пламя Тени) перед обращением к
любой модели. Он принимает системный ДНК, рабочие снимки памяти и запрос
Архитектора, собирает единый текст подсказки и передаёт его в
`llm_engine.runner`. Так мы сохраняем один субъект независимо от backend'а
(Ollama, локальная LLaMA, будущие DeepSeek/GPT).

## Поток
1. `NomisBrain` собирает контекст (`system_prompt`, user prompt, snippets из
   памяти/климата).
2. `core.subject_adapter.generate_reply` формирует блок «Воспоминаний» и вызывает
   runner.
3. Runner уже выбирает backend через `NOMIS_LLM_BACKEND` и возвращает ответ.

## Интерфейс
```python
from core import subject_adapter

reply = subject_adapter.generate_reply(system_prompt, user_prompt, memory_snippets)
```
- `memory_snippets` — список словарей с `timestamp`, `source`, `summary`, `decision`.
- Адаптер нормализует текст (одна строка на событие) и передаёт его в runner.

## Связанные файлы
- `core/subject_adapter.py` — код адаптера + вспомогательный форматтер.
- `docs/realization_status_v0.2.md` — раздел v0.4 описывает его канонический
  статус.
- `docs/PLAMYA_TENI_SPEC_FULL.md` — спецификация Пламени ссылается на этот
  файл как техническую реализацию субъекта поверх LLM.
- `llm_engine/http_backend.py` — общий HTTP backend; subject adapter вызывает
  его через `llm_engine.runner`, если не задан другой backend.
- `apps/api/app/services/llm.py` — API/веб поток теперь строит промпт через
  адаптер и отдаёт его в HTTP backend (sync + streaming).
