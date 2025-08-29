import unittest
from architect.deepseek_engine import DeepseekEngine
from pathlib import Path

class TestDeepseekEngine(unittest.TestCase):
    def setUp(self):
        self.engine = DeepseekEngine(memory_path=Path("memory/architect/"))

    def test_ask(self):
        prompt = "Test prompt"
        response = self.engine.ask(prompt)
        self.assertIn(prompt, response)

if __name__ == "__main__":
    unittest.main()
