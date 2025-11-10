# Nomis Web API (MVP foundations)

This service exposes the chat/message/file APIs described in the GPTChat-style brief. It is
deployed as a FastAPI application with SQLModel + Alembic migrations and is the backend
for the new web client in `apps/web`.

## Quick start

```bash
# 1. Create virtualenv / install deps
pip install -r requirements.txt

# 2. Run migrations (creates storage/nomis_web.db)
cd apps/api
alembic upgrade head

# 3. Start the API (default: http://127.0.0.1:8081)
uvicorn app.main:app --reload --port 8081
```

The default SQLite database lives under `storage/nomis_web.db`. Override via
`NOMIS_WEB_DATABASE_URL`.

## API surface (MVP)

* `GET /api/chats` — list chats
* `POST /api/chats` — create
* `GET /api/chats/{id}` — chat with messages
* `PATCH /api/chats/{id}` — rename/archive
* `DELETE /api/chats/{id}`
* `GET /api/chats/{id}/messages`
* `POST /api/chats/{id}/messages` — SSE stream (placeholder generator) / `?sync=1` для синхронной заглушки
* `POST /api/chats/{id}/messages/cancel`
* `POST /api/files` — upload attachment (multipart)
* `GET /api/files/{id}` — download
* `GET /api/models` — список доступных моделей (stub)
* `GET /api/settings` / `PATCH /api/settings/{key}`
* `GET /health`

Streaming uses SSE (`text/event-stream`) with `chunk` and `done` events. In MVP the stream
is filled with a deterministic placeholder until the Nomis reasoning core is wired in.

## Project layout

```
apps/api/app
├── core        # config + database helpers
├── models      # SQLModel tables
├── routers     # FastAPI routers
├── schemas     # pydantic responses
└── main.py     # entrypoint
apps/api/alembic
├── env.py
└── versions/0001_init_schema.py
```

## Next steps

* Replace `_fake_stream` with real Nomis brain output
* Add authentication + multi-user support
* Move storage to PostgreSQL once production ready
