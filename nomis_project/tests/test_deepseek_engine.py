import tempfile
from architect.deepseek_engine import DeepseekEngine

def test_architect_ask_writes_jsonl(tmp_path):
    memory_dir = tmp_path / "memory_arch"
    memory_dir.mkdir()
    eng = DeepseekEngine(model_path="/models/mock", memory_dir=str(memory_dir))
    resp = eng.architect_ask("Прототип: создай README для модуля X")
    jsonl = memory_dir / "architect_entries.jsonl"
    assert jsonl.exists()
    lines = jsonl.read_text(encoding='utf-8').strip().splitlines()
    assert len(lines) >= 1
    print("OK", resp[:60])
