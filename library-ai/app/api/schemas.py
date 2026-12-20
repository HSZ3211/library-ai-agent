"""内部接口的请求/响应模型。

对外 JSON 使用 camelCase，Python 内部使用 snake_case（文档 7.7）。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
    )


class ChatMessage(CamelModel):
    role: str = Field(description="user / assistant")
    content: str = ""


class UserContext(CamelModel):
    real_name: str | None = None
    user_no: str | None = None
    credit_score: int | None = None
    active_borrows: int | None = None
    overdue_count: int | None = None
    unpaid_fine: float | None = None


class ChatRequest(CamelModel):
    session_id: str | None = Field(default=None, max_length=64)
    conversation_id: int | None = None
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list)
    state: dict[str, Any] | None = None
    user_context: UserContext | None = None


class AlternativeOut(CamelModel):
    seat_id: int | None = None
    seat_no: str | None = None


class ProposalOut(CamelModel):
    proposal_id: str
    user_id: int | None = None
    conversation_id: int | None = None
    session_id: str | None = None
    room_id: int
    room_name: str = ""
    seat_id: int | None = None
    seat_no: str | None = None
    date: str
    start_slot: int
    end_slot: int
    start_time: str = ""
    end_time: str = ""
    alternatives: list[AlternativeOut] = Field(default_factory=list)
    status: str = "PENDING"
    expires_at: str | None = None


class CitationOut(CamelModel):
    index: int
    source: str = ""
    section: str = ""
    snippet: str = ""
    distance: float | None = None


class ToolTraceOut(CamelModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    ok: bool = False
    latency_ms: int = 0


class ChatData(CamelModel):
    session_id: str
    reply: str
    citations: list[CitationOut] = Field(default_factory=list)
    proposal: ProposalOut | None = None
    tool_trace: list[ToolTraceOut] = Field(default_factory=list)
    trace_id: str
    state: dict[str, Any] = Field(default_factory=dict)
    degraded: bool = False
    degraded_reason: str | None = None
