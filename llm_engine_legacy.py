# a_nomis/llm_engine.py
import subprocess
from pathlib import Path


class LLMEengine:
    def __init__(
        self,
        llama_bin: str = "~/nomis_project/llama.cpp/build/bin/llama-run",
        model_path: str = "~/nomis_project/models/mistral-7b/mistral-7b-instruct-v0.2.Q4_K_M.gguf",
        threads: int = 4,
        temperature: float = 0.8,
    ):
        self.llama_bin = Path(llama_bin).expanduser()
        self.model_path = Path(model_path).expanduser()
        self.threads = threads
        self.temperature = temperature

        if not self.llama_bin.exists():
            raise FileNotFoundError(
                f"LLaMA binary not found: {self.llama_bin}")
        if not self.model_path.exists():
            raise FileNotFoundError(f"Model file not found: {self.model_path}")

    def generate(self, prompt: str) -> str:
        """Запускает llama-run с указанным промптом и возвращает текст ответа."""
        cmd = [
            str(self.llama_bin),
            str(self.model_path),
            prompt,
            "--threads",
            str(self.threads),
            "--temp",
            str(self.temperature),
        ]

        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, check=True)
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            print(f"Ошибка запуска LLaMA: {e.stderr}")
            return ""


# Пример использования
if __name__ == "__main__":
    engine = LLMEengine()
    response = engine.generate("Hello Nomis, tell me something interesting.")
    print(response)
