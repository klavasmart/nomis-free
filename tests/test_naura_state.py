from naura.state import UserState, update_user_state


def test_overheat_flag_by_sleep_and_heavy_topics():
    prev = UserState()
    signals = {
        "last_sleep_hours": 3,
        "heavy_topics_ratio": 0.8,
        "self_energy_0_10": 2,
    }
    state = update_user_state(prev, signals, was_deep_session=True)
    assert "overheat" in state.flags
    assert state.energy_level == "low"
    assert state.emotional_load in ("tense", "overwhelmed")


def test_dissociation_risk_by_abstract_without_body():
    prev = UserState()
    signals = {
        "body_mentions_ratio": 0.0,
        "abstract_topics_ratio": 0.9,
    }
    state = update_user_state(prev, signals)
    assert "dissociation_risk" in state.flags
    assert state.ground_level in ("G_weak", "G_lost")
