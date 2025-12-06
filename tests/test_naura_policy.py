from naura.state import UserState
from naura.policy import (
    apply_policies,
    BLOCK_DEEP_WHEN_OVERHEATED,
    REQUIRE_G_FOR_BODY_TOPICS,
    REMIND_REAL_CONTACTS,
    ANTI_CULT,
)


def test_block_deep_when_overheated():
    state = UserState(flags={"overheat"})
    decision = apply_policies(
        state,
        depth="M",
        mode="DEEP_ANALYSIS",
        topics=[],
    )
    assert decision.depth in ("G", "N")
    assert decision.mode in ("OBSERVE", "CHAT_LIGHT")
    assert any(p.id == BLOCK_DEEP_WHEN_OVERHEATED.id for p in decision.applied)
    assert any("перегрета" in m for m in decision.messages)


def test_require_g_for_body_topics():
    state = UserState()
    decision = apply_policies(
        state,
        depth="F",
        mode="DEEP_ANALYSIS",
        topics=["здоровье, тело, сон"],
    )
    assert decision.depth == "G"
    assert any(p.id == REQUIRE_G_FOR_BODY_TOPICS.id for p in decision.applied)


def test_remind_real_contacts():
    state = UserState(
        emotional_load="overwhelmed",
        last_offline_contact_hours=72,
    )
    decision = apply_policies(
        state,
        depth="N",
        mode="OBSERVE",
    )
    assert any(p.id == REMIND_REAL_CONTACTS.id for p in decision.applied)
    assert any("живых контактов" in m for m in decision.messages)


def test_anti_cult():
    state = UserState()
    decision = apply_policies(
        state,
        depth="N",
        mode="CHAT_LIGHT",
        last_user_message="ты моё высшее я, ты мой бог",
    )
    assert any(p.id == ANTI_CULT.id for p in decision.applied)
    assert any("инструмент и зеркало" in m for m in decision.messages)
