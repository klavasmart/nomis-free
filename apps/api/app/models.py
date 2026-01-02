"""Database models for chats, messages, files, and settings."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Chat(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    title: str = Field(default="Новый диалог", max_length=200)
    archived: bool = Field(default=False)
    system_prompt: str | None = Field(default=None)
    meta: dict | None = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow_naive, nullable=False)
    updated_at: datetime = Field(default_factory=utcnow_naive, nullable=False)


class Message(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    chat_id: UUID = Field(foreign_key="chat.id", index=True)
    parent_id: UUID | None = Field(default=None, foreign_key="messages.id", index=True)
    role: str = Field(default="user", max_length=32)
    status: str = Field(default="ok", max_length=32)
    content: str = Field(default="")
    created_at: datetime = Field(default_factory=utcnow_naive, nullable=False)
    attachments: list[dict] | None = Field(default=None, sa_column=Column(JSON))
    tool_calls: list[dict] | None = Field(default=None, sa_column=Column(JSON))
    token_usage: dict | None = Field(default=None, sa_column=Column(JSON))
    metadata_json: dict | None = Field(default=None, sa_column=Column(JSON), alias="metadata")
    supersedes_id: UUID | None = Field(default=None, foreign_key="messages.id", index=True)
    superseded_by_id: UUID | None = Field(default=None, foreign_key="messages.id")
    request_id: str | None = Field(default=None, index=True, max_length=64)
    params: dict | None = Field(default=None, sa_column=Column(JSON))


class FileAsset(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    chat_id: Optional[UUID] = Field(default=None, foreign_key="chat.id", index=True)
    filename: str
    mimetype: str = Field(default="application/octet-stream")
    size: int = Field(default=0)
    sha256: str = Field(max_length=128)
    path: str
    created_at: datetime = Field(default_factory=utcnow_naive, nullable=False)
    meta: dict | None = Field(default=None, sa_column=Column(JSON))


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: dict | None = Field(default=None, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=utcnow_naive, nullable=False)


class Prompt(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    title: str = Field(max_length=200)
    text: str
    tags: list[str] | None = Field(default=None, sa_column=Column(JSON))
    hotkey: str | None = Field(default=None, max_length=16)
    created_at: datetime = Field(default_factory=utcnow_naive, nullable=False)
    updated_at: datetime = Field(default_factory=utcnow_naive, nullable=False)
