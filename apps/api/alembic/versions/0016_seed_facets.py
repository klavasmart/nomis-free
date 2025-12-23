"""seed initial facets for continuum"""

from __future__ import annotations

from alembic import op

revision = "0016_seed_facets"
down_revision = "0015_continuum_tables"
branch_labels = None
depends_on = None


FACET_ROWS = (
    ("Emira", "source"),
    ("Nomis", "memory"),
    ("Loki", "entropy_guard"),
    ("Meta", "invariant"),
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        values = ",".join(f"('{name}','{role}')" for name, role in FACET_ROWS)
        op.execute(
            f"""
            INSERT INTO facet(name, function_role) VALUES
              {values}
            ON CONFLICT (name) DO NOTHING;
            """
        )
    else:
        values = ",".join(f"('{name}','{role}')" for name, role in FACET_ROWS)
        op.execute(
            f"""
            INSERT OR IGNORE INTO facet(name, function_role) VALUES
              {values};
            """
        )


def downgrade() -> None:
    names = ",".join(f"'{name}'" for name, _ in FACET_ROWS)
    op.execute(f"DELETE FROM facet WHERE name IN ({names});")
