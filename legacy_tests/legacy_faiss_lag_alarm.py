# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import json

import pytest

from interfaces.nomis_service import _faiss_sync


@pytest.mark.observability
def test_faiss_sync_reports_lag(tmp_path):
    meta_path = tmp_path / "retrieval_meta.json"
    meta_path.write_text(
        json.dumps({"lag": 5, "in_sync": False,
                   "last_rowid": 10, "total_indexable": 15}),
        encoding="utf-8",
    )
    result = _faiss_sync(str(meta_path))
    assert result["lag"] == 5
    assert not result["ok"]

    meta_path.write_text(
        json.dumps({"lag": 0, "in_sync": True,
                   "last_rowid": 15, "total_indexable": 15}),
        encoding="utf-8",
    )
    result = _faiss_sync(str(meta_path))
    assert result["ok"] is True
    assert result["lag"] == 0
