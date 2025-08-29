from core.orchestrator import Orchestrator
def test_fastpath_basic():
    orch = Orchestrator()
    resp = orch.talk("привет", path="fast")
    assert isinstance(resp, str)
