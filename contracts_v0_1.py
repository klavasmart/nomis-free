from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Union, Annotated
from pydantic import BaseModel, Field, ConfigDict


class PolicyMeta(BaseModel):
    """Flag-only policy meta (reasons live in policy events)."""

    anti_idol_trigger: Optional[bool] = None


class NauraMeta(BaseModel):
    mode: Optional[str] = None
    depth: Optional[str] = None
    risk_flags: List[str] = Field(default_factory=list)


class StreamMeta(BaseModel):
    ttfb_ms: Optional[int] = None
    chunks: Optional[int] = None


class EventMeta(BaseModel):
    phase: Optional[str] = None
    policy: Optional[PolicyMeta] = None
    naura: Optional[NauraMeta] = None
    stream: Optional[StreamMeta] = None


class Citation(BaseModel):
    idx: int
    title: str
    path: str
    snippet: str
    chunk_id: Optional[int] = None
    score: Optional[float] = None


class SensesTextInData(BaseModel):
    text: str


class NauraSnapshotData(BaseModel):
    mode: str
    depth: str
    risk_flags: List[str] = Field(default_factory=list)
    actions: List[str] = Field(default_factory=list)


class PolicyAntiIdolData(BaseModel):
    anti_idol_trigger: bool
    anti_idol_reasons: List[str] = Field(default_factory=list)
    tone_applied: bool = False


class DialogueLlmOutData(BaseModel):
    text: str
    citations: List[Citation] = Field(default_factory=list)
    backend: str
    finish_reason: str


class ContinuumAnchorCreatedData(BaseModel):
    phase: str
    manifest_path: str
    meta_anchor_path: str
    anchor_hash: str


class SystemNoteData(BaseModel):
    note: str


class BaseContinuumEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ts: str
    event: str
    session_id: str
    corr_id: str
    data: Dict[str, Any] = Field(default_factory=dict)
    meta: EventMeta = Field(default_factory=EventMeta)


class SensesTextInEvent(BaseContinuumEvent):
    event: Literal["senses.text.in"]
    data: SensesTextInData


class NauraSnapshotEvent(BaseContinuumEvent):
    event: Literal["naura.snapshot"]
    data: NauraSnapshotData


class PolicyAntiIdolEvent(BaseContinuumEvent):
    event: Literal["policy.anti_idol"]
    data: PolicyAntiIdolData


class DialogueLlmOutEvent(BaseContinuumEvent):
    event: Literal["dialogue.llm.out"]
    data: DialogueLlmOutData


class ContinuumAnchorCreatedEvent(BaseContinuumEvent):
    event: Literal["continuum.anchor.created"]
    data: ContinuumAnchorCreatedData


class SystemNoteEvent(BaseContinuumEvent):
    event: Literal["system.note"]
    data: SystemNoteData


ContinuumEvent = Annotated[
    Union[
        SensesTextInEvent,
        NauraSnapshotEvent,
        PolicyAntiIdolEvent,
        DialogueLlmOutEvent,
        ContinuumAnchorCreatedEvent,
        SystemNoteEvent,
    ],
    Field(discriminator="event"),
]


class AnchorSummary(BaseModel):
    ts: str
    phase: str
    manifest_path: str
    anchor_hash: str


class PolicySignals(BaseModel):
    anti_idol_trigger: bool = False
    reasons: List[str] = Field(default_factory=list)


class NauraTrace(BaseModel):
    mode: str
    depth: str
    risk_flags: List[str] = Field(default_factory=list)
    actions: List[str] = Field(default_factory=list)


class LLMInfo(BaseModel):
    backend: str
    model: Optional[str] = None


class LLMStreamMetrics(BaseModel):
    ttfb_ms: Optional[int] = None
    total_chunks: Optional[int] = None
    finish_reason: Optional[str] = None


class HouseResponse(BaseModel):
    phase: str
    last_updated_ts: str
    climate_tail: List[ContinuumEvent] = Field(default_factory=list)
    anchors: List[AnchorSummary] = Field(default_factory=list)
    naura_trace: Optional[NauraTrace] = None
    policy_signals: PolicySignals = Field(default_factory=PolicySignals)
    llm: Optional[LLMInfo] = None
    llm_stream_metrics: Optional[LLMStreamMetrics] = None


class MetaAnchor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ts: str
    phase: str
    hash_alg: Literal["sha256"]
    prev_anchor_hash: Optional[str] = None
    manifest_path: str
    manifest_hash: str
    continuum_tail_hash: str
    anchor_hash: str
