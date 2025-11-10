from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Nomis API")


class TalkReq(BaseModel):
    text: str
    path: str | None = None


@app.get("/")
def root():
    return {"service": "Nomis API", "status": "ok"}


@app.post("/talk")
def talk(req: TalkReq):
    try:
        from core.orchestrator import Orchestrator

        orch = Orchestrator()
        resp = orch.talk(req.text, path=req.path)
        return {"response": resp}
    except Exception as e:
        return {"error": str(e)}
