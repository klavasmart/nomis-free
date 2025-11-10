# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

from core.orchestrator import Orchestrator


def test_fastpath_basic():
    orch = Orchestrator()
    resp = orch.talk("привет", path="fast")
    assert isinstance(resp, str)
