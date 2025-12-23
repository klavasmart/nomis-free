# SPEC: Streaming / SSE Contract

## 0. Purpose
Этот документ фиксирует контракт Server-Sent Events (SSE) между Nomis API (`/api/chats/{chat_id}/messages*`) и клиентами (web UI, CLI, инструменты). Контракт описывает формат событий, идентификаторы и ожидаемые побочные эффекты (см. `docs/APPENDIX_PERSISTENCE.md` для гарантий записи).

## 1. Transport
- **Protocol**: HTTP(S) + Server-Sent Events (RFC 8895).
- **Content-Type**: `text/event-stream; charset=utf-8`.
- **Encoding**: UTF-8, LF line endings (`\n`).
- **Reconnect policy**: клиент может переподключаться; сервер обязан быть идемпотентен по `request_id` (повторный POST с тем же `request_id` вернёт готовый ответ или 409 `pending`).

### 1.1 Message framing
Каждое SSE-событие имеет вид:
```
event: <type>
data: <json>

```
`data` **всегда** JSON-объект. Тип события (`event:`) управляющий; тело не содержит plain text.

## 2. Stream lifecycle (state machine)
```
init -> start -> streaming (chunk*) -> done
init -> start -> error
streaming -> error (в т.ч. cancelled)
```
Правило: поток всегда завершается **ровно одним** терминальным событием `done`, `error` или `cancelled`. После терминального кадра соединение закрывается.

## 3. Event types

### 3.1 `start`
- Отправляется ровно один раз в начале.
- Фиксирует идентификаторы и контекст модели.

Обязательные поля:
| Поле | Тип | Описание |
| --- | --- | --- |
| `type` | string | Всегда `start` (для JSON embedded readers). |
| `request_id` | string | Корреляция генерации (совпадает с `messages.request_id`). |
| `chat_id` | string (UUID) | Строковое значение `conversation_id` (=`chat_id`). |
| `message_id` | string (UUID) | Ассистентский `messages.id`, созданный заранее. |
| `parent_id` | string
tNullable | User message, на который ссылается ответ. |
| `meta.schema_version` | integer | Версия полезной нагрузки (начальная `1`). |

Опционально: `supersedes_id`, `regen_of`, `model` (копия `_model_meta`).

Пример:
```json
{
  "type": "start",
  "request_id": "req_dcb1...",
  "chat_id": "f1e2...",
  "message_id": "a5b6...",
  "parent_id": "c7d8...",
  "supersedes_id": null,
  "meta": {
    "schema_version": 1,
    "model": {"model_id": "nomis", "backend": "llama_cpp"}
  }
}
```

### 3.2 `chunk`
- Отправляется 0..N раз.
- Несёт приращение текста (`delta`).

Обязательные поля:
| Поле | Тип | Описание |
| --- | --- | --- |
| `type` | string | `chunk`. |
| `request_id` | string | Тот же идентификатор, что в `start`. |
| `delta` | string | Приращение текста (может содержать Markdown). |

Опционально: `seq` (монотонный счётчик), `usage_partial`, `meta_patch`.

Пример:
```json
{
  "type": "chunk",
  "request_id": "req_dcb1...",
  "delta": "Продолжение..."
}
```

### 3.3 `done`
- Терминальное событие при успехе.
- Гарантирует, что ассистентское сообщение сохранено (`messages.status='ok'`) и зафиксирован `dialogue_event` (best-effort, см. ниже).

Обязательные поля:
| Поле | Тип |
| --- | --- |
| `type` | `done` |
| `request_id` | string |
| `status` | string (`ok`) |
| `message_id` | string |
| `finish_reason` | string (`stop`, `reused`, `cancelled`) |
| `metrics` | object (`duration_ms`, `chunks`, `chars`, `backend_status` и т.п.) |
| `meta.schema_version` | integer |

Поле `content` опционально (Nomis UI перечитывает `/api/chats/{id}/messages` после `done`).

Пример:
```json
{
  "type": "done",
  "request_id": "req_dcb1...",
  "status": "ok",
  "message_id": "a5b6...",
  "finish_reason": "stop",
  "metrics": {"duration_ms": 1250, "chunks": 32, "chars": 9200},
  "meta": {"schema_version": 1}
}
```

### 3.4 `error`
- Терминальное событие при сбое или отмене.

Обязательные поля:
| Поле | Тип | Описание |
| --- | --- | --- |
| `type` | `error` |
| `request_id` | string |
| `status` | string (`error`) |
| `code` | string (например, `LLM_TIMEOUT`, `UPSTREAM_5XX`, `VALIDATION`). |
| `message` | string (user-facing) |

Опционально: `retryable`, `details` (без секретов), `meta.schema_version`.

Пример:
```json
{
  "type": "error",
  "request_id": "req_dcb1...",
  "status": "error",
  "code": "UPSTREAM_5XX",
  "message": "LLM backend returned 502",
  "retryable": true
}
```

### 3.5 `cancelled`
- Используется, если пользователь вызвал `/cancel`.
- Альтернативно может быть выражен через `error` с кодом `CANCELLED`; важно документировать поведение клиента.

Пример:
```json
{"type":"cancelled","request_id":"req_dcb1...","status":"cancelled"}
```

### 3.6 `reused`
- Emitted при replay (повторное использование готового ответа).
- Следует `chunk` (если есть текст) и предшествует `done`.

Пример:
```json
{"type":"reused","request_id":"req_dcb1...","status":"ok"}
```

## 4. Identities & correlation
| ID | Описание | Где генерируется | Где используется |
| --- | --- | --- | --- |
| `chat_id` (`conversation_id`) | UUID диалога. | `apps/api/app/routers/chats.py`. | В SSE payload, `dialogue_event.conversation_id`, House (`service/house.py`). |
| `request_id` | Идентификатор генерации; клиент может задавать сам. | Message router (`apps/api/app/routers/messages.py:260-405`). | SSE события, `messages.request_id`, cancel API, retry guard. |
| `message_id` | UUID ассистента. | Message router создаёт пустое сообщение перед LLM вызовом. | SSE `start/done`, DB row, regen. |

## 5. Persistence coupling
- `chunk` не создаёт отдельных записей; текст буфферизуется в памяти и в конце записывается через `_save_assistant`. Это гарантирует компактность (`docs/APPENDIX_PERSISTENCE.md`).
- `done` отправляется **после**:
  1. `_save_assistant` обновил `messages.content` + `status='ok'`.
  2. `safe_add_dialogue_event` зафиксировал ассистентскую реплику (best-effort: сбой логируется, но `done` всё равно отправляется).
- При `error` статус сообщения обновляется на `error`/`cancelled`, а клиент обязан показать `streamingError`.

## 6. Replay / reconnection
- Клиент может повторно вызвать POST с тем же `request_id`; если сервер уже завершил стрим, ответ будет отдан мгновенно (`reused` → `done`). Если генерация ещё идёт, сервер вернёт 409 `pending`.
- Поддержка SSE `Last-Event-ID` отсутствует; клиент при обрыве должен инициировать regen или повторить POST.

## 7. Backward compatibility
- Исторические клиенты ожидают последовательность `start → chunk* → done` и не умеют обрабатывать дополнительные типы. Поэтому новые события (`reused`, `cancelled`) должны иметь дефолтное поведение (клиент может их игнорировать, не теряя поток).
- `done` обязательно; отсутствие терминального события считается ошибкой сервера.

## 8. Security & privacy
- В `error.details` запрещено логировать секреты (промпты, токены API). Допустимы только общие примечания.
- `metrics` могут содержать агрегаты (`chunks`, `ttfb_ms`, `total_ms`), но не сырые промпты.
- Логи содержат `request_id`/`message_id`; они безопасны для трассировки.

## 9. Test cases
| Сценарий | Ожидания |
| --- | --- |
| Stream success | `start` → `chunk*` → `done`, `messages.status='ok'`. |
| Upstream error | `start` → `error`, `messages.status='error'`. |
| Client disconnect | Сервер продолжает писать и по завершении выдаёт `done`, БД содержит текст. Повторный POST с тем же `request_id` вернёт `reused`. |
| Cancel | `start` → `chunk*` → `cancelled` (или `error` с `code=CANCELLED`); `_set_status('cancelled')`. |
| Replay | Повторный POST должен вернуть последовательность `start` → `chunk` (полный текст) → `reused` → `done`. |

## 10. Pointers to implementation
- **Backend producer**: `llm.stream_response` + `_stream_proxy` (`apps/api/app/services/llm.py:225-466`) и `_llm_event_stream` (sync regen fallback) (`apps/api/app/routers/messages.py:189-247`).
- **Frontend consumer**: `apps/web/app/lib/sse.ts` and `useChatStore.runStream` (`apps/web/app/lib/store.ts:70-115`).
- **Persistence hooks**: `_save_assistant`, `_set_status`, `safe_add_dialogue_event`, `_persist_assistant_message` (`apps/api/app/services/llm.py:135-466`, `apps/api/app/routers/messages.py:135-224`).
- **Spec cross-reference**: гарантии записи и идентичности — `docs/APPENDIX_PERSISTENCE.md`; карта потоков — `docs/INDEX.md` (разделы Architecture/SSE); машинный контракт — `docs/schemas/sse_event.schema.json` + `docs/schemas/examples/*.json`.

> При изменении payload обязательно повышайте `meta.schema_version` и опишите миграцию для клиентов.
