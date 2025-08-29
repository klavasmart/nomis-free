import subprocess
from pathlib import Path
from architect.deepseek_engine import DeepseekEngine

LLAMA_BIN = Path("/root/nomis_project/llama.cpp/build/bin/llama-run")
MODEL_PATH = Path("/root/nomis_project/models/fast_model/deepseek-coder-1.3b-instruct.Q3_K_S.gguf")

if not LLAMA_BIN.exists():
    raise FileNotFoundError(f"Бинарник llama-run не найден: {LLAMA_BIN}")
if not MODEL_PATH.exists():
    raise FileNotFoundError(f"Модель не найдена: {MODEL_PATH}")

def llama_runner(prompt: str) -> str:
    cmd = [
        str(LLAMA_BIN),
        "-t", "4",
        "--temp", "0.8",
        str(MODEL_PATH),
        prompt
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return f"<error: {result.stderr}>"
    return result.stdout

eng = DeepseekEngine(runner=llama_runner)
prompt = "Сделай тестовый шаблон для CLI управления Nomis"
response = eng.architect_ask(prompt)
print("--- RESPONSE ---")
print(response)

