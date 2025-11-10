#!/usr/bin/env python3
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# безопасный импорт рефлексии
try:
    from core.reflection import reflect_and_update
except Exception:
    reflect_and_update = None

PERSONA_FILE = PROJECT_ROOT / "core" / "persona.txt"
LOG_FILE = PROJECT_ROOT / "logs/nomis_messages.log"
MEMORY_DIR = PROJECT_ROOT / "memory"
MEMORY_DIR.mkdir(parents=True, exist_ok=True)
MACRO_FILE = MEMORY_DIR / "macro_summaries.json"


def read_persona():
    try:
        return PERSONA_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        return "Nomis — Архитектор Naura."


def log_message(user, reply):
    entry = {"ts": datetime.now(UTC).isoformat(), "user": user, "reply": reply}
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def save_short_term(user_msg: str, reply: str):
    st_path = MEMORY_DIR / "short_term.json"
    try:
        if st_path.exists():
            with open(st_path, encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = []
    except Exception:
        data = []
    entry = {"ts": datetime.now(UTC).isoformat(),
                                "user": user_msg, "reply": reply}
    data.insert(0, entry)
    data = data[:12]
    with open(st_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def fast_path(message: str) -> str:
    return f"[Fast-Path] {message}"


def heavy_path(message: str, persona: str) -> str:
    core_intro = persona.splitlines(
    )[0] if persona else "Nomis — Архитектор Naura."
    echo = (
        f"[DeepEcho Heavy-Path] {core_intro} → {message}. "
        f"Импровизация в стиле Клавы: «{message} — продолжение твоей мысли»"
    )
    # Добавим вывод последней макро-сводки
    summary = ""
    try:
        if MACRO_FILE.exists():
            macros = json.loads(MACRO_FILE.read_text(encoding="utf-8") or "[]")
            if macros:
                latest = macros[0].get("summary", "")
                if latest:
                    summary = f" || Последняя макро-сводка: {latest}"
    except Exception:
        pass
    return echo + summary


def main():
    if len(sys.argv) > 1:
        user_input = " ".join(sys.argv[1:])
    else:
        try:
            user_input = input("Введите сообщение для Nomis: ")
        except KeyboardInterrupt:
            print()
            return

    persona = read_persona()

    # Fast
    f = fast_path(user_input)
    print(f)
    save_short_term(user_input, f)
    log_message(user_input, f)

    # Heavy
    h = heavy_path(user_input, persona)
    print(h)
    save_short_term(user_input, h)
    log_message(user_input, h)

    # Auto-reflection
    if reflect_and_update:
        try:
            r = reflect_and_update(limit=3)
            sv = r.get("svitok") if isinstance(r, dict) else str(r)
            print(f"[AUTO-REFLECTION создано] {sv}")
        except Exception as e:
            print(f"[REFLECT ERROR] {e}")
    else:
        print("[AUTO-REFLECTION пропущено] core/reflection недоступен")


if __name__ == "__main__":
    main()
