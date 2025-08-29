from core.orchestrator import Orchestrator
def test_orch_retrieval_smoke():
    orch = Orchestrator()
    r = orch.talk("поиск уникальная_строка_123", path="fast")
    assert isinstance(r, str)
