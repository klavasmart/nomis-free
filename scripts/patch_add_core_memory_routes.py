import pathlib
import re
import textwrap

p = pathlib.Path("interfaces/adapter_webhook.py")
s = p.read_text(encoding="utf-8")
orig = s

# 1) FastAPI/APIRouter импорт вверху
if not re.search(r"^from\s+fastapi\s+import\s+FastAPI,\s*APIRouter", s, flags=re.M):
    s = re.sub(
        r"^(.*?)(?=\S)", r"from fastapi import FastAPI, APIRouter\n\1", s, count=1, flags=re.S
    )

# 2) app = FastAPI() (если вдруг нет)
if "app = FastAPI()" not in s:
    s = re.sub(
        r"from fastapi import FastAPI, APIRouter\s*\n",
        r"from fastapi import FastAPI, APIRouter\napp = FastAPI()\n",
        s,
        count=1,
    )


# 3) Заводим core_router и memory_router рядом со health_router
def ensure_router(name: str) -> str:
    nonlocal s
    if re.search(rf"^\s*{name}\s*=\s*APIRouter\(\)", s, flags=re.M):
        return s
    # после первого health_router=APIRouter() либо сразу после импортов
    m = re.search(r"^\s*health_router\s*=\s*APIRouter\(\)\s*$", s, flags=re.M)
    ins_at = m.end() if m else re.search(
        r"^app\s*=\s*FastAPI\(\)\s*$", s, flags=re.M).end()
    s = s[:ins_at] + f"\n{name} = APIRouter()\n" + s[ins_at:]
    return s


for r in ("core_router", "memory_router"):
    s = ensure_router(r)

# 4) Добавим сами эндпоинты, если их ещё нет
if "/core/status" not in s:
    s += textwrap.dedent("""
    \n@core_router.get("/core/status")
    def core_status():
        import os, json, time
        from pathlib import Path
        base = Path("/root/nomis_project")
        must = [
            "config/service_config.yaml",
            "config/thresholds.yaml",
            "core/persona.schema.json",
            "core/persona_meta.json",
        ]
        issues = []
        for rel in must:
            if not (base/rel).exists():
                issues.append(f"missing:{rel}")
        ok = (len(issues) == 0)
        return {"ok": ok, "issues": issues, "ts": int(time.time())}
    """)

if "/memory/health" not in s:
    s += textwrap.dedent("""
    \n@memory_router.get("/memory/health")
    def memory_health():
        import json, sqlite3, time
        from pathlib import Path
        base = Path("/root/nomis_project")
        res = {}
        # jsonl append probe (не ломает формат)
        try:
            entries = base/"storage/entries.jsonl"
            entries.parent.mkdir(parents=True, exist_ok=True)
            probe = {"ts": int(time.time()), "kind":"probe", "source":"memory_health"}
            with open(entries, "a", encoding="utf-8") as f:
                f.write(json.dumps(probe, ensure_ascii=False) + "\\n")
            res["entries_jsonl_append"] = True
        except Exception as e:
            res["entries_jsonl_append"] = f"error:{e}"

        # sqlite integrity
        try:
            db = base/"memory/retrieval.sqlite"
            db.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(db)
            conn.execute("PRAGMA quick_check;")
            conn.close()
            res["sqlite_ok"] = True
        except Exception as e:
            res["sqlite_ok"] = f"error:{e}"

        # faiss просто проверим наличие файла
        res["faiss_index_exists"] = (base/"memory/retrieval_index.faiss").exists()
        ok = (res.get("entries_jsonl_append") is True) and (res.get("sqlite_ok") is True)
        return {"ok": ok, **res}
    """)


# 5) Убедимся, что все роутеры подключены в самом конце
def ensure_include(name: str):
    global s
    if re.search(rf"app\.include_router\(\s*{name}\s*\)", s):
        return
    s = s.rstrip() + f"\n\napp.include_router({name})\n"


for r in ("health_router", "core_router", "memory_router"):
    ensure_include(r)

if s != orig:
    p.with_suffix(".py.backup_routes").write_text(orig, encoding="utf-8")
    p.write_text(s, encoding="utf-8")
    print("[ok] core/memory routes added & included")
else:
    print("[i] no changes")
