# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

from core.orchestrator import Orchestrator


def test_integration_smoke():
    orch = Orchestrator()
    r1 = orch.talk("привет", path="fast")
    r2 = orch.talk("почему так?", path="heavy")
    assert r1 and r2
