"""工具 schema 与执行（对应开发文档 10.4）。

约定：
- 工具结果统一为 {"ok": true/false, "data": ..., "errorCode": ..., "message": ...}；
- userId 永远来自请求头，工具参数中不接受 userId；
- 工具异常不把堆栈返回给模型；
- 每次调用都写 agent_action_log（尽力而为）。
"""

from __future__ import annotations

import logging
import re
import time
from datetime import date
from typing import Any

from app.agent.context import ToolContext
from app.agent.tool_client import tool_client
from app.common.errors import ErrorCode
from app.config import get_settings

logger = logging.getLogger(__name__)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RESERVATION_STATUS = {"PENDING", "CHECKED_IN", "COMPLETED", "CANCELLED", "NO_SHOW"}
_BORROW_STATUS = {"BORROWED", "RETURNED", "OVERDUE"}

P0_TOOL_NAMES = (
    "get_my_status",
    "list_rooms",
    "get_seat_map",
    "get_my_reservations",
    "propose_reservation",
)
P1_TOOL_NAMES = ("get_my_borrows", "search_books")


class ToolArgumentError(ValueError):
    pass


def _fn(
    name: str,
    description: str,
    properties: dict[str, Any],
    required: list[str],
) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        },
    }


_DATE_PROP = {
    "type": "string",
    "pattern": "^\\d{4}-\\d{2}-\\d{2}$",
    "description": "日期，格式 YYYY-MM-DD，必须在今天起 7 天内",
}


def tool_definitions(enable_p1: bool | None = None) -> list[dict[str, Any]]:
    if enable_p1 is None:
        enable_p1 = get_settings().enable_p1_tools

    tools = [
        _fn(
            "get_my_status",
            "只读。查询当前登录用户的信用分、借阅上限、在借数量、逾期数量、未缴罚金，以及后端判定的 canBorrow（能否借阅）和 canReserve（能否预约）。userId 自动取自登录上下文。",
            {},
            [],
        ),
        _fn(
            "list_rooms",
            "只读。查询可预约的自习室列表、楼层、开放时间与座位数。可按楼栋或房间关键词过滤。",
            {
                "building": {
                    "type": "string",
                    "description": "可选。楼栋或房间关键词，例如“图书馆”“三层”。",
                }
            },
            [],
        ),
        _fn(
            "get_seat_map",
            "只读。查询指定自习室在某日期、某连续时段内每个座位的可用情况。必须先用 list_rooms 获取 room_id，禁止编造 room_id。",
            {
                "room_id": {"type": "integer", "minimum": 1, "description": "自习室 id，来自 list_rooms。"},
                "date": _DATE_PROP,
                "start_slot": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 14,
                    "description": "开始时段，1=08:00-09:00，……，14=21:00-22:00。",
                },
                "end_slot": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 14,
                    "description": "结束时段（包含），与开始时段连续且最多 4 段。",
                },
            },
            ["room_id", "date", "start_slot", "end_slot"],
        ),
        _fn(
            "get_my_reservations",
            "只读。查询当前用户的预约记录，可按日期或状态过滤。用户询问“我的预约”“我的预约在哪里查看”等个人预约情况时，先调用本工具并展示实际记录，不要只提示去页面查看（用户要求取消预约时除外，取消统一引导到“我的预约”页面）。",
            {
                "date": {**_DATE_PROP, "description": "可选。日期，格式 YYYY-MM-DD。"},
                "status": {
                    "type": "string",
                    "enum": sorted(_RESERVATION_STATUS),
                    "description": "可选。预约状态。",
                },
            },
            [],
        ),
        _fn(
            "propose_reservation",
            "只生成待确认的预约提案，不会创建预约。用户在界面点击确认后才生效。必须先用 get_seat_map 确认座位可用；seat_id 可选，不传则由后端选座。",
            {
                "room_id": {"type": "integer", "minimum": 1, "description": "自习室 id，来自 list_rooms。"},
                "date": _DATE_PROP,
                "start_slot": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 14,
                    "description": "开始时段，1=08:00-09:00，……，14=21:00-22:00。",
                },
                "end_slot": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 14,
                    "description": "结束时段（包含），与开始时段连续且最多 4 段。",
                },
                "seat_id": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "可选。主选座位 id，来自 get_seat_map；不传则自动选座。",
                },
            },
            ["room_id", "date", "start_slot", "end_slot"],
        ),
    ]

    if enable_p1:
        tools.extend(
            [
                _fn(
                    "get_my_borrows",
                    "只读。查询当前用户的借阅记录。",
                    {
                        "status": {
                            "type": "string",
                            "enum": sorted(_BORROW_STATUS),
                            "description": "可选。借阅状态。",
                        }
                    },
                    [],
                ),
                _fn(
                    "search_books",
                    "只读。按书名、作者或分类关键词检索馆藏图书。",
                    {
                        "keyword": {"type": "string", "description": "检索关键词。"},
                        "category": {"type": "string", "description": "可选。分类。"},
                    },
                    ["keyword"],
                ),
            ]
        )
    return tools


def enabled_tool_names(enable_p1: bool | None = None) -> set[str]:
    if enable_p1 is None:
        enable_p1 = get_settings().enable_p1_tools
    return set(P0_TOOL_NAMES) | (set(P1_TOOL_NAMES) if enable_p1 else set())


# ------------------------------------------------------------------ 参数校验


def _reject_user_id(args: dict[str, Any]) -> None:
    for key in args:
        if key.lower() in {"user_id", "userid"}:
            raise ToolArgumentError("工具参数中不允许指定 userId，用户身份由登录上下文确定")


def _req_int(args: dict[str, Any], name: str, minimum: int = 1, maximum: int | None = None) -> int:
    if name not in args or args[name] is None:
        raise ToolArgumentError(f"缺少参数：{name}")
    value = args[name]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolArgumentError(f"参数 {name} 必须是整数")
    if value < minimum or (maximum is not None and value > maximum):
        bound = f"{minimum}–{maximum}" if maximum is not None else f"≥{minimum}"
        raise ToolArgumentError(f"参数 {name} 超出范围（{bound}）")
    return value


def _opt_int(args: dict[str, Any], name: str, minimum: int = 1) -> int | None:
    if args.get(name) in (None, ""):
        return None
    return _req_int(args, name, minimum=minimum)


def _req_date(args: dict[str, Any], name: str = "date", required: bool = True) -> str | None:
    value = args.get(name)
    if value in (None, ""):
        if required:
            raise ToolArgumentError(f"缺少参数：{name}")
        return None
    text = str(value).strip()
    if not _DATE_RE.match(text):
        raise ToolArgumentError(f"参数 {name} 必须是 YYYY-MM-DD 格式")
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise ToolArgumentError(f"参数 {name} 不是合法日期") from exc
    return text


def _req_text(args: dict[str, Any], name: str, max_len: int = 200) -> str:
    value = str(args.get(name) or "").strip()
    if not value:
        raise ToolArgumentError(f"缺少参数：{name}")
    if len(value) > max_len:
        raise ToolArgumentError(f"参数 {name} 过长（最多 {max_len} 字）")
    return value


def _validate_range(args: dict[str, Any]) -> tuple[int, int]:
    start_slot = _req_int(args, "start_slot", 1, 14)
    end_slot = _req_int(args, "end_slot", 1, 14)
    if start_slot > end_slot:
        raise ToolArgumentError("start_slot 不能晚于 end_slot")
    if end_slot - start_slot + 1 > 4:
        raise ToolArgumentError("单次预约最多连续 4 个时段")
    return start_slot, end_slot


# ------------------------------------------------------------------ 执行


async def _dispatch(name: str, args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    _reject_user_id(args)

    if name == "get_my_status":
        return await tool_client.get_user_status(ctx)

    if name == "list_rooms":
        building = str(args.get("building") or "").strip() or None
        return await tool_client.list_rooms(ctx, building=building)

    if name == "get_seat_map":
        room_id = _req_int(args, "room_id")
        date_text = _req_date(args)
        start_slot, end_slot = _validate_range(args)
        return await tool_client.get_seat_map(ctx, room_id, str(date_text), start_slot, end_slot)

    if name == "get_my_reservations":
        date_text = _req_date(args, required=False)
        status = str(args.get("status") or "").strip().upper() or None
        if status and status not in _RESERVATION_STATUS:
            raise ToolArgumentError("status 取值不合法")
        return await tool_client.get_my_reservations(ctx, date_text=date_text, status=status)

    if name == "propose_reservation":
        room_id = _req_int(args, "room_id")
        date_text = _req_date(args)
        start_slot, end_slot = _validate_range(args)
        seat_id = _opt_int(args, "seat_id")
        return await tool_client.propose_reservation(
            ctx,
            room_id=room_id,
            date_text=str(date_text),
            start_slot=start_slot,
            end_slot=end_slot,
            seat_id=seat_id,
        )

    if name == "get_my_borrows":
        status = str(args.get("status") or "").strip().upper() or None
        if status and status not in _BORROW_STATUS:
            raise ToolArgumentError("status 取值不合法")
        return await tool_client.get_my_borrows(ctx, status=status)

    if name == "search_books":
        keyword = _req_text(args, "keyword", 50)
        category = str(args.get("category") or "").strip() or None
        return await tool_client.search_books(ctx, keyword, category=category)

    raise ToolArgumentError(f"工具不存在：{name}")


async def execute_tool(name: str, args: dict[str, Any] | None, ctx: ToolContext) -> dict[str, Any]:
    args = dict(args or {})
    if name not in enabled_tool_names():
        available = ", ".join(sorted(enabled_tool_names()))
        return {
            "ok": False,
            "errorCode": ErrorCode.PARAM,
            "message": f"工具不存在或未启用：{name}。可用工具：{available}",
        }

    started = time.perf_counter()
    try:
        result = await _dispatch(name, args, ctx)
    except ToolArgumentError as exc:
        result = {"ok": False, "errorCode": ErrorCode.PARAM, "message": str(exc)}
    except Exception:  # noqa: BLE001
        logger.exception("工具执行异常: %s", name)
        result = {
            "ok": False,
            "errorCode": ErrorCode.INTERNAL,
            "message": "系统繁忙，请稍后重试",
        }

    # 把提案提升到顶层，方便 Agent 循环直接取用，不解析自然语言。
    if result.get("ok") and isinstance(result.get("data"), dict):
        proposal = result["data"].get("proposal")
        if proposal:
            result["proposal"] = proposal

    latency_ms = int((time.perf_counter() - started) * 1000)
    try:
        await tool_client.log_action(ctx, name, args, result, latency_ms)
    except Exception:  # noqa: BLE001
        logger.debug("工具审计失败", exc_info=True)
    return result
