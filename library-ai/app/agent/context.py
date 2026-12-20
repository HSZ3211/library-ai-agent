"""Agent 请求上下文。

userId 只能来自内部请求头，绝不接受模型生成的参数。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolContext:
    user_id: int
    role: str
    trace_id: str
    session_id: str | None = None
    conversation_id: int | None = None
