from __future__ import annotations

from typing import Any

from apps.api.app.nomis import mind_loop


def test_overdense_meta_patch():
    loop = mind_loop.MindLoop()
    text = ("онтологический континуум архитектор наблюдает " * 100)
    result = loop.process("meta", {"meta_mode": True}, text)
    assert result.observation.density == "dense"
    assert result.observation.meta_level is True
    assert result.patch is not None
    assert result.patch.pattern_name == "overdense_meta"


def test_over_serious_patch():
    loop = mind_loop.MindLoop()
    raw = "мне тревожно и тяжело, но я постараюсь объяснить"
    result = loop.process("помоги разобраться", None, raw)
    assert result.interpretation.frame_name == "supportive_clarity"
    assert result.patch is not None
    assert result.patch.pattern_name == "over_serious"


def test_no_patch_for_light_practical():
    loop = mind_loop.MindLoop()
    raw = "код эндпоинта готов, проверь функцию"
    result = loop.process("check", None, raw)
    assert result.observation.density == "light"
    assert result.observation.focus == "practical"
    assert result.patch is None


def test_build_user_intent_from_nomis_extras():
    extras = {
        "intent_prediction": {"actual_intent": "guidance"},
        "reflection": {"stimulus_preview": "user asked about structure"},
    }
    intent = mind_loop.build_user_intent_from_nomis_extras(extras)
    assert "guidance" in intent
    assert "structure" in intent


def test_attach_mind_loop_to_metadata_injects_block():
    metadata: dict[str, Any] = {
        "nomis_extras": {
            "intent_prediction": {"expected_intent": "support"},
            "reflection": {"stimulus_preview": "help me"},
            "context": {"rag_mode": "auto"},
        }
    }
    mind_loop.attach_mind_loop_to_metadata(metadata, "ответ спокойный и мягко завершается")
    extras = metadata["nomis_extras"]
    payload = extras.get("mind_loop")
    assert isinstance(payload, dict)
    assert payload["observation"]["meta_level"] is True
    assert payload["interpretation"]["frame_name"]
    assert "scroll" in payload
