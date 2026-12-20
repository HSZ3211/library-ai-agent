"""回调 Spring Boot 内部接口的工具客户端。

FastAPI 不直接连接业务数据库；所有查询与提案都走这里。
内部令牌与用户上下文通过请求头传递，不接受模型参数。
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.agent import mock_backend
from app.agent.context import ToolContext
from app.common import timeutil
from app.common.errors import ErrorCode
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

_HTTP_CODE_MAP = {
    400: ErrorCode.PARAM,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    409: ErrorCode.STATUS_INVALID,
    410: ErrorCode.PROPOSAL_EXPIRED,
    429: ErrorCode.RATE_LIMITED,
    500: ErrorCode.INTERNAL,
    503: ErrorCode.AI_UNAVAILABLE,
}


def _unwrap(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {
            "ok": False,
            "errorCode": ErrorCode.INTERNAL,
            "message": "内部接口返回格式错误",
        }
    code = int(payload.get("code", 0) or 0)
    data = payload.get("data")
    if code == ErrorCode.OK:
        return {"ok": True, "data": data}
    result: dict[str, Any] = {
        "ok": False,
        "errorCode": code,
        "message": payload.get("message") or "操作失败",
        "data": data,
    }
    if isinstance(data, dict) and data.get("alternatives") is not None:
        result["alternatives"] = data.get("alternatives")
    return result


# ---------------------------------------------------------------- 响应适配
#
# Spring Boot 的 VO 字段与 Mock 契约略有差异（id/roomId、reserveDate/date、
# ISO 时间等）。统一在这里适配，Agent 与工具层只面对一套 camelCase 结构。


def _clock(value: Any) -> str:
    """取 HH:MM，兼容 08:00:00 与 ISO LocalTime。"""
    text = str(value or "").strip()
    if not text:
        return ""
    if "T" in text:
        text = text.split("T", 1)[1]
    elif " " in text:
        text = text.split(" ", 1)[1]
    return text[:5]


def _date_time(value: Any) -> str:
    """统一为 YYYY-MM-DD HH:MM（后端 LocalDateTime 默认是 ISO 的 T 分隔）。"""
    text = str(value or "").strip().replace("T", " ")
    return text[:16]


def _normalize_room(room: Any) -> Any:
    if not isinstance(room, dict):
        return room
    item = dict(room)
    if item.get("roomId") is None and item.get("id") is not None:
        item["roomId"] = item["id"]
    if item.get("seatCount") is None and item.get("totalSeats") is not None:
        item["seatCount"] = item["totalSeats"]
    if item.get("bookableStart") is None and item.get("openSlotStart") is not None:
        item["bookableStart"] = item["openSlotStart"]
    if item.get("bookableEnd") is None and item.get("openSlotEnd") is not None:
        item["bookableEnd"] = item["openSlotEnd"]

    start = _clock(item.get("openStart"))
    end = _clock(item.get("openEnd"))
    if start:
        item["openStart"] = start
    elif isinstance(item.get("openSlotStart"), int):
        item["openStart"] = timeutil.slot_label(item["openSlotStart"])[:5]
    if end:
        item["openEnd"] = end
    elif isinstance(item.get("openSlotEnd"), int):
        item["openEnd"] = f"{timeutil.slot_end_hour(item['openSlotEnd']):02d}:00"
    return item


def _normalize_items(data: Any, normalize) -> Any:
    if isinstance(data, list):
        return [normalize(item) for item in data]
    if isinstance(data, dict):
        out = dict(data)
        for key in ("items", "list", "records"):
            if isinstance(out.get(key), list):
                out[key] = [normalize(item) for item in out[key]]
        return out
    return data


def _normalize_seat(seat: Any) -> Any:
    if not isinstance(seat, dict):
        return seat
    item = dict(seat)
    if item.get("seatId") is None and item.get("id") is not None:
        item["seatId"] = item["id"]
    busy = item.get("occupiedSlots")
    if not isinstance(busy, list):
        busy = item.get("busySlots") if isinstance(item.get("busySlots"), list) else []
    item["busySlots"] = busy
    if "available" not in item:
        status = item.get("status")
        enabled = status == 1 or status is True or status == "AVAILABLE"
        item["available"] = enabled and not busy
    return item


def _normalize_seat_map(data: Any) -> Any:
    if not isinstance(data, dict):
        return data
    out = dict(data)
    if isinstance(out.get("seats"), list):
        out["seats"] = [_normalize_seat(seat) for seat in out["seats"]]
    return out


def _normalize_reservation(item: Any) -> Any:
    if not isinstance(item, dict):
        return item
    out = dict(item)
    if out.get("reservationId") is None and out.get("id") is not None:
        out["reservationId"] = out["id"]
    if out.get("date") is None and out.get("reserveDate") is not None:
        out["date"] = out["reserveDate"]
    for key in ("startTime", "endTime"):
        if out.get(key):
            out[key] = _date_time(out[key])
    return out


def _normalize_proposal(data: Any, ctx: ToolContext) -> Any:
    """后端直接返回 ProposalVO（无 proposal 外层），这里统一成 {proposal: ...}。"""
    if not isinstance(data, dict):
        return data
    raw = data.get("proposal")
    if not isinstance(raw, dict):
        if not data.get("proposalId"):
            return data
        raw = data
    proposal = dict(raw)
    proposal.setdefault("userId", ctx.user_id)
    proposal.setdefault("conversationId", ctx.conversation_id)
    proposal.setdefault("sessionId", ctx.session_id)
    for key in ("startTime", "endTime", "expiresAt"):
        if proposal.get(key):
            proposal[key] = _date_time(proposal[key])
    if not isinstance(proposal.get("alternatives"), list):
        proposal["alternatives"] = []
    out = dict(data)
    out["proposal"] = proposal
    return out


def _with_data(result: dict[str, Any], data: Any) -> dict[str, Any]:
    if not result.get("ok"):
        return result
    return {**result, "data": data}


class ToolClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    # ------------------------------------------------------------------ HTTP

    def _headers(self, ctx: ToolContext) -> dict[str, str]:
        return {
            "X-Internal-Token": self.settings.internal_token,
            "X-User-Id": str(ctx.user_id),
            "X-User-Role": ctx.role,
            "X-Trace-Id": ctx.trace_id,
        }

    async def _request(
        self,
        ctx: ToolContext,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        if self.settings.use_mock_backend:
            payload = mock_backend.handle(
                method,
                path,
                params=params,
                body=body,
                user_id=ctx.user_id,
                role=ctx.role,
                trace_id=ctx.trace_id,
                session_id=ctx.session_id,
                conversation_id=ctx.conversation_id,
            )
            return _unwrap(payload)

        try:
            async with httpx.AsyncClient(
                base_url=self.settings.spring_boot_base_url,
                timeout=timeout or self.settings.internal_timeout_seconds,
            ) as client:
                response = await client.request(
                    method,
                    path,
                    params=params,
                    json=body,
                    headers=self._headers(ctx),
                )
        except Exception as exc:  # noqa: BLE001 - 网络错误统一降级
            logger.warning("内部接口调用失败 %s %s: %s", method, path, exc)
            return {
                "ok": False,
                "errorCode": ErrorCode.AI_UNAVAILABLE,
                "message": "业务服务暂时不可用，请稍后重试",
            }

        payload: Any = None
        try:
            payload = response.json()
        except ValueError:
            logger.warning("内部接口返回非 JSON: %s %s -> %s", method, path, response.status_code)

        if isinstance(payload, dict) and "code" in payload:
            result = _unwrap(payload)
            if response.status_code >= 400 and result.get("ok"):
                return {
                    "ok": False,
                    "errorCode": _HTTP_CODE_MAP.get(response.status_code, ErrorCode.INTERNAL),
                    "message": "业务服务返回异常",
                }
            return result

        if response.status_code >= 400:
            return {
                "ok": False,
                "errorCode": _HTTP_CODE_MAP.get(response.status_code, ErrorCode.INTERNAL),
                "message": f"业务服务返回 HTTP {response.status_code}",
            }
        return {"ok": True, "data": payload}

    # --------------------------------------------------------------- 只读工具

    async def get_user_status(self, ctx: ToolContext) -> dict[str, Any]:
        return await self._request(ctx, "GET", f"/internal/agent/users/{ctx.user_id}/status")

    async def list_rooms(self, ctx: ToolContext, building: str | None = None) -> dict[str, Any]:
        params = {"building": building} if building else None
        result = await self._request(ctx, "GET", "/internal/agent/rooms", params=params)
        return _with_data(result, _normalize_items(result.get("data"), _normalize_room))

    async def get_seat_map(
        self,
        ctx: ToolContext,
        room_id: int,
        date_text: str,
        start_slot: int,
        end_slot: int,
    ) -> dict[str, Any]:
        result = await self._request(
            ctx,
            "GET",
            f"/internal/agent/rooms/{room_id}/seat-map",
            params={
                "date": date_text,
                "startSlot": start_slot,
                "endSlot": end_slot,
            },
        )
        return _with_data(result, _normalize_seat_map(result.get("data")))

    async def get_my_reservations(
        self,
        ctx: ToolContext,
        date_text: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if date_text:
            params["date"] = date_text
        if status:
            params["status"] = status
        result = await self._request(
            ctx,
            "GET",
            "/internal/agent/reservations/my",
            params=params or None,
        )
        return _with_data(result, _normalize_items(result.get("data"), _normalize_reservation))

    async def get_my_borrows(self, ctx: ToolContext, status: str | None = None) -> dict[str, Any]:
        params = {"status": status} if status else None
        return await self._request(ctx, "GET", "/internal/agent/borrows/my", params=params)

    async def search_books(
        self,
        ctx: ToolContext,
        keyword: str,
        category: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"keyword": keyword}
        if category:
            params["category"] = category
        return await self._request(ctx, "GET", "/internal/agent/books", params=params)

    # --------------------------------------------------------------- 写操作

    async def propose_reservation(
        self,
        ctx: ToolContext,
        room_id: int,
        date_text: str,
        start_slot: int,
        end_slot: int,
        seat_id: int | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "roomId": room_id,
            "date": date_text,
            "startSlot": start_slot,
            "endSlot": end_slot,
            "sessionId": ctx.session_id,
            "conversationId": ctx.conversation_id,
        }
        if seat_id is not None:
            body["seatId"] = seat_id
        result = await self._request(ctx, "POST", "/internal/agent/proposals", body=body)
        # 工具层统一从 data.proposal 提升提案；冲突时后端会把 alternatives 放在 data 里。
        return _with_data(result, _normalize_proposal(result.get("data"), ctx))

    async def cancel_reservation(
        self,
        ctx: ToolContext,
        reservation_id: int,
        reason: str,
    ) -> dict[str, Any]:
        return await self._request(
            ctx,
            "POST",
            f"/internal/agent/reservations/{reservation_id}/cancel",
            body={"reason": reason},
        )

    # --------------------------------------------------------------- 审计日志

    async def log_action(
        self,
        ctx: ToolContext,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        latency_ms: int,
    ) -> None:
        payload = {
            "conversationId": ctx.conversation_id,
            "traceId": ctx.trace_id,
            "toolName": tool_name,
            "requestJson": arguments,
            "responseJson": result,
            "success": 1 if result.get("ok") else 0,
            "latencyMs": latency_ms,
        }
        if not self.settings.use_mock_backend:
            # Spring Boot 的 ActionLogDTO 要求 JSON 字符串与 Boolean。
            payload["requestJson"] = json.dumps(arguments, ensure_ascii=False, default=str)
            payload["responseJson"] = json.dumps(result, ensure_ascii=False, default=str)
            payload["success"] = bool(result.get("ok"))
        try:
            if self.settings.use_mock_backend:
                mock_backend.handle(
                    "POST",
                    "/internal/agent/action-logs",
                    body=payload,
                    user_id=ctx.user_id,
                    role=ctx.role,
                    trace_id=ctx.trace_id,
                    session_id=ctx.session_id,
                    conversation_id=ctx.conversation_id,
                )
                return
            async with httpx.AsyncClient(
                base_url=self.settings.spring_boot_base_url,
                timeout=1.0,
            ) as client:
                await client.post(
                    "/internal/agent/action-logs",
                    json=payload,
                    headers=self._headers(ctx),
                )
        except Exception:  # noqa: BLE001 - 审计失败不能影响主流程
            logger.debug("写工具审计日志失败", exc_info=True)


tool_client = ToolClient()
