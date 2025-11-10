#!/usr/bin/env python3
import json
import logging
import subprocess
import sys
from pathlib import Path

from architect.deepseek_engine import DeepseekEngine

LOG_FILE = "ark_agent.log"
logging.basicConfig(
    filename=LOG_FILE, level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s"
)


def run_shell(cmd: str) -> dict:
    logging.info(f"Running shell command: {cmd}")
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    result = {
        "cmd": cmd,
        "returncode": p.returncode,
        "stdout": p.stdout.strip(),
        "stderr": p.stderr.strip(),
    }
    logging.info(f"Result: {json.dumps(result, ensure_ascii=False)}")
    return result


def apply_patch(patch_text: str) -> dict:
    patch_file = Path("ark_temp_patch.diff")
    patch_file.write_text(patch_text, encoding="utf-8")
    logging.info(f"Written patch file to {patch_file}")
    # check if patch can be applied
    check = run_shell(f"git apply --check {patch_file}")
    if check["returncode"] != 0:
        return {"status": "failed_check", "details": check}
    # apply the patch
    apply_res = run_shell(f"git apply {patch_file}")
    if apply_res["returncode"] != 0:
        return {"status": "failed_apply", "details": apply_res}
    # commit the changes
    commit_res = run_shell(
        'git add . && git commit -m "ark_agent applied patch"')
    return {"status": "applied", "details": {"apply": apply_res, "commit": commit_res}}


def main():
    if len(sys.argv) != 2:
        print('Usage: python ark_agent.py "<task description>"')
        sys.exit(1)

    task = sys.argv[1]
    print(f"Ark: задача — {task}")
    logging.info(f"Received task: {task}")

    engine = DeepseekEngine()
    prompt = (
        f"SYSTEM: Ты — Ark, локальный код‑инженер. Пиши только git‑diff патч, "
        "который реализует задачу. Ответь в формате, готовом для применения. "
        f"TASK: {task}"
    )
    diff = engine.ask(prompt)

    print("\n--- Предложенный патч ---\n")
    print(diff)
    logging.info(f"Generated diff: {diff}")

    confirm = input("\nПрименить патч? (y/N): ").strip().lower()
    if confirm != "y":
        print("Откат. Завершаю.")
        logging.info("User declined patch application.")
        sys.exit(0)

    result_patch = apply_patch(diff)
    print("\nРезультат применения патча:")
    print(json.dumps(result_patch, indent=2, ensure_ascii=False))
    logging.info(f"Patch result: {result_patch}")

    print("\nЗапуск тестов...")
    test_res = run_shell("python3 -m pytest -q --disable-warnings")
    print("Результат тестов:", json.dumps(
        test_res, indent=2, ensure_ascii=False))
    logging.info(f"Test results: {test_res}")

    if test_res["returncode"] == 0:
        print("Тесты пройдены успешно ✅")
        logging.info("Tests passed successfully.")
    else:
        print("⚠️ Тесты не пройдены. Проверь ошибки.")
        logging.warning("Tests failed.")

    print("Ark: завершено.")


if __name__ == "__main__":
    main()
