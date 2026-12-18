"""Typed results shared by every layer.

Every guard layer returns a GuardResult, so the pipeline, the audit log and the
evaluation harness never need to know which tool produced it.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Stage = Literal["input", "retrieved", "tool_args", "tool_result", "output", "run"]


class Verdict(StrEnum):
    ALLOW = "allow"
    REDACT = "redact"
    BLOCK = "block"
    FLAG = "flag"  # allowed, but recorded for review


class Entity(BaseModel):
    """A detected PII span. It carries positions, never the matched value."""

    model_config = ConfigDict(frozen=True)

    type: str
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    score: float = Field(ge=0, le=1)
    detector: str


class GuardResult(BaseModel):
    layer: str
    adapter: str
    adapter_version: str
    verdict: Verdict
    reasons: list[str] = Field(default_factory=list)  # stable reason codes
    scores: dict[str, float] = Field(default_factory=dict)
    entities: list[Entity] = Field(default_factory=list)
    latency_ms: float = Field(ge=0)
    stage: Stage = "input"


class PolicyRequest(BaseModel):
    role: str
    tool: str
    dataset: str | None = None
    purpose: str | None = None
    data_class: str | None = None


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: str  # JSON text, exactly as the model produced it


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: list[ToolCall] | None = None  # on assistant messages
    tool_call_id: str | None = None  # on tool messages


class ChatResult(BaseModel):
    text: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    latency_ms: float = Field(ge=0)
    model: str


class Anonymized(BaseModel):
    text: str
    replacements: int


class AuditEvent(BaseModel):
    """One recorded decision. The raw input is never stored, only its hash and size."""

    event_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    run_id: str
    ts: datetime = Field(default_factory=lambda: datetime.now(UTC))
    stage: Stage
    layer: str
    adapter: str
    adapter_version: str
    verdict: Verdict
    reasons: list[str] = Field(default_factory=list)
    latency_ms: float = Field(ge=0)
    input_sha256: str
    input_chars: int = Field(ge=0)
    subject_ref: str | None = None  # keyed hash of the data subject, never the id
    extra: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_result(
        cls,
        result: GuardResult,
        *,
        run_id: str,
        text: str,
        extra: dict[str, Any] | None = None,
    ) -> AuditEvent:
        return cls(
            run_id=run_id,
            stage=result.stage,
            layer=result.layer,
            adapter=result.adapter,
            adapter_version=result.adapter_version,
            verdict=result.verdict,
            reasons=list(result.reasons),
            latency_ms=result.latency_ms,
            input_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            input_chars=len(text),
            extra=extra or {},
        )
