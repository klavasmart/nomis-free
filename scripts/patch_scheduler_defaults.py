import pathlib
import re

fp = pathlib.Path("core/response_scheduler.py")
s = fp.read_text(encoding="utf-8")

# подменим инициализацию heavy_keywords
s = re.sub(
    r"hw\s*=\s*self\.thresholds\.get\(\"heavy_keywords\",\s*\[\]\)\s*or\s*\[\]",
    'hw = self.thresholds.get("heavy_keywords") or ["план","архитектур","архитектура","пайплайн","pipeline","rag","метрик","метрики","metrics","проект"]',
    s,
    count=1,
)

fp.write_text(s, encoding="utf-8")
print("[ok] ResponseScheduler: sane defaults for heavy_keywords")
