"""Validate CORS origin parsing helpers."""

from apps.api.app.core import cors


def test_parse_json_array():
    raw = '["http://localhost:3000", "http://127.0.0.1:3000"]'
    assert cors.parse_cors_origins(raw) == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_parse_csv_list():
    raw = 'http://localhost:3000, http://127.0.0.1:3000, http://localhost:3001'
    assert cors.parse_cors_origins(raw) == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
    ]


def test_parse_bracket_list_without_quotes():
    raw = '[http://localhost:3000,http://127.0.0.1:3000]'
    assert cors.parse_cors_origins(raw) == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_finalize_drops_wildcard_when_credentials():
    origins = cors.finalize_cors_origins('["http://localhost:3000", "*"]', allow_credentials=True)
    assert origins == ["http://localhost:3000"]


def test_finalize_returns_default_on_invalid():
    origins = cors.finalize_cors_origins('[broken', allow_credentials=True)
    assert origins == cors.DEFAULT_CORS_ORIGINS
