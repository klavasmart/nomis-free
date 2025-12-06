import json
from pathlib import Path

from self_audit.self_audit_engine import SelfAudit


def _write_log(tmp_path: Path):
    data = [
        {
            "intent": "dialogue",
            "confidence": 0.9,
            "prediction_error": 0.8,
            "data": {"text": "assistant: привет"},
        },
        {
            "intent": "dialogue",
            "confidence": 0.3,
            "prediction_error": 0.6,
            "data": {"text": "user: вопрос"},
        },
    ]
    log = tmp_path / "continuum_log.jsonl"
    log.write_text("\n".join(json.dumps(d) for d in data), encoding="utf-8")
    return log


def test_self_audit_analyze(tmp_path):
    log = _write_log(tmp_path)
    sa = SelfAudit()
    sa.log = log
    sa.out_dir = tmp_path / "out"
    sa.out_dir.mkdir()
    sa.report_path = sa.out_dir / "report.json"

    sa.run()

    report = json.loads(sa.report_path.read_text(encoding="utf-8"))
    assert report["stats"]["entries_analyzed"] == 2
    assert report["reflection"].startswith("Я ощущаю")
    assert report["metacognition_state"] == "drift"
    assert "drift_suspected" in report["metacognition_flags"]
