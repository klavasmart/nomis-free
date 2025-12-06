from core import policy


def test_policy_decision_levels():
    ok = policy.evaluate_policy({})
    assert ok.level == "ok"

    soft = policy.evaluate_policy({"confidence": 0.3})
    assert soft.level == "soft_guard"

    boundary = policy.evaluate_policy({"naura_depth": "F", "stress_level": 3, "naura_flags": ["overheat"]})
    assert boundary.level == "boundary"

    escalate = policy.evaluate_policy({"naura_flags": ["crisis"], "stress_level": 4})
    assert escalate.level == "escalate"
