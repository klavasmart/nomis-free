from naura.session import NauraSession
from naura.state import UserState


def test_naura_session_records_turn_and_summary():
    session = NauraSession(id="session-1")
    state = UserState(flags={"overheat"})

    session.record_turn(
        state=state,
        depth="M",
        mode="DEEP_ANALYSIS",
        topics=["svitok", "analysis"],
        summary="перегрев, держу паузу",
    )

    summary = session.close(exit_actions=[{"id": "hydrate", "text": "Вода"}])

    assert summary["risk_flags_triggered"] == ["overheat"]
    assert summary["mode"] == "DEEP_ANALYSIS"
    assert summary["turns"]
    assert summary["memory_items"]
    assert any(item["type"] == "summary" for item in summary["memory_items"])
