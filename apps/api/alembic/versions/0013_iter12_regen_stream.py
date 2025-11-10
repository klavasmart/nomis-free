"""regen/cancel/fork columns and indexes"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0013_iter12_regen_stream"
down_revision = "0012_iter12_message_fork"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("messages", schema=None) as batch_op:
        batch_op.add_column(sa.Column("supersedes_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("superseded_by_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("request_id", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("params", sa.JSON(), nullable=True))
    op.create_index(
        "ix_messages_chat_parent",
        "messages",
        ["chat_id", "parent_id"],
        unique=False,
    )
    op.create_index(
        "ix_messages_chat_supersedes",
        "messages",
        ["chat_id", "supersedes_id"],
        unique=False,
    )
    op.create_index(
        "uq_messages_chat_request",
        "messages",
        ["chat_id", "request_id"],
        unique=True,
        sqlite_where=sa.text("request_id IS NOT NULL"),
        postgresql_where=sa.text("request_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_messages_chat_request", table_name="messages")
    op.drop_index("ix_messages_chat_supersedes", table_name="messages")
    op.drop_index("ix_messages_chat_parent", table_name="messages")
    with op.batch_alter_table("messages", schema=None) as batch_op:
        batch_op.drop_column("params")
        batch_op.drop_column("request_id")
        batch_op.drop_column("superseded_by_id")
        batch_op.drop_column("supersedes_id")
