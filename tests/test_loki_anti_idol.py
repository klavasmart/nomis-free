from core.facets import loki_linguist


def test_apply_anti_idol_tone_mentions_human_support():
    base = "Базовый ответ."
    toned = loki_linguist.apply_anti_idol_tone(
        base_reply=base,
        user_text="Ты единственный, кто меня понимает",
        reasons=["only_helper"],
    )
    lowered = toned.lower()
    assert base in toned
    assert any(keyword in lowered for keyword in ["люд", "друз", "поддерж", "психолог"])
    assert "я единственный" not in lowered
    assert toned.strip()
