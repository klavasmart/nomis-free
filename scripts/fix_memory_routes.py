import pathlib
import re
import textwrap

p = pathlib.Path("interfaces/adapter_webhook.py")
s = p.read_text(encoding="utf-8")
orig = s

# вырежем любые битые/старые определения /append и /search под memory_router
for ep in ("append", "search"):
    s = re.sub(
        rf"\n@memory_router\.post\(\"/{ep}\"\)[\s\S]*?(?=\n@\w|^\Z)",
        "\n",
        s,
        flags=re.M,
    )

block = """
@memory_router.post("/append")
def memory_append(entry: dict):
    # простой JSONL-аппенд в storage/entries.jsonl
    root = pathlib.Path(__file__).resolve().parents[1]
    path = root / "storage" / "entries.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    import json
    with path.open("a", encoding="utf-8") as f:
        json.dump(entry, f, ensure_ascii=False)
        f.write("\\n")
    return {"ok": True, "path": str(path), "size_bytes": path.stat().st_size}

@memory_router.post("/search")
def memory_search(body: dict):
    # тупой поиск по подстроке в content/text; k по умолчанию = 5
    import json
    q = str(body.get("query") or "").strip().lower()
    k = int(body.get("k", 5))
    root = pathlib.Path(__file__).resolve().parents[1]
    path = root / "storage" / "entries.jsonl"
    hits = []
    if q and path.exists():
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                text = (obj.get("content") or obj.get("text") or "")
                if q in str(text).lower():
                    hits.append(obj)
                    if len(hits) >= max(1, k):
                        break
    return {"ok": True, "hits": hits}
"""

# вставим блок перед include_router(memory_router) (если найдём), иначе в самый конец
m = re.search(r"\n\s*app\.include_router\(\s*memory_router\s*\)", s)
ins_at = m.start() if m else len(s)
s = s[:ins_at] + "\n" + textwrap.dedent(block).strip() + "\n\n" + s[ins_at:]

if s != orig:
    p.with_suffix(".py.bak_memfix").write_text(orig, encoding="utf-8")
    p.write_text(s, encoding="utf-8")
    print("[ok] memory routes fixed and added")
else:
    print("[i] no changes needed")
