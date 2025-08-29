from core.orchestrator import Orchestrator
def test_integration_smoke():
    orch = Orchestrator()
    r1 = orch.talk("привет", path="fast")
    r2 = orch.talk("почему так?", path="heavy")
    assert r1 and r2
