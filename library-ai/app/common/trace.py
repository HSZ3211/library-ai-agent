"""链路追踪辅助。"""

from __future__ import annotations

import uuid


def new_trace_id() -> str:
    """生成短链路 id，前缀 t_ 便于日志检索。"""
    return f"t_{uuid.uuid4().hex[:16]}"


def new_session_id() -> str:
    return f"s_{uuid.uuid4().hex[:16]}"


def new_proposal_id() -> str:
    return f"p_{uuid.uuid4().hex[:16]}"
