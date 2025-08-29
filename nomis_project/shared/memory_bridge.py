from pathlib import Path

def get_nomis_context(max_chars: int = 2000) -> str:
    root = Path("./memory/nomis")
    if not root.exists():
        return ""
    parts = []
    for name in ("README.md", "nomis_notes.txt"):
        f = root / name
        if f.exists():
            try:
                parts.append(f.read_text(encoding="utf-8")[:1000])
            except Exception:
                continue
    j = root / "nomis_entries.jsonl"
    if j.exists():
        try:
            lines = j.read_text(encoding="utf-8").strip().splitlines()
            tail = lines[-5:]
            parts.append("\n".join(tail))
        except Exception:
            pass
    joined = "\n\n".join(parts)
    if len(joined) > max_chars:
        return joined[-max_chars:]
    return joined
