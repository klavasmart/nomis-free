from fastapi import FastAPI

# Базовый app берём из существующего сервиса, иначе делаем fallback
try:
    from interfaces.nomis_service import app as base_app
except Exception:
    try:
        from interfaces.adapter_webhook import app as base_app
    except Exception:
        base_app = FastAPI(title="Nomis Web (fallback)")

app = base_app

# Подключаем роутеры
try:
    from interfaces.routers.memory_routes import router as memory_router

    app.include_router(memory_router)
except Exception:
    pass

try:
    from interfaces.routers.health_routes import router as health_router

    app.include_router(health_router)
except Exception:
    pass

try:
    from interfaces.routers.process_routes import router as process_router

    app.include_router(process_router)
except Exception:
    pass
