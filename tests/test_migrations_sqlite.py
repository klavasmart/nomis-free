import importlib
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config


@pytest.mark.migrations
def test_alembic_upgrade_head_sqlite(tmp_path, monkeypatch):
    db_path = tmp_path / "nomis_ci.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    database_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("NOMIS_WEB_DATABASE_URL", database_url)
    # reload settings so alembic env picks up temp database
    from apps.api.app.core import config as core_config
    from apps.api.app.core import db as core_db

    importlib.reload(core_config)
    importlib.reload(core_db)
    core_db.init_db()

    repo_root = Path(__file__).resolve().parents[1]
    cfg = Config(str((repo_root / "apps/api/alembic.ini").resolve()))
    cfg.set_main_option("sqlalchemy.url", database_url)
    cfg.set_main_option(
        "script_location",
        str((repo_root / "apps/api/alembic").resolve()),
    )
    command.upgrade(cfg, "head")

    assert db_path.exists(), "SQLite file was not created"
    conn = sqlite3.connect(db_path)
    try:
        facets = conn.execute("SELECT name, function_role FROM facet ORDER BY facet_id").fetchall()
        assert len(facets) >= 4
        # ensure continuum tables exist
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in {"dialogue_event", "pattern_patch", "state_snapshot"}:
            assert table in tables
    finally:
        conn.close()
