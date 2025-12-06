import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'apps/api'))

from app.routers import nomis_house


class DummyStore:
    def __init__(self, audit_path: Path) -> None:
        self.SELFAUDIT_LAST_PATH = audit_path
        self.logged_events = []

    def load_focus(self):
        return {"focus": "тестовый фокус", "tags": ["demo"]}

    def load_identity(self):
        return {
            "self": {
                "identity": "Nomis",
                "role": "страж",
                "mission": "быть рядом",
            }
        }

    def load_condensed_history(self, limit: int = 1):
        return [
            {
                "timestamp": "2025-11-22T12:00:00Z",
                "emotional_tone": "спокойный",
                "summary": "Дом тих и собран",
            }
        ]

    def load_continuum(self, limit: int = 5):
        return [
            {
                "timestamp": "2025-11-22T12:00:30Z",
                "intent": "dialogue",
                "source": "nomis",
                "summary": "проба",
                "confidence": 0.8,
                "prediction_error": 0.25,
            },
            {
                "timestamp": "2025-11-22T12:01:00Z",
                "intent": "dialogue",
                "source": "architect",
                "summary": "Тестовое событие",
                "confidence": 0.8,
                "prediction_error": 0.25,
                "workspace_event": True,
            },
        ]

    def append_continuum_event(self, **payload):
        self.logged_events.append(payload)


def test_nomis_house_endpoint(monkeypatch, tmp_path):
    audit_path = tmp_path / "self_audit_last.txt"
    audit_path.write_text("Соответствие сохранено", encoding="utf-8")

    dummy = DummyStore(audit_path)
    monkeypatch.setattr(nomis_house, "memory_store", dummy)
    monkeypatch.setattr(
        nomis_house.metrics_service,
        "snapshot",
        lambda limit=1: [
            {
                "last_request_id": "req-demo",
                "model": "stub",
                "backend": "http",
                "ms_total": 123.4,
                "ms_ttfb": 50.0,
                "chunks": 2,
                "chars": 256,
            }
        ],
    )

    test_app = FastAPI()
    test_app.include_router(nomis_house.router)
    client = TestClient(test_app)
    resp = client.get("/api/nomis/house")
    assert resp.status_code == 200
    body = resp.json()
    assert body["persona"]["name"] == "Nomis"
    assert body["focus"]["text"] == "тестовый фокус"
    assert body["climate"]["status"] == "stable"
    assert body["continuum"]["recent_events"]
    assert body["metrics"]["model"] == "stub"
    assert any(evt["intent"] == "house-view" for evt in dummy.logged_events)
    assert body["confidence_avg"] == 0.8
    assert body["confidence_last"] == 0.8
    assert round(body["prediction_error_avg"], 2) == 0.25
    assert body["workspace_events"]["highlights"][0]["summary"] == "Тестовое событие"
    assert body["metacognition_state"] == "stable"
    assert body["metacognition_timeline"]
