import pathlib
import re
import textwrap

p = pathlib.Path("interfaces/adapter_webhook.py")
s = p.read_text(encoding="utf-8")

need_append = "/memory/append" not in s
need_search = "/memory/search" not in s

block = """
@memory_router.post("/append")
def memory_append(entry: dict):
    from core.memory_maintainer import MemoryMaintainer
    m = MemoryMaintainer()
    saved = m.add_entry(**entry)
    return {"ok": True, "saved": saved}

@memory_router.post("/search")
def memory_search(body: dict):
    from core.memory_maintainer import MemoryMaintainer
    q = str(body.get("query") or "")
    k = int(body.get("k", 5))
    m = MemoryMaintainer()
    return {"ok": True, "hits": m.search(q, top_k=max(1, k))}
"""

if need_append or need_search:
    # вставим перед include_router(...) в самом конце
    m = re.search(
        r"\n\s*# -----------------\s*include routers.*?app\.include_router", s, flags=re.S
    )
    if m:
        idx = m.start()
        s = s[:idx] + textwrap.dedent(block).strip() + "\n\n" + s[idx:]
    else:
        # не нашли маркер — просто добавим перед концом файла
        s = s.rstrip() + "\n\n" + textwrap.dedent(block).strip() + "\n"
    p.write_text(s, encoding="utf-8")
    print("[ok] memory routes added")
else:
    print("[i] memory routes already present")
