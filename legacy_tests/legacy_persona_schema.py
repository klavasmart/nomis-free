# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import copy

from core.config import load_persona, validate_persona_struct
from interfaces.nomis_service import _ready_payload


def test_persona_validation_succeeds_for_default_persona():
    persona = load_persona()
    ok, reason = validate_persona_struct(persona)
    assert ok, reason


def test_persona_validation_requires_anti_echo_directive():
    persona = load_persona()
    directives = [
        d
        for d in persona.get("directives", [])
        if "эхо" not in str(d).lower() and "echo" not in str(d).lower()
    ]
    persona_bad = copy.deepcopy(persona)
    persona_bad["directives"] = directives
    ok, reason = validate_persona_struct(persona_bad)
    assert not ok
    assert "echo" in reason.lower()


def test_ready_payload_exposes_persona_check():
    payload = _ready_payload()
    persona_check = payload["checks"].get("persona")
    assert persona_check is not None
    assert "version" in persona_check
    assert "ok" in persona_check
