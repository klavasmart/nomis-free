# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import unittest
from pathlib import Path

from architect.deepseek_engine import DeepseekEngine


class TestDeepseekEngine(unittest.TestCase):
    def setUp(self):
        self.engine = DeepseekEngine(memory_path=Path("memory/architect/"))

    def test_ask(self):
        prompt = "Test prompt"
        response = self.engine.ask(prompt)
        self.assertIn(prompt, response)


if __name__ == "__main__":
    unittest.main()
