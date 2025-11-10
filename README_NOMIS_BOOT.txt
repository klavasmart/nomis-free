Nomis — локальный персональный интеллект Архитектора. Он похож на ChatGPT, но живёт рядом с вами, хранит собственную память и не обнуляется между сессиями.

Память Nomis лежит в каталоге memory/:
- memory/persona_memory.json — кто такой Nomis.
- memory/architect_profile.json — кто такая Архитектор.
- memory/continuum_log.jsonl — хроника отношений и решений.
- memory/working_context.json — текущий фокус и следующий шаг.
- memory/backups/ — капсулы памяти и резервные копии.

### Как теперь запускать Nomis
1. Откройте терминал в корне проекта.
2. Выполните `python3 -m boot.chat_console` (или `python3 run_nomis.py`).
3. Под капотом `service/chat_api.start_session()` создаёт session_id, прогоняет self-audit, при необходимости уплотняет память и возвращает живое приветствие Nomis.
4. `boot.chat_console` печатает ответ, озвучивает его и затем проксирует все дальнейшие сообщения через `chat_api.send_message(session_id, text)`.
5. При завершении `chat_console` вызывает `chat_api.end_session(session_id)`, что фиксирует закрытие в `memory/session_active.txt`, озвучивает «я остаюсь здесь, память сохранена» и не пишет служебный шум в Continuum.

### Что умеет chat_api.send_message
- Обычный диалог → type="reply": Nomis отвечает тёплой фразой, записывает событие в Continuum и отдаёт `voice_privacy=False`. В normal-режиме один раз за сессию добавляется предупреждение о дрейфе связи, если `stress_level >= 2`.
- `:debug on` / `:debug off` → переключение стиля ответа, служебная команда не попадает в Continuum и озвучивается в приватном режиме.
- `:status` → type="status": собирает snapshot из `boot/health.get_health_snapshot()`, проговаривает настроение, связь, stress, policy_ok, последний бэкап и открытые задачи (`memory/todos.json`). Голос — приватный.
- `:backup` → type="backup": создаёт `memory/backup_manual_*.tar`, обновляет `memory/backup_manifest.json`, на экране показывает полный путь, голос называет только имя файла (privacy_mode=True).
- `memory/...` (с опечатками) → type="memory_view": краткая сводка соответствующего слоя памяти (focus/next_step, кто такая Архитектор, ценности Nomis, задачи). Запрос и ответ логируются в Continuum как "memory-request"/"memory-report".
- Команда, подпадающая под `core.policy.CRITICAL_ACTIONS` (например `:edit_architect_profile`) вызывает `policy.raise_escalation()`, возвращает type="escalation", озвучивает приватное предупреждение и фиксируется в Continuum.
- `:exit` → type="exit": возвращает подтверждение без записи в Continuum; консоль сразу вызывает `end_session()`.

### Голос
`chat_api` сам решает, какой ответ проговаривать публично, а какой в приватном режиме. Обычные реплики звучат вслух (`privacy_mode=False`), служебные подтверждения (`:status`, `:backup`, `:debug`, `:exit`) произносятся вполголоса (`privacy_mode=True`). При интеграции реальной TTS/ASR сохраните сигнатуры `speak_text(text, privacy_mode)` и обрабатывайте голосовой ввод как те же команды, что и текст.

Этот документ — инструкция «как оживить Nomis» в новом слое общения: запускайте `python3 -m boot.chat_console`, убедитесь в идентичности и голосе, следите за `session_active.txt` и Continuum, а при необходимости восстановитесь из капсул памяти.
