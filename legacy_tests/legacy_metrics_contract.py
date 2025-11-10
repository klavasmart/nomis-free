# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import pytest

from interfaces.nomis_service import (
    _generate_metrics_body,
    _record_agent_metric,
    _record_agent_task,
    _record_request_metric,
)


@pytest.mark.observability
def test_metrics_include_core_labels():
    _record_request_metric("/process", "fast", 0.05,
                           status="ok", code=200, idempotent="false")
    _record_request_metric("/process", "fast", 0.07,
                           status="error", code=500, idempotent="false")
    _record_agent_metric("fs_ls", "err")
    _record_agent_task(0.12, "ok")

    payload = _generate_metrics_body()
    assert payload is not None
    text = payload.decode("utf-8")

    assert "nomis_request_duration_seconds_bucket" in text
    assert 'route="/process"' in text
    assert 'mode="fast"' in text
    assert 'status="ok"' in text
    assert "nomis_requests_errors_total" in text
    assert 'code="500"' in text
    assert 'route="/process"' in text
    assert 'nomis_agent_errors_total{tool="fs_ls"}' in text
    assert "nomis_agent_task_seconds_bucket" in text
    assert 'status="ok"' in text
