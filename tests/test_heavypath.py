from core.orchestrator import Orchestrator
def test_heavypath_basic():
    orch = Orchestrator()
    resp = orch.talk("поясни пожалуйста", path="heavy")
    assert isinstance(resp, str)
