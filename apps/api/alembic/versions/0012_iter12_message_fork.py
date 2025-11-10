"""add parent_id status metadata to messages + system_prompt"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0012_iter12_message_fork"
down_revision = "0001_init_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("messages", schema=None) as batch_op:
        batch_op.add_column(sa.Column("parent_id", sa.String(36), nullable=True))
        batch_op.create_index("ix_messages_parent_id", ["parent_id"], unique=False)
        batch_op.add_column(sa.Column("status", sa.String(32), nullable=False, server_default="ok"))
        batch_op.add_column(sa.Column("metadata", sa.JSON(), nullable=True))
    with op.batch_alter_table("chat", schema=None) as batch_op:
        batch_op.add_column(sa.Column("system_prompt", sa.Text(), nullable=True))
    op.create_table(
        "prompts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("hotkey", sa.String(16), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("prompts")
    with op.batch_alter_table("messages", schema=None) as batch_op:
        batch_op.drop_column("metadata")
        batch_op.drop_column("status")
        batch_op.drop_index("ix_messages_parent_id")
        batch_op.drop_column("parent_id")
    with op.batch_alter_table("chat", schema=None) as batch_op:
        batch_op.drop_column("system_prompt")
