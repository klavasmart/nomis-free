"""FastAPI entrypoint for Nomis Web API."""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .core.config import settings
from .core.cors import DEFAULT_CORS_ORIGINS, finalize_cors_origins
from .core.db import init_db
from .middlewares.observability import RequestLogMiddleware
from .middlewares.rate_limit import RateLimitMiddleware
from .middlewares.security import SecurityHeadersMiddleware
from .routers import (
    chats,
    files,
    messages,
    models,
    settings as settings_router,
    search,
    exporter,
    prompts,
    tools,
    metrics as metrics_router,
    retrieve,
    nomis_house,
    chat_stream,
)
from .routers.health_min import router as health_router


def _cors_origins() -> list[str]:
    origins = finalize_cors_origins(settings.cors_origins, allow_credentials=True, default=DEFAULT_CORS_ORIGINS)
    return origins or list(DEFAULT_CORS_ORIGINS)

def create_app(*, lifespan=None) -> FastAPI:
    try:
        init_db()
    except Exception as exc:  # pragma: no cover
        logging.exception("init_db failed", exc_info=exc)
        raise

    app = FastAPI(title="Nomis Web API", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware)

    if os.getenv("APP_ENABLE_OBS_MW", "1") not in {"0", "false", "False"}:
        app.add_middleware(RequestLogMiddleware)

    app.include_router(chats.router)
    app.include_router(messages.router)
    app.include_router(files.router)
    app.include_router(models.router)
    app.include_router(settings_router.router)
    app.include_router(search.router)
    app.include_router(exporter.router)
    app.include_router(prompts.router)
    app.include_router(tools.router)
    app.include_router(metrics_router.router)
    app.include_router(health_router)
    app.include_router(retrieve.router)
    app.include_router(chat_stream.router)

    app.include_router(nomis_house.router)
    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        message = str(exc)
        if 'file too large' in message.lower():
            return JSONResponse({'detail': message}, status_code=413)
        return JSONResponse({'detail': message}, status_code=400)

    @app.exception_handler(TypeError)
    async def type_error_handler(request: Request, exc: TypeError) -> JSONResponse:
        message = str(exc)
        if 'unsupported mime' in message.lower():
            return JSONResponse({'detail': message}, status_code=415)
        return JSONResponse({'detail': message}, status_code=400)

    @app.get("/health")
    def health() -> dict:  # pragma: no cover - trivial endpoint
        return {"ok": True}

    return app


app = create_app()
