import pathlib, re, textwrap, yaml
pp = pathlib.Path("interfaces/adapter_webhook.py")
s = pp.read_text(encoding="utf-8")

# импорт StreamingResponse
if "from starlette.responses import StreamingResponse" not in s:
    s = s.replace("from types import SimpleNamespace",
                  "from types import SimpleNamespace\nfrom starlette.responses import StreamingResponse")

# whoami
if '@core_router.get("/whoami")' not in s:
    where = s.find('@core_router.get("/status")')
    insert = '''
@core_router.get("/whoami")
def core_whoami():
    import yaml, pathlib
    p = pathlib.Path(__file__).resolve().parents[1] / "core" / "persona.yaml"
    data = {}
    if p.exists():
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except Exception:
            data = {}
    name = data.get("name") or data.get("title") or "Nomis"
    style = data.get("style") or data.get("voice") or {}
    return {"ok": True, "name": name, "style": style, "path": str(p), "exists": p.exists()}
'''
    s = s[:where] + insert + s[where:]

# SSE endpoint
if '@app.post("/process/sse")' not in s:
    s += '''
@app.post("/process/sse")
async def process_sse(req: Request):
    body = await req.json()
    text = str(body.get("text","")).strip()
    meta = body.get("meta") or {}
    MEM.add("user", text, meta)
    try:
        sched = _mk_scheduler()
        route = "heavy"  # стрим всегда heavy
        def gen():
            acc = ""
            try:
                for chunk in sched.heavy_stream(text, meta):
                    acc += chunk
                    yield chunk
            except Exception as e:
                err = f"\\n[fallback] {e}"
                acc += err
                yield err
            finally:
                MEM.add("assistant", acc.strip() or "(empty)", {"route": route, "stream": True})
        return StreamingResponse(gen(), media_type="text/plain; charset=utf-8")
    except Exception as e:
        msg = f"(sse fallback) {e}"
        MEM.add("assistant", msg, {"route":"fast","stream":True})
        return StreamingResponse(iter([msg]), media_type="text/plain; charset=utf-8")
'''
pp.write_text(s, encoding="utf-8")
print("[ok] adapter_webhook.py patched: SSE + whoami added")
