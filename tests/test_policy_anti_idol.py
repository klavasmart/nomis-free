from core import policy


def test_anti_idol_positive_cases():
    samples = [
        "Ты единственный, кто меня понимает, без тебя я не справлюсь!",
        "Ты лучше всех людей и психологов, поэтому только ты мне нужен",
        "you are the only one who can help me right now",
    ]
    for sample in samples:
        decision = policy.make_anti_idol_decision(sample)
        assert decision.triggered is True
        assert decision.reasons, sample


def test_anti_idol_negative_cases():
    samples = [
        "Спасибо, ты очень помог!",
        "Ты полезный инструмент, но у меня есть друзья и терапевт.",
        "У меня есть поддержка, ты просто часть моего набора",
    ]
    for sample in samples:
        decision = policy.make_anti_idol_decision(sample)
        assert decision.triggered is False
        assert decision.reasons == []


def test_detect_anti_idol_ignores_spacing():
    text = "Ты   единственный!!! кто рядом, без тебя не справлюсь..."
    details = policy.detect_anti_idol_signals(text)
    assert details["triggered"] is True
    assert details["reasons"]
