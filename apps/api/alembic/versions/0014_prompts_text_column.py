"""rename prompts body->text, tags json, title index"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine import reflection
from sqlalchemy import inspect



revision = "0014_prompts_text_column"
down_revision = "0013_iter12_regen_stream"
branch_labels = None
depends_on = None


def _column_exists(table: str, column: str) -> bool:
    bind = op.get_bind()
    insp = inspect(bind)
    cols = [col["name"] for col in insp.get_columns(table)]
    return column in cols


def upgrade() -> None:
    bind = op.get_bind()
    insp = inspect(bind)
    cols = [col["name"] for col in insp.get_columns("prompts")]
    with op.batch_alter_table("prompts", schema=None) as batch_op:
        if "body" in cols and "text" not in cols:
            batch_op.alter_column(
                "body",
                new_column_name="text",
                existing_type=sa.Text(),
                existing_nullable=False,
            )
        if "tags" in cols:
            batch_op.alter_column(
                "tags",
                type_=sa.JSON(),
                existing_type=sa.Text(),
                existing_nullable=True,
                postgresql_using="tags::jsonb",
            )
    existing_indexes = [idx['name'] for idx in insp.get_indexes('prompts')]
    if "ix_prompts_title" not in existing_indexes:
        op.create_index("ix_prompts_title", "prompts", ["title"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_prompts_title", table_name="prompts")
    with op.batch_alter_table("prompts", schema=None) as batch_op:
        batch_op.alter_column(
            "text",
            new_column_name="body",
            existing_type=sa.Text(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "tags",
            type_=sa.Text(),
            existing_type=sa.JSON(),
            existing_nullable=True,
            postgresql_using="tags::text",
        )
