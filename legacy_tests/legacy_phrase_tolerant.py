# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

from interfaces.nomis_service import _mem_phrase_tolerant


def test_phrase_preserved():
    assert _mem_phrase_tolerant('"ARCHITECTURE"') == '"ARCHITECTURE"'


def test_or_unchanged():
    assert _mem_phrase_tolerant("alpha OR gamma") == "alpha OR gamma"
