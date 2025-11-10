import pathlib
import re
import textwrap

p = pathlib.Path("interfaces/adapter_webhook.py")
s = p.read_text(encoding="utf-8")
orig = s

# 0) гарантируем наличие базового импорта и app = FastAPI()
if not re.search(r"^from\s+fastapi\s+import\s+.*\bFastAPI\b.*\bAPIRouter\b", s, flags=re.M):
    s = "from fastapi import FastAPI, APIRouter\n" + s
if "app = FastAPI()" not in s:
    # вставим после первой строки импортов
    lines = s.splitlines(True)
    ins = 0
    for i, l in enumerate(lines):
        if l.startswith(("from ", "import ")):
            ins = i + 1
        elif l.strip():
            break
    lines.insert(ins, "app = FastAPI()\n")
    s = "".join(lines)


def ensure_router(text: str, name: str) -> str:
    if re.search(rf"^\s*{name}\s*=\s*APIRouter\(\)\s*$", text, flags=re.M):
        return text
    # попытаемся поставить сразу после health_router = APIRouter()
    m = re.search(r"^\s*health_router\s*=\s*APIRouter\(\)\s*$",
                  text, flags=re.M)
    if m:
        return text[: m.end()] + f"\n{name} = APIRouter()\n" + text[m.end() :]
    # иначе — после объявления app = FastAPI()
    m = re.search(r"^\s*app\s*=\s*FastAPI\(\)\s*$", text, flags=re.M)
    if m:
        return text[: m.end()] + f"\n{name} = APIRouter()\n" + text[m.end() :]
    return text + f"\n{name} = APIRouter()\n"


# 1) создадим недостающие роутеры
for router_name in ("core_router", "memory_router"):
    s = ensure_router(s, router_name)

# 2) добавим обработчики, если их ещё нет
if not re.search(r'@core_router\.get\("/core/status"\)', s):
    s += textwrap.dedent("""
    \n@core_router.get("/core/status")
    def core_status():
        import time
        from pathlib import Path
        base = Path("/root/nomis_project")
        must = [
            "config/service_config.yaml",
            "config/thresholds.yaml",
            "core/persona.schema.json",
            "core/persona_meta.json",
        ]
        missing = [rel for rel in must if not (base/rel).exists()]
        return {"ok": len(missing) == 0, "issues": [f"missing:{m}" for m in missing], "ts": int(time.time())}
    """)

if not re.search(r'@memory_router\.get\("/memory/health"\)', s):
    s += textwrap.dedent("""
    \n@memory_router.get("/memory/health")
    def memory_health():
        import json, sqlite3, time
        from pathlib import Path
        base = Path("/root/nomis_project")
        res = {}

        # jsonl append probe
        try:
            entries = base/"storage/entries.jsonl"
            entries.parent.mkdir(parents=True, exist_ok=True)
            probe = {"ts": int(time.time()), "kind": "probe", "source": "memory_health"}
            with open(entries, "a", encoding="utf-8") as f:
                f.write(json.dumps(probe, ensure_ascii=False) + "\\n")
            res["entries_jsonl_append"] = True
        except Exception as e:
            res["entries_jsonl_append"] = f"error:{e}"

        # sqlite check
        try:
            dbp = base/"memory/retrieval.sqlite"
            dbp.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(dbp)
            conn.execute("PRAGMA quick_check;")
            conn.close()
            res["sqlite_ok"] = True
        except Exception as e:
            res["sqlite_ok"] = f"error:{e}"

        # faiss presence
        res["faiss_index_exists"] = (base/"memory/retrieval_index.faiss").exists()

        ok = (res.get("entries_jsonl_append") is True) and (res.get("sqlite_ok") is True)
        return {"ok": ok, **res}
    """)

# 3) подчистим возможные дубли include_router(...) и подключим в конце файла
s = re.sub(
    r"^\s*app\.include_router\(\s*(health_router|core_router|memory_router)\s*\)\s*$",
    "",
    s,
    flags=re.M,
)
s = (
    s.rstrip()
    + "\n\napp.include_router(health_router)\napp.include_router(core_router)\napp.include_router(memory_router)\n"
)

if s != orig:
    p.with_suffix(".py.backup_routes").write_text(orig, encoding="utf-8")
    p.write_text(s, encoding="utf-8")
    print("[ok] core/memory routes added & included")
else:
    print("[i] no changes")
