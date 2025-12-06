# Nomis Web API — дополнительные эндпоинты

## `GET /api/nomis/house`

Возвращает сводку «Дом Номиса»: климат, текущий фокус/персону, последний self-audit, хвост континуума и технические метрики. Эндпоинт используется правой панелью UI и обновляется по запросу (кеширование не нужно).

**Пример ответа**

```json
{
  "persona": {
    "name": "Nomis",
    "role": "постоянный интеллект",
    "mission": "помогать Архитектору"
  },
  "focus": {
    "actor": "Nomис",
    "text": "выравниваю континуум",
    "tags": ["continuum", "demo"],
    "source": "memory/working_context.json"
  },
  "climate": {
    "status": "stable",
    "tone": "спокойный",
    "comment": "Дом тих и собран",
    "last_update": "2025-11-22T12:00:00Z"
  },
  "self_audit": {
    "status": "ok",
    "last_run_at": "2025-11-22T10:00:00Z",
    "summary": "Соответствие сохранено",
    "flags": []
  },
  "continuum": {
    "recent_events": [
      {
        "id": "evt_001",
        "at": "2025-11-22T12:01:00Z",
        "intent": "dialogue",
        "source": "architect",
        "summary": "Архитектор проверил Дом Номиса"
      }
    ]
  },
  "metrics": {
    "last_request_id": "req_demo",
    "model": "nomis-llm-stub",
    "backend": "http",
    "ms_total": 120.0,
    "ms_ttfb": 50.0,
    "chunks": 2,
    "chars": 512
  }
}
```
