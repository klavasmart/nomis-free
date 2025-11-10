import datetime
import json
from pathlib import Path


class ArchitectMemory:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=True)
        self.history_file = self.path / "history.jsonl"

    def log(self, prompt: str, response: str):
        entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "prompt": prompt,
            "response": response,
        }
        with self.history_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def load_history(self):
        if not self.history_file.exists():
            return []
        with self.history_file.open("r", encoding="utf-8") as f:
            return [json.loads(line) for line in f]
