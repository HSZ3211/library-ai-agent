"""POST /internal/agent/chat 与 /internal/agent/chat/stream

Spring Boot 校验 JWT 后，把用户消息转发到这里。
用户身份只从内部请求头读取，请求体中的 userId 一律忽略。

流式接口复用同一套对话处理逻辑，先完成意图/工具/提案计算，再把回复文本
按小片段以 SSE（event: delta / done / error）下发，前端逐字渲染。
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import replace

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

from app.agent.context import ToolContext
from app.agent.loop import run_chat
from app.api.schemas import ChatRequest
from app.common.errors import BizError, ErrorCode, success
from app.common.ratelimit import limiter
from app.common.trace import new_session_id, new_trace_id
from app.dialogue.session import session_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal/agent", tags=["agent"])

_MAX_HISTORY = 10
# 流式下发参数：每次 4 个字符、间隔 20ms（约 200 字/秒，前端呈打字机效果）
_STREAM_CHUNK_SIZE = 4
_STREAM_DELAY_SECONDS = 0.02


def _java_local_datetime(value: str | None) -> str | None:
    """后端 JacksonConfig 的 LocalDateTime 格式是 yyyy-MM-dd HH:mm:ss。"""
    text = str(value or "").strip().replace("T", " ")
    if not text:
        return None
    date_part, _, clock = text.partition(" ")
    if not clock:
        return text
    if clock.count(":") == 1:
        clock += ":00"
    return f"{date_part} {clock}"


def _java_proposal(proposal: dict | None) -> dict | None:
    """Spring Boot 的 ProposalVO 用 LocalDateTime，需 ISO 的 T 分隔。

    只输出 ProposalVO 认识的字段，避免反序列化受未知字段影响。
    """
    if not isinstance(proposal, dict):
        return None
    allowed = {
        "proposalId",
        "roomId",
        "roomName",
        "seatId",
        "seatNo",
        "date",
        "startSlot",
        "endSlot",
        "startTime",
        "endTime",
        "alternatives",
        "status",
        "expiresAt",
        "reservationId",
        "reservationNo",
        "checkinCode",
    }
    out = {key: value for key, value in proposal.items() if key in allowed}
    for key in ("startTime", "endTime", "expiresAt"):
        if out.get(key):
            out[key] = _java_local_datetime(out[key])
    return out


def _build_context(request: Request) -> ToolContext:
    trace_id = (request.headers.get("X-Trace-Id") or "").strip() or new_trace_id()
    raw_user_id = (request.headers.get("X-User-Id") or "").strip()
    if not raw_user_id:
        raise BizError(ErrorCode.UNAUTHORIZED, "缺少 X-User-Id 内部用户头")
    try:
        user_id = int(raw_user_id)
    except ValueError as exc:
        raise BizError(ErrorCode.UNAUTHORIZED, "X-User-Id 不合法") from exc

    role = (request.headers.get("X-User-Role") or "").strip().upper()
    if not role:
        raise BizError(ErrorCode.FORBIDDEN, "缺少 X-User-Role 内部角色头")
    if role != "STUDENT":
        raise BizError(ErrorCode.FORBIDDEN, "小渡仅对学生开放")

    return ToolContext(user_id=user_id, role=role, trace_id=trace_id)


async def _run_chat(body: ChatRequest, request: Request) -> dict:
    """完整执行一次对话并返回与 Spring Boot 约定的顶层字段结构。"""
    ctx = _build_context(request)

    allowed, retry_after = limiter.hit(ctx.user_id)
    if not allowed:
        raise BizError(
            ErrorCode.RATE_LIMITED,
            f"对话过于频繁，请 {retry_after} 秒后再试",
            http_status=429,
            data={"retryAfter": retry_after},
            headers={"Retry-After": str(retry_after)},
        )

    if not body.session_id:
        body.session_id = new_session_id()
    session_id = body.session_id
    # 工具与提案需要带上会话/对话 ID，供 Spring Boot 关联审计记录。
    ctx = replace(ctx, session_id=session_id, conversation_id=body.conversation_id)

    # 请求体中的 state 是 Spring Boot 持久化的会话状态，优先于内存兜底。
    state = await session_store.get(session_id)
    if body.state:
        state.update(body.state)

    if body.history:
        history = [item.model_dump() for item in body.history]
    else:
        history = list(state.get("history") or [])

    data = await run_chat(ctx, body, state, history)

    stored = dict(data.state)
    base_history = list(history)
    if (
        base_history
        and base_history[-1].get("role") == "user"
        and str(base_history[-1].get("content") or "").strip() == body.message.strip()
    ):
        base_history.pop()
    base_history.extend(
        [
            {"role": "user", "content": body.message},
            {"role": "assistant", "content": data.reply},
        ]
    )
    stored["history"] = base_history[-_MAX_HISTORY:]
    await session_store.put(session_id, stored)

    logger.info(
        "agent.chat trace=%s user=%s session=%s intent=%s degraded=%s",
        ctx.trace_id,
        ctx.user_id,
        session_id,
        data.state.get("lastIntent"),
        data.degraded,
    )

    payload = data.model_dump(by_alias=True)
    result = success(payload)
    # Spring Boot AgentService 从响应顶层读取这些字段；data 内保持完整结构，
    # 便于其他调用方继续使用统一的 Result 包装。
    result.update(
        {
            "reply": payload.get("reply"),
            "citations": payload.get("citations") or [],
            "proposal": _java_proposal(payload.get("proposal")),
            "toolTrace": payload.get("toolTrace") or [],
            "traceId": payload.get("traceId"),
            "sessionId": payload.get("sessionId"),
            "conversationId": body.conversation_id,
        }
    )
    return result


@router.post("/chat")
async def chat(body: ChatRequest, request: Request, response: Response):
    result = await _run_chat(body, request)
    trace_id = result.get("traceId")
    if trace_id:
        response.headers["X-Trace-Id"] = str(trace_id)
    return result


def _sse_event(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/chat/stream")
async def chat_stream(body: ChatRequest, request: Request):
    result = await _run_chat(body, request)
    reply = str(result.get("reply") or "")

    async def event_generator():
        try:
            for start in range(0, len(reply), _STREAM_CHUNK_SIZE):
                chunk = reply[start : start + _STREAM_CHUNK_SIZE]
                yield _sse_event("delta", {"text": chunk})
                await asyncio.sleep(_STREAM_DELAY_SECONDS)
            yield _sse_event("done", result)
        except asyncio.CancelledError:
            # 客户端断开时停止生成
            raise

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
