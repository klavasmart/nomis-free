from core.response_scheduler import ResponseScheduler
from core.response_config import load_response_config


class _DummyMemory:
    def search(self, query, top_k=4):
        return []

    def recent(self, n=4):
        return []


def _scheduler(**overrides):
    config = load_response_config(overrides)
    return ResponseScheduler(
        service_cfg={},
        thresholds=None,
        memory=_DummyMemory(),
        persona={},
        routing_config=config,
    )


def test_route_fast_for_short_text():
    sched = _scheduler(fast_path_max_chars=32)
    assert sched.route("привет", {}) == "fast"


def test_route_heavy_by_keyword():
    sched = _scheduler(fast_path_max_chars=32)
    assert sched.route("нужен план архитектуры", {}) == "heavy"


def test_route_heavy_by_length():
    sched = _scheduler(fast_path_max_chars=10)
    assert sched.route("x" * 50, {}) == "heavy"
