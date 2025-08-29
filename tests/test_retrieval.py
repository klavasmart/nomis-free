from core.memory_proxy import MemoryProxy
def test_retrieval_basic():
    mp = MemoryProxy()
    # add a svitok and try to retrieve by substring
    fn = mp.add_svitok("testsv", "Это тестовый свиток: уникальная_строка_123", embed=False)
    res = mp.simple_retrieval("уникальная_строка_123")
    assert any("уникальная_строка_123" in r.get("snippet","") for r in res)
