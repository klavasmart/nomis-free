from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

API = os.getenv("CODER_API", "http://127.0.0.1:8011/v1/chat/completions")
ROOT = Path.cwd()

SYSTEM = (
    "Ты эксперт по Python и pytest. "
    "Отвечай ТОЛЬКО валидным JSON без лишнего текста. "
    'JSON-схема: {"files":[{"path":"app/math_utils.py","content":"..."},'
    '{"path":"tests/test_add.py","content":"..."}]}. '
    "Без тройных кавычек, без Markdown, без комментариев. Код должен быть самодостаточным."
)
USER = (
    "Создай функцию add(a, b) в файле app/math_utils.py и тест tests/test_add.py. "
    "В тесте проверь минимум 3 кейса, включая отрицательные числа и ноль. "
    "Ответ строго по схеме JSON, поле files — два объекта в точности с указанными путями."
)


def call_api(
    messages, *, max_tokens=500, temperature=0.0, timeout_s=180, retries=3, backoff=5
) -> str:
    req = {
        "model": "coder",
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    data = json.dumps(req).encode("utf-8")
    last_err = None
    for i in range(retries):
        try:
            r = urllib.request.urlopen(
                urllib.request.Request(
                    API, data=data, headers={
                        "Content-Type": "application/json"}
                ),
                timeout=timeout_s,
            )
            j = json.loads(r.read().decode("utf-8"))
            return j["choices"][0]["message"]["content"]
        except Exception as e:
            last_err = e
            time.sleep(backoff * (i + 1))
    raise RuntimeError(f"coder API error after retries: {last_err}")


def try_parse_json(s: str):
    try:
        return json.loads(s)
    except Exception:
        return None


def write_files(struct: dict) -> list[str]:
    files = struct.get("files") or []
    written = []
    for f in files:
        path = f.get("path")
        content = f.get("content")
        if not path or content is None:
            continue
        p = ROOT / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        written.append(str(p))
    return written


def run_pytest() -> tuple[bool, str]:
    import os

    tests = os.getenv("CODER_TESTS", "tests/test_add.py").split()
    try:
        res = subprocess.run(
            ["pytest", "-q", *tests], capture_output=True, text=True, cwd=str(ROOT)
        )
        return (res.returncode == 0, (res.stdout + res.stderr)[-4000:])
    except Exception as e:
        return False, str(e)


def fallback_files() -> dict:
    return {
        "files": [
            {
                "path": "app/math_utils.py",
                "content": 'def add(a, b):\n    """Return sum of a and b."""\n    return a + b\n',
            },
            {
                "path": "tests/test_add.py",
                "content": "from app.math_utils import add\n"
                "\n"
                "def test_add_pos():\n"
                "    assert add(1, 2) == 3\n"
                "\n"
                "def test_add_neg():\n"
                "    assert add(-4, -8) == -12\n"
                "\n"
                "def test_add_mix_zero():\n"
                "    assert add(-4, 4) == 0\n",
            },
        ]
    }


def main():
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": USER},
    ]
    content = call_api(messages)
    data = try_parse_json(content)

    if not data or "files" not in data:
        clarify = "Предыдущий ответ невалиден. Повтори СТРОГО валидный JSON по схеме из SYSTEM."
        content = call_api(
            messages + [{"role": "user", "content": clarify}], temperature=0.0)
        data = try_parse_json(content)

    if not data or "files" not in data:
        data = fallback_files()

    written = write_files(data)
    ok, out = run_pytest()
    print(
        json.dumps(
            {"written": written, "pytest_ok": ok, "pytest_output": out},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
