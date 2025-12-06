import json

from service import backend_policy


def setup_function(function):
    backend_policy._reset_policy_cache_for_tests()


def test_policy_mode_selection_via_env(monkeypatch):
    payload = {
        "default": "http",
        "mode": {"deep": "ollama"},
    }
    monkeypatch.setenv("NOMIS_NAURA_BACKEND_POLICY", json.dumps(payload))
    backend_policy._reset_policy_cache_for_tests()

    assert backend_policy.select_backend_for_naura("deep", None) == "ollama"
    assert backend_policy.select_backend_for_naura("fast", None) == "http"


def test_policy_depth_selection_via_config(monkeypatch):
    monkeypatch.delenv("NOMIS_NAURA_BACKEND_POLICY", raising=False)

    def fake_loader():
        return {
            "naura_backend_policy": {
                "default": "http",
                "depth": {"E": "ollama", "F": "http"},
            }
        }

    monkeypatch.setattr(backend_policy, "load_model_routing", fake_loader)
    backend_policy._reset_policy_cache_for_tests()

    assert backend_policy.select_backend_for_naura(None, "E") == "ollama"
    assert backend_policy.select_backend_for_naura(None, "G") == "http"


def test_policy_missing_returns_none(monkeypatch):
    monkeypatch.delenv("NOMIS_NAURA_BACKEND_POLICY", raising=False)
    monkeypatch.setattr(backend_policy, "load_model_routing", lambda: {})
    backend_policy._reset_policy_cache_for_tests()

    assert backend_policy.select_backend_for_naura(None, None) is None


def test_default_config_maps_deep_mode_to_ollama(monkeypatch):
    monkeypatch.delenv("NOMIS_NAURA_BACKEND_POLICY", raising=False)
    backend_policy._reset_policy_cache_for_tests()

    assert backend_policy.select_backend_for_naura("fast", None) == "http"
    assert backend_policy.select_backend_for_naura("observe", None) == "http"
    assert backend_policy.select_backend_for_naura("deep", None) == "ollama"
