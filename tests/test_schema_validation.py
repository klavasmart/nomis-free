import json
from pathlib import Path

import pytest

from contracts_v0_1 import ContinuumEvent


def test_continuum_log_schema(tmp_base):
    log_path = Path(tmp_base) / "memory" / "continuum_log.jsonl"
    if not log_path.exists():
        pytest.skip("continuum_log.jsonl not created yet")
    bad = 0
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            ContinuumEvent.model_validate(obj)
        except Exception:
            bad += 1
    assert bad == 0
