from fastapi import FastAPI
from interfaces import adapter_memory_api

app = FastAPI(title="Nomis Core API")
app.include_router(adapter_memory_api.router)

@app.get("/")
def root():
    return {"message": "Nomis Core is alive"}
