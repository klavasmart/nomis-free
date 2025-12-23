
import pytest


def test_order_per_corr_id(engine, handle):
    events = list(engine.stream_turn(handle, "привет"))
    log = engine.nervous.tail(200)
    corr = handle.corr
    filtered = [ev for ev in log if ev.get("corr_id") == corr]
    types = [ev.get("event") for ev in filtered]
    assert "senses.text.in" in types
    assert "naura.snapshot" in types
    assert "dialogue.llm.out" in types
    assert types.index("senses.text.in") < types.index("naura.snapshot") < types.index("dialogue.llm.out")
