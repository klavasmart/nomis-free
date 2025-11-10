"""Pydantic schemas for API payloads."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ChatCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)


class ChatUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    archived: Optional[bool] = None
    system_prompt: Optional[str] = None


class ChatRead(BaseModel):
    id: UUID
    title: str
    archived: bool
    updated_at: datetime
    system_prompt: Optional[str] = None
    preview: Optional[str] = None


class MessageCreate(BaseModel):
    content: str = Field(min_length=1)
    attachments: Optional[list[dict]] = None
    params: Optional[dict] = None
    request_id: Optional[str] = Field(default=None, max_length=64)


class MessageRead(BaseModel):
    id: UUID
    parent_id: Optional[UUID] = None
    supersedes_id: Optional[UUID] = None
    superseded_by_id: Optional[UUID] = None
    role: str
    status: str = "ok"
    content: str
    created_at: datetime
    attachments: Optional[list[dict]] = None
    metadata: Optional[dict] = None
    request_id: Optional[str] = None
    params: Optional[dict] = None


class FileUploadResult(BaseModel):
    id: UUID
    filename: str
    mimetype: str
    size: int


class SettingUpdate(BaseModel):
    key: str
    value: dict


class SettingRead(BaseModel):
    key: str
    value: dict | None = None
    updated_at: datetime


class ChatDetail(BaseModel):
    id: UUID
    title: str
    archived: bool
    created_at: datetime
    updated_at: datetime
    system_prompt: Optional[str] = None
    messages: List[MessageRead]


class MessageEdit(BaseModel):
    content: str = Field(min_length=1)
    attachments: Optional[list[dict]] = None


class RegenRequest(BaseModel):
    request_id: Optional[str] = Field(default=None, max_length=64)
    params: Optional[dict] = None
    use_last_user: bool = True
    user_message_id: Optional[UUID] = None


class PromptCreate(BaseModel):
    title: str = Field(max_length=200, min_length=1)
    text: str = Field(min_length=1)
    tags: list[str] | None = None
    hotkey: Optional[str] = Field(default=None, max_length=16)


class PromptUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    text: Optional[str] = None
    tags: list[str] | None = None
    hotkey: Optional[str] = Field(default=None, max_length=16)


class PromptOut(BaseModel):
    id: UUID
    title: str
    text: str
    tags: list[str] | None = None
    hotkey: Optional[str] = None
    created_at: datetime
    updated_at: datetime
