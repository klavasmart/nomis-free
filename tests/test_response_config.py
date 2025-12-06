import os

from core.response_config import ResponseRoutingConfig, load_response_config


def test_default_response_config():
    cfg = load_response_config()
    assert cfg.fast_path_max_chars == 64
    assert "план" in cfg.heavy_keywords
    assert cfg.detail_tokens["auto"]["heavy"] == 768


def test_response_config_overrides(monkeypatch):
    overrides = {"fast_path_max_chars": 10, "heavy_keywords": ["foo"]}
    cfg = load_response_config(overrides)
    assert cfg.fast_path_max_chars == 10
    assert cfg.heavy_keywords == ["foo"]


def test_response_config_env(monkeypatch):
    monkeypatch.setenv("NOMIS_FORCE_HEAVY_DELAY_MS", "1500")
    cfg = load_response_config()
    assert cfg.forced_heavy_delay_ms == 1500
