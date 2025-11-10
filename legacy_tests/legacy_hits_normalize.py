# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

from interfaces.nomis_service import _normalize_hits


def test_normalize_array():
    res = {"hits": [{"text": "a"}, {"text": "b"}]}
    assert _normalize_hits(res, k=10)["hits"] == [{"text": "a"}, {"text": "b"}]


def test_normalize_nested_hits():
    res = {"hits": {"hits": [{"text": "x"}]}}
    out = _normalize_hits(res, k=5)
    assert out["hits"] == [{"text": "x"}]


def test_normalize_singleton_and_limit():
    res = {"hits": {"text": "one"}}
    out = _normalize_hits(res, k=1)
    assert out["hits"] == [{"text": "one"}]
