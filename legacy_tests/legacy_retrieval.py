# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

from core.memory_proxy import MemoryProxy


def test_retrieval_basic():
    mp = MemoryProxy()
    # add a svitok and try to retrieve by substring
    mp.add_svitok(
        "testsv", "Это тестовый свиток: уникальная_строка_123", embed=False)
    res = mp.simple_retrieval("уникальная_строка_123")
    assert any("уникальная_строка_123" in r.get("snippet", "") for r in res)
