import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from apps.api.app.routers import nomis_house
from apps.api.app.services import conversation_bridge, stream_telemetry, mind_loop_stats
from memory import store as memory_store


class DummyStore:
    def __init__(self, audit_path: Path) -> None:
        self.SELFAUDIT_LAST_PATH = audit_path
        self.logged_events = []

    def load_self_audit_last(self):
        if not self.SELFAUDIT_LAST_PATH.exists():
            return None
        return self.SELFAUDIT_LAST_PATH.read_text(encoding="utf-8")

    def save_self_audit_last(self, report: str) -> None:
        self.SELFAUDIT_LAST_PATH.write_text(report, encoding="utf-8")

    def load_focus(self):
        return {"focus": "тестовый фокус", "tags": ["demo"]}

    def load_working_context(self):
        return self.load_focus()

    def save_working_context(self, payload: dict) -> None:  # pragma: no cover
        self._last_saved_focus = payload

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
                "source": "Nomis",
                "summary": "проба",
                "confidence": 0.8,
                "prediction_error": 0.25,
                "meta": {
                    "channel": "http_sse",
                    "route": {"archetype_bias": {"nomis": 0.7, "loki": 0.2, "coder": 0.1}},
                    "policy": {
                        "level": "boundary",
                        "reason": "перегрев",
                        "signals": {},
                        "anti_idol_trigger": True,
                        "anti_idol_reasons": ["only_helper"],
                    },
                    "context": {
                        "retrieve_query": "демо",
                        "rag_mode": "auto",
                        "rag_limit": 5,
                        "sources": {"files": 2, "working_context": 1},
                        "total_chunks": 3,
                        "citations": [],
                    },
                    "metrics": {
                        "ms_ttfb": 50.0,
                        "chunks": 2,
                        "finish_status": "completed",
                        "retry_count": 0,
                    },
                },
                "naura": {
                    "state": {
                        "energy_level": "low",
                        "emotional_load": "overwhelmed",
                        "ground_level": "G_weak",
                        "flags": ["overheat"],
                    },
                    "decision": {"depth": "N", "mode": "OBSERVE"},
                },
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
            {
                "timestamp": "2025-11-22T12:02:00Z",
                "intent": "naura-session",
                "source": "Naura",
                "summary": "Наура завершила сессию",
                "naura": {
                    "mode": "OBSERVE",
                    "depth": "N",
                    "exit_actions": [
                        {"id": "hydrate", "text": "Выпей воды"},
                        {"id": "move", "text": "Потянись"},
                    ],
                },
            },
            {
                "timestamp": "2025-11-22T12:02:30Z",
                "intent": "naura-exit",
                "source": "Naura",
                "summary": "Наура предлагает ритуал",
                "actions": [
                    {"id": "hydrate", "text": "Выпей воды"},
                    {"id": "move", "text": "Потянись"},
                ],
            },
            {
                "timestamp": "2025-11-22T12:03:00Z",
                "intent": "dialogue",
                "source": "Nomis",
                "summary": "cli ответ",
                "meta": {
                    "channel": "cli",
                    "route": {"archetype_bias": {"nomis": 0.5, "loki": 0.3, "coder": 0.2}},
                    "policy": {
                        "level": "ok",
                        "anti_idol_trigger": True,
                        "anti_idol_reasons": ["only_friend"],
                    },
                },
            },
        ]

    def append_continuum_event(self, **payload):
        self.logged_events.append(payload)


def _simulate_stream_traffic(monkeypatch) -> None:
    stream_telemetry.reset()
    stream_telemetry.stream_started(
        'house-sync-1', channel='http_sync', stream_type='sync', naura_mode='fast'
    )
    stream_telemetry.stream_finished('house-sync-1', 'completed')
    stream_telemetry.stream_started(
        'house-stream-1', channel='http_sse', stream_type='stream', naura_mode='deep'
    )
    stream_telemetry.record_chunk('house-stream-1', 'demo')
    stream_telemetry.stream_finished('house-stream-1', 'completed')


def test_nomis_house_endpoint(monkeypatch, tmp_path):
    audit_path = tmp_path / "self_audit_last.txt"
    audit_path.write_text("Соответствие сохранено", encoding="utf-8")

    dummy = DummyStore(audit_path)
    monkeypatch.setattr(nomis_house, "memory_store", dummy)
    monkeypatch.setattr(
        nomis_house.metacognition,
        "analyze_state",
        lambda: {
            "avg_confidence": 0.42,
            "last_confidence": 0.38,
            "avg_prediction_error": 0.25,
            "state": "uncertain",
        },
    )
    monkeypatch.setattr(
        nomis_house.metacognition,
        "build_timeline",
        lambda points=20, scan_limit=60: [
            {
                "at": "2025-11-22T12:01:00Z",
                "intent": "dialogue",
                "confidence": 0.8,
                "prediction_error": 0.25,
            }
        ],
    )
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
    class DummyConn:
        def __enter__(self):
            return object()

        def __exit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(nomis_house, "get_connection", lambda: DummyConn())
    monkeypatch.setattr(
        nomis_house.mind_loop_stats,
        "compute_mind_loop_overview",
        lambda conn: {
            "latest": {
                "frame_name": "supportive_clarity",
                "tone": "calm",
                "density": "normal",
                "scroll": "demo scroll",
            },
            "stats": {
                "frames_last_200": {"supportive_clarity": 3},
                "patches_last_200": {},
            },
        },
    )

    _simulate_stream_traffic(monkeypatch)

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
    assert body["confidence_avg"] == 0.42
    assert body["confidence_last"] == 0.38
    assert round(body["prediction_error_avg"], 2) == 0.25
    assert body["workspace_events"]["highlights"][0]["summary"] == "Тестовое событие"
    assert body["metacognition_state"] == "uncertain"
    assert body["policy_signals"]["boundary"] == 1
    assert body["policy_signals"]["anti_idol_triggers_last_200"] == 2
    assert body["policy_signals"]["recent_anti_idol_triggered"] is True
    assert body["metacognition_timeline"]
    assert body["timeline"]
    assert body["metacognition_hint"].startswith("Nomis не уверен")
    assert body["naura"]
    assert "overheat" in body["naura"]["flags"]
    overview = body["stream_overview"]
    assert overview["total_streams"] >= 2
    assert overview["active"] == 0
    assert overview["completed"] >= 2
    assert overview["by_channel"]["http_sync"] >= 1
    assert overview["by_channel"]["http_sse"] >= 1
    assert overview["per_mode"]["fast"] >= 1
    assert overview["per_mode"]["deep"] >= 1
    organs = body["organs_state"]
    assert organs["coherence"] == "weak"
    assert organs["policy"] == "weak"
    assert body["context_overview"]["per_source"]["files"] == 2
    assert body["context_overview"]["total_chunks"] == 3
    assert body["mind_loop_overview"]["latest"]["frame_name"] == "supportive_clarity"
    assert body["mind_loop_overview"]["stats"]["frames_last_200"]["supportive_clarity"] == 3
    archetype = body["archetype_overview"]
    assert archetype["samples"] == 2
    assert round(archetype["average"]["nomis"], 2) == 0.6
    assert archetype["last"]["nomis"] == 0.5
    channels = body["channels_overview"]
    assert channels["per_channel"]["http_sse"] >= 1
    assert channels["per_channel"]["cli"] >= 1
    exit_actions = body["naura"]["exit_actions_last"]
    assert exit_actions[0]["id"] == "hydrate"
    assert body["naura_depth_trace"][0]["mode"] == "observe"


def test_house_reflects_http_sync(monkeypatch, tmp_path):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    monkeypatch.setenv("MODE", "embedded")
    conversation_bridge.reset_registry()
    memory_store.configure_memory_root()
    memory_store.save_self_audit_last("Соответствие сохранено")

    conversation_bridge.process_sync_message(
        "chat-http-demo",
        "Привет Дом Номиса",
        params={},
        meta={"naura_mode": "deep"},
    )

    _simulate_stream_traffic(monkeypatch)

    state = nomis_house.nomis_house()
    assert state.persona.name
    assert state.continuum.recent_events
    assert any(evt.intent == "dialogue" for evt in state.continuum.recent_events)
    assert state.naura is not None
    assert state.naura.mode in {"deep", "fast", "observe"}
    assert state.naura.modes_stats is not None
    assert state.naura.modes_stats.get("deep", 0) >= 1
    assert state.channels_overview is not None
    assert state.channels_overview.total >= 1
    assert state.stream_overview is not None
    assert state.stream_overview.completed >= 2
    assert state.naura_depth_trace is not None
    assert len(state.naura_depth_trace) >= 1
