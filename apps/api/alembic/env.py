"""Alembic environment configuration."""

from __future__ import annotations

import pathlib
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

BASE_DIR = pathlib.Path(__file__).resolve().parents[1]
CONFIG = context.config
if CONFIG.config_file_name is not None:
    fileConfig(CONFIG.config_file_name)

import sys
sys.path.append(str(BASE_DIR / "app"))

from app.core.config import settings  # type: ignore  # noqa: E402
from app.models import SQLModel  # type: ignore  # noqa: E402

CONFIG.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = SQLModel.metadata


def run_migrations_offline() -> None:
    url = CONFIG.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        CONFIG.get_section(CONFIG.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
