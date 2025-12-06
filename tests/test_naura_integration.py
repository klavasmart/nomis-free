from dataclasses import asdict

from naura.integration import apply_naura_layer, evaluate_naura
from naura.state import UserState


def test_naura_overheat_message_goes_into_reply():
    session = {
        "naura_state": asdict(UserState()),
        "naura_last_depth": "G",
        "naura_last_mode": "CHAT_LIGHT",
    }
    user_message = "мне плохо, я не спала, давай разберём всю жизнь и напишем свиток"
    reply = {
        "text_for_architect": "Черновой ответ Nomis",
        "extras": {
            "naura_signals": {
                "last_sleep_hours": 2,
                "heavy_topics_ratio": 0.9,
                "self_energy_0_10": 2,
            },
            "intent_prediction": {"label": "analyze"},
        },
    }

    updated = apply_naura_layer(session=session, user_message=user_message, reply=reply)

    naura = updated["extras"]["naura"]
    assert "overheat" in naura["state"]["flags"]
    assert any("перегрета" in m for m in naura["messages"])
    assert "[Наура]" in updated["text_for_architect"]


def test_naura_depth_limit_clamps_to_shallow_mode():
    session = {
        "naura_state": asdict(UserState()),
        "naura_last_depth": "M",
        "naura_last_mode": "DEEP_ANALYSIS",
    }
    for _ in range(2):
        evaluate_naura(
            session=session,
            user_message="давай разберём всё глубоко",
            extras={"intent_prediction": {"label": "analyze"}},
        )

    payload = evaluate_naura(
        session=session,
        user_message="давай разберём всё глубоко",
        extras={"intent_prediction": {"label": "analyze"}},
    )

    assert payload["decision"]["depth"] == "N"
    assert any("глуб" in msg.lower() for msg in payload["messages"])
    assert payload["topics"]


def test_force_deep_respected_without_hard_stops(monkeypatch):
    monkeypatch.setenv("NAURA_ALLOW_FORCE_DEEP_FOR_DEV", "1")
    session = {
        "naura_state": asdict(UserState()),
        "naura_last_depth": "N",
        "naura_last_mode": "OBSERVE",
    }
    payload = evaluate_naura(
        session=session,
        user_message="давай просто поговорим",
        extras={"naura_force_deep": True},
    )
    decision = payload["decision"]
    assert decision["forced_by_meta"] is True
    assert decision["forced_request"] == "deep"
    assert decision["depth"] in {"M", "E"}
    assert decision["clamped"] is False


def test_force_deep_respects_hard_stop_flags(monkeypatch):
    monkeypatch.setenv("NAURA_ALLOW_FORCE_DEEP_FOR_DEV", "1")
    session = {
        "naura_state": asdict(UserState(flags={"crisis"})),
        "naura_last_depth": "N",
        "naura_last_mode": "OBSERVE",
    }
    payload = evaluate_naura(
        session=session,
        user_message="давай глубоко",
        extras={"naura_force_deep": True},
    )
    decision = payload["decision"]
    assert decision["forced_by_meta"] is True
    assert decision["depth"] in {"N", "G"}
