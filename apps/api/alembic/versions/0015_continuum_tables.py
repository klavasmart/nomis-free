"""continuum tables for facets, scrolls, events, snapshots"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg


revision = "0015_continuum_tables"
down_revision = "0014_prompts_text_column"
branch_labels = None
depends_on = None


def _json_type() -> sa.types.TypeEngine:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return pg.JSONB()
    return sa.JSON()


def upgrade() -> None:
    json_t = _json_type()

    op.create_table(
        "facet",
        sa.Column("facet_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("function_role", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
),
        sqlite_autoincrement=True,
    )

    op.create_table(
        "scroll",
        sa.Column("scroll_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("author", sa.Text(), nullable=False),
        sa.Column("facet_id", sa.Integer(), sa.ForeignKey("facet.facet_id"), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_scroll_created_at", "scroll", ["created_at"])

    op.create_table(
        "scroll_tag",
        sa.Column(
            "scroll_id",
            sa.Integer(),
            sa.ForeignKey("scroll.scroll_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("tag", sa.Text(), primary_key=True),
    )
    op.create_index("ix_scroll_tag_tag", "scroll_tag", ["tag"])

    op.create_table(
        "dialogue_event",
        sa.Column("event_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
),
        sa.Column("conversation_id", sa.Text(), nullable=True),
        sa.Column("speaker", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "meta",
            json_t,
            nullable=False,
            server_default=sa.text("'{}'"),
),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_dialogue_event_occurred_at", "dialogue_event", ["occurred_at"])
    op.create_index("ix_dialogue_event_conversation_id", "dialogue_event", ["conversation_id"])
    op.create_index("ix_dialogue_event_speaker", "dialogue_event", ["speaker"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.create_index(
            "ix_dialogue_event_meta_gin",
            "dialogue_event",
            ["meta"],
            postgresql_using="gin",
        )

    op.create_table(
        "pattern_patch",
        sa.Column("patch_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("auto_thought", sa.Text(), nullable=False),
        sa.Column("patch_thought", sa.Text(), nullable=False),
        sa.Column("micro_action", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_pattern_patch_active", "pattern_patch", ["active"])

    op.create_table(
        "state_snapshot",
        sa.Column("snapshot_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
),
        sa.Column("conversation_id", sa.Text(), nullable=True),
        sa.Column("state", json_t, nullable=False, server_default=sa.text("'{}'")),
        sa.Column("invariants", json_t, nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_state_snapshot_created_at", "state_snapshot", ["created_at"])
    op.create_index("ix_state_snapshot_conversation_id", "state_snapshot", ["conversation_id"])


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_table("state_snapshot")
    op.drop_index("ix_pattern_patch_active", table_name="pattern_patch")
    op.drop_table("pattern_patch")
    if bind.dialect.name == "postgresql":
        op.drop_index("ix_dialogue_event_meta_gin", table_name="dialogue_event")
    op.drop_index("ix_dialogue_event_speaker", table_name="dialogue_event")
    op.drop_index("ix_dialogue_event_conversation_id", table_name="dialogue_event")
    op.drop_index("ix_dialogue_event_occurred_at", table_name="dialogue_event")
    op.drop_table("dialogue_event")
    op.drop_index("ix_scroll_tag_tag", table_name="scroll_tag")
    op.drop_table("scroll_tag")
    op.drop_index("ix_scroll_created_at", table_name="scroll")
    op.drop_table("scroll")
    op.drop_table("facet")
