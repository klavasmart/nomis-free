# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

from core.orchestrator import Orchestrator


def test_orch_retrieval_smoke():
    orch = Orchestrator()
    r = orch.talk("поиск уникальная_строка_123", path="fast")
    assert isinstance(r, str)
