"""无 LLM（或 LLM 故障）时的确定性 Agent。

能力：
- 规则问答：关键词检索知识库，返回带 [n] 的规则原文；
- 个人信用/预约查询：调用工具并格式化；
- 座位预约：槽位校验 → 查房间 → 查座位 → 生成待确认提案。

它不替代 Spring Boot 的业务校验；propose_reservation 仍由业务服务最终裁决。
"""

from __future__ import annotations

import re
import time
from typing import Any

from app.agent.context import ToolContext
from app.agent.tools import execute_tool
from app.common import timeutil
from app.config import get_settings
from app.dialogue.intent import Intent
from app.dialogue.slots import SlotExtraction, missing_question, parse_floor

_STATUS_LABEL = {
    "PENDING": "待签到",
    "CHECKED_IN": "已签到",
    "COMPLETED": "已完成",
    "CANCELLED": "已取消",
    "NO_SHOW": "爽约",
    "BORROWED": "在借",
    "OVERDUE": "逾期",
    "RETURNED": "已归还",
}


def _money(value: Any) -> str:
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return "0.00"


def _time_label(value: Any) -> str:
    """HH:MM，兼容 Mock 的 "YYYY-MM-DD HH:MM" 与 Spring Boot 的 ISO 时间。"""
    text = str(value or "").strip()
    if "T" in text:
        text = text.split("T", 1)[1]
    elif " " in text:
        text = text.split(" ", 1)[1]
    return text[:5]


def _room_window_text(room: dict[str, Any]) -> str:
    start_slot = room.get("openSlotStart") or room.get("bookableStart")
    end_slot = room.get("openSlotEnd") or room.get("bookableEnd")
    if isinstance(start_slot, int) and isinstance(end_slot, int) and 1 <= start_slot <= end_slot <= 14:
        return timeutil.slot_range_label(start_slot, end_slot)
    start = str(room.get("openStart") or "")
    end = str(room.get("openEnd") or "")
    if start and end:
        return f"{start}–{end}"
    return ""


def _items(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        for key in ("items", "list", "records"):
            value = data.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def _trace_entry(name: str, arguments: dict[str, Any], result: dict[str, Any], latency_ms: int) -> dict:
    return {
        "name": name,
        "arguments": arguments,
        "ok": bool(result.get("ok")),
        "latency_ms": latency_ms,
    }


async def _call(
    name: str,
    args: dict[str, Any],
    ctx: ToolContext,
    trace: list[dict],
) -> dict[str, Any]:
    started = time.perf_counter()
    result = await execute_tool(name, args, ctx)
    trace.append(
        _trace_entry(name, args, result, int((time.perf_counter() - started) * 1000))
    )
    return result


def build_retrieval_query(message: str, history_texts: list[str]) -> str:
    text = (message or "").strip()
    if (
        len(text) <= 14
        and any(token in text for token in ("那", "这个", "它", "呢"))
        and history_texts
    ):
        return f"{history_texts[-1]} {text}"
    return text


def _rule_answer(citations: list[dict[str, Any]]) -> str:
    if not citations:
        return "知识库中暂未收录该问题，建议咨询馆员。"
    lines = ["（未配置大模型，以下为依据知识库检索到的规则原文）", ""]
    for chunk in citations[:3]:
        text = str(chunk.get("text") or "").strip()
        if len(text) > 360:
            text = text[:360] + "…"
        lines.append(f"[{chunk['index']}] {chunk.get('section') or chunk.get('source')}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines).strip()


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _status_bool(status: dict[str, Any], camel: str, snake: str) -> bool | None:
    value = status.get(camel)
    if value is None:
        value = status.get(snake)
    return value if isinstance(value, bool) else None


def _status_limit(status: dict[str, Any]) -> int | None:
    """借阅上限由后端按读者类型计算（本科生 10 册、研究生和教职工 20 册）。"""
    for key in ("borrowLimit", "borrow_limit"):
        value = status.get(key)
        if value not in (None, ""):
            return _as_int(value)
    return None


def _reserve_block_reason(status: dict[str, Any]) -> str | None:
    """预约资格以后端返回的 canReserve 为准（目前仅信用分 < 60 会暂停预约）。

    只有后端没有返回 canReserve 时才按信用分兜底；逾期未还、未缴罚金本身
    不阻止预约（欠款达阈值只锁定借阅权限，见 BorrowService / 借阅规则）。
    """
    can_reserve = _status_bool(status, "canReserve", "can_reserve")
    if can_reserve is True:
        return None
    credit = _as_int(status.get("creditScore", status.get("credit_score")))
    if credit is not None and credit < 60:
        return "信用分低于 60 分"
    if can_reserve is False:
        return "当前账号不满足预约条件"
    return None


def _status_text(status: dict[str, Any]) -> str:
    credit = status.get("creditScore", status.get("credit_score", "未知"))
    active = status.get("activeBorrows", status.get("active_borrows", "未知"))
    overdue = status.get("overdueCount", status.get("overdue_count", "未知"))
    fine = _money(status.get("unpaidFine", status.get("unpaid_fine", 0)))
    limit = _status_limit(status)
    can_borrow = _status_bool(status, "canBorrow", "can_borrow")
    can_reserve = _status_bool(status, "canReserve", "can_reserve")
    credit_value = _as_int(credit)
    overdue_value = _as_int(overdue) or 0
    fine_value = _as_float(status.get("unpaidFine", status.get("unpaid_fine", 0)))

    first = f"你当前信用分 {credit} 分，在借 {active} 本"
    if limit is not None:
        first += f"（借阅上限 {limit} 本）"
    first += f"，逾期 {overdue} 本，未缴罚金 {fine} 元。"
    lines = [
        first,
        "信用分低于 60 分时暂停借阅与座位预约；借阅上限按读者类型执行（本科生 10 册、研究生和教职工 20 册，文学类 3/5 册）。",
    ]

    low_credit = credit_value is not None and credit_value < 60
    blockers: list[str] = []
    reminders: list[str] = []
    if low_credit:
        blockers.append("信用分低于 60 分，当前暂停借阅与预约，按时归还和签到可逐步恢复")
    else:
        if can_borrow is False:
            active_value = _as_int(active)
            if limit is not None and active_value is not None and active_value >= limit:
                blockers.append(f"在借数量已达借阅上限（{limit} 本），归还后可继续借阅")
            elif fine_value > 0:
                blockers.append("未缴罚金已达借阅锁定阈值（学生 1 元、教职工 5 元），借阅权限已锁定，缴清欠款后恢复")
            else:
                blockers.append("当前借阅权限受限，请到“信用中心”查看具体原因")
        if can_reserve is False:
            blockers.append("当前暂不能预约座位")

    if not low_credit:
        if overdue_value > 0:
            reminders.append(f"逾期未还 {overdue_value} 本，请尽快归还（逾期每天扣 2 分并产生超期占用费）")
        if fine_value > 0 and can_borrow is True:
            reminders.append(f"未缴罚金 {fine} 元，暂未达到借阅锁定阈值，请尽快缴清")

    if blockers:
        lines.append("当前限制：" + "；".join(blockers) + "。")
    elif reminders:
        lines.append("当前可以正常借阅和预约座位。")
    else:
        lines.append("当前没有限制，可以正常借阅和预约座位。")
    if reminders:
        lines.append("提醒：" + "；".join(reminders) + "。")
    if blockers and can_reserve is True and not low_credit:
        lines.append("座位预约不受上述限制影响，当前仍可预约座位。")
    return "\n".join(lines)


def _reservation_text(data: Any, date_text: str | None) -> str:
    items = _items(data)
    if not items:
        if date_text:
            return f"你在 {date_text} 没有预约记录。"
        return "你目前没有预约记录。"
    lines = [f"你共有 {len(items)} 条预约记录："]
    for item in items[:5]:
        label = _STATUS_LABEL.get(str(item.get("status")), str(item.get("status") or ""))
        start = _time_label(item.get("startTime"))
        end = _time_label(item.get("endTime"))
        item_date = item.get("date") or item.get("reserveDate") or ""
        time_text = (
            f"{item_date} {start}–{end}".strip()
            if start or end
            else f"时段 {item.get('startSlot')}-{item.get('endSlot')}"
        )
        lines.append(
            f"- {time_text}，{item.get('roomName', '')} {item.get('seatNo', '')}，状态：{label}"
        )
    if len(items) > 5:
        lines.append(f"……其余 {len(items) - 5} 条请在“我的预约”页面查看。")
    return "\n".join(lines)


def _room_name_list(rooms: list[dict[str, Any]]) -> str:
    return "、".join(
        f"{room.get('name')}（{room.get('floor')}层，{room.get('openStart')}-{room.get('openEnd')}）"
        for room in rooms
    )


def _resolve_room(
    rooms: list[dict[str, Any]],
    slots: SlotExtraction,
) -> tuple[dict[str, Any] | None, str]:
    if not rooms:
        return None, "当前没有可预约的自习室。"

    if slots.room_id:
        for room in rooms:
            if int(room.get("roomId", 0)) == int(slots.room_id):
                return room, ""

    hint = (slots.room_hint or slots.room_name or "").strip()
    if not hint:
        return None, f"请问你要预约哪个自习室？可预约：{_room_name_list(rooms)}。"

    floor = parse_floor(hint)
    candidates: list[dict[str, Any]] = []
    for room in rooms:
        name = str(room.get("name") or "")
        try:
            room_floor = int(room.get("floor"))
        except (TypeError, ValueError):
            room_floor = -1
        if floor is not None and room_floor == floor:
            candidates.append(room)
        elif floor is None and (hint in name or name in hint):
            candidates.append(room)

    # 去重
    unique: list[dict[str, Any]] = []
    for room in candidates:
        if all(room.get("roomId") != item.get("roomId") for item in unique):
            unique.append(room)

    if len(unique) == 1:
        return unique[0], ""
    if len(unique) > 1:
        return None, f"找到多个符合条件的自习室：{_room_name_list(unique)}。请说明具体房间。"
    return None, f"没有找到「{hint}」对应的自习室。当前可预约：{_room_name_list(rooms)}。"


def _seat_digits(value: str) -> str:
    match = re.search(r"(\d+)", value or "")
    return str(int(match.group(1))) if match else ""


def _choose_seat(
    seats: list[dict[str, Any]],
    seat_hint: str | None,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str]:
    available = [seat for seat in seats if seat.get("available")]
    if not available:
        return None, [], ""

    if seat_hint:
        hint = seat_hint.upper().replace("号", "")
        match = next(
            (
                seat
                for seat in seats
                if str(seat.get("seatNo", "")).upper() == hint
            ),
            None,
        )
        if match is None and hint.isdigit():
            match = next(
                (
                    seat
                    for seat in seats
                    if _seat_digits(str(seat.get("seatNo", ""))) == hint
                ),
                None,
            )
        if match is not None:
            if match.get("available"):
                return match, available, ""
            chosen = available[0]
            return (
                chosen,
                available,
                f"座位 {match.get('seatNo')} 在所选时段已被占用，已为你改选 {chosen.get('seatNo')}。",
            )
        chosen = available[0]
        return chosen, available, f"没有找到座位 {seat_hint}，已为你自动选择 {chosen.get('seatNo')}。"

    return available[0], available, ""


async def run_offline(
    *,
    ctx: ToolContext,
    message: str,
    intent: Intent,
    slots: SlotExtraction,
    citations: list[dict[str, Any]],
    degraded: bool,
    degraded_reason: str | None,
) -> dict[str, Any]:
    trace: list[dict] = []
    proposal: dict[str, Any] | None = None
    settings = get_settings()

    def output(reply: str) -> dict[str, Any]:
        return {
            "reply": reply,
            "proposal": proposal,
            "tool_trace": trace,
            "slots": slots,
            "degraded": degraded,
            "degraded_reason": degraded_reason,
        }

    if intent == Intent.RULE_QA:
        return output(_rule_answer(citations))

    if intent == Intent.OTHER:
        return output(
            "我只负责图书馆借阅、自习空间预约、信用分和罚金相关的问题。"
            "你可以问我“借书能借多久？”，或者说“帮我约明天下午 2 点到 4 点，三层”。"
        )

    if intent == Intent.GREETING:
        return output(
            "你好，我是小渡，静读图书馆的智能馆员。我可以解答借阅、预约、信用分和罚金规则，"
            "查询你的预约、借阅与信用状态，或帮你生成座位预约申请单（需在卡片中确认后生效）。"
        )

    if intent == Intent.SEAT_QUERY:
        # 只查询空位，不生成提案、不写库。
        rooms_result = await _call("list_rooms", {}, ctx, trace)
        if not rooms_result.get("ok"):
            return output(f"暂时无法查询自习室：{rooms_result.get('message') or '系统繁忙，请稍后重试'}。")
        rooms = _items(rooms_result.get("data"))
        if not rooms:
            return output("当前没有可预约的自习室。")
        room: dict[str, Any] | None = None
        room_error = ""
        if slots.has_room:
            room, room_error = _resolve_room(rooms, slots)
        if (
            room is not None
            and slots.reserve_date
            and slots.start_slot
            and slots.end_slot
            and not slots.errors
        ):
            seat_map_result = await _call(
                "get_seat_map",
                {
                    "room_id": int(room.get("roomId")),
                    "date": slots.date_text,
                    "start_slot": slots.start_slot,
                    "end_slot": slots.end_slot,
                },
                ctx,
                trace,
            )
            if not seat_map_result.get("ok"):
                return output(f"暂时无法查询座位：{seat_map_result.get('message') or '系统繁忙'}。")
            seat_data = seat_map_result.get("data") or {}
            seats = seat_data.get("seats") if isinstance(seat_data, dict) else None
            seats = seats if isinstance(seats, list) else []
            free = [seat for seat in seats if seat.get("available")]
            range_text = timeutil.slot_range_label(slots.start_slot, slots.end_slot)
            if free:
                names = "、".join(str(seat.get("seatNo")) for seat in free[:6])
                more = " 等" if len(free) > 6 else ""
                return output(
                    f"{slots.date_text} {room.get('name')} {range_text} 还有 {len(free)} 个空位：{names}{more}。\n"
                    "如需预约，请说“帮我约……”，我会生成待确认提案，在卡片中确认后才会占座。"
                )
            return output(f"{slots.date_text} {room.get('name')} {range_text} 已无空位，可以换个时段或房间。")

        lines = ["当前开放的自习室（当前时段空位）："]
        for item in rooms:
            open_start = str(item.get("openStart") or "-")[:5]
            open_end = str(item.get("openEnd") or "-")[:5]
            lines.append(
                f"- {item.get('name')}（开放 {open_start}-{open_end}，"
                f"空位 {item.get('availableSeats', '-')}/{item.get('totalSeats', '-')}）"
            )
        if room_error:
            lines.append(room_error)
        elif slots.has_room or slots.reserve_date or slots.start_slot:
            lines.append("请补充完整的日期、时段和房间，例如“明天下午2点到4点，三层还有空位吗”，我再帮你查具体空位。")
        return output("\n".join(lines))

    if intent == Intent.CREDIT_QUERY:
        result = await _call("get_my_status", {}, ctx, trace)
        if not result.get("ok"):
            return output(f"暂时无法查询你的信用信息：{result.get('message') or '系统繁忙，请稍后重试'}。")
        return output(_status_text(result.get("data") or {}))

    if intent == Intent.RESERVATION_STATUS:
        date_text = slots.date_text
        args = {"date": date_text} if date_text else {}
        result = await _call("get_my_reservations", args, ctx, trace)
        if not result.get("ok"):
            return output(f"暂时无法查询预约：{result.get('message') or '系统繁忙，请稍后重试'}。")
        return output(_reservation_text(result.get("data"), date_text))

    if intent == Intent.BOOK_SEARCH:
        if not settings.enable_p1_tools:
            return output("对话式图书检索暂未开放，请在“图书检索”页面搜索。")
        keyword = _extract_book_keyword(message)
        if not keyword:
            return output("请告诉我书名、作者或分类关键词，例如“数据结构”。")
        result = await _call("search_books", {"keyword": keyword}, ctx, trace)
        if not result.get("ok"):
            return output(f"图书检索失败：{result.get('message') or '系统繁忙'}。")
        items = _items(result.get("data"))
        if not items:
            return output(f"没有检索到与「{keyword}」相关的图书。")
        lines = [f"检索到 {len(items)} 本相关图书："]
        for book in items[:5]:
            lines.append(
                f"- 《{book.get('title')}》{book.get('author', '')}，可借 {book.get('availableCopies', 0)} 本"
            )
        return output("\n".join(lines))

    if intent == Intent.BORROW_STATUS:
        if not settings.enable_p1_tools:
            return output("借阅查询请在“我的借阅”页面查看。")
        result = await _call("get_my_borrows", {}, ctx, trace)
        if not result.get("ok"):
            return output(f"暂时无法查询借阅：{result.get('message') or '系统繁忙'}。")
        items = _items(result.get("data"))
        if not items:
            return output("你目前没有借阅记录。")
        lines = [f"你共有 {len(items)} 条借阅记录："]
        for item in items[:5]:
            label = _STATUS_LABEL.get(str(item.get("status")), str(item.get("status") or ""))
            lines.append(
                f"- 《{item.get('bookTitle')}》，应还 {item.get('dueDate')}，状态：{label}"
            )
        return output("\n".join(lines))

    if intent == Intent.CANCEL_RESERVATION:
        return output("为避免误操作，取消预约请到“我的预约”页面点击“取消”，并确认后生效。")

    # ---------------- SEAT_BOOKING ----------------
    if slots.errors:
        return output("\n".join(slots.errors))
    missing = slots.missing_labels()
    if missing:
        return output(missing_question(slots))

    status_result = await _call("get_my_status", {}, ctx, trace)
    if not status_result.get("ok"):
        return output(
            f"暂时无法核验预约资格：{status_result.get('message') or '系统繁忙，请稍后重试'}。"
        )
    status = status_result.get("data") or {}
    block_reason = _reserve_block_reason(status)
    if block_reason:
        return output(
            f"你当前暂不能预约座位，原因：{block_reason}。\n"
            "信用分低于 60 分时可通过按时归还、按时签到逐步恢复；"
            "如有违约或欠款，请按馆员指引处理后再试。"
        )

    rooms_result = await _call("list_rooms", {}, ctx, trace)
    if not rooms_result.get("ok"):
        return output(f"暂时无法查询自习室：{rooms_result.get('message') or '系统繁忙'}。")
    rooms = _items(rooms_result.get("data"))
    room, room_error = _resolve_room(rooms, slots)
    if room is None:
        return output(room_error)

    slots.room_id = int(room.get("roomId"))
    slots.room_name = str(room.get("name"))

    seat_map_result = await _call(
        "get_seat_map",
        {
            "room_id": slots.room_id,
            "date": slots.date_text,
            "start_slot": slots.start_slot,
            "end_slot": slots.end_slot,
        },
        ctx,
        trace,
    )
    if not seat_map_result.get("ok"):
        seat_error = seat_map_result.get("message") or "系统繁忙"
        if seat_map_result.get("errorCode") == 40001 and "开放时间" in seat_error:
            window = _room_window_text(room)
            if window:
                return output(
                    f"暂时无法查询座位：{seat_error}"
                    f"（{room.get('name')} 可预约 {window}）。"
                )
        return output(f"暂时无法查询座位：{seat_error}。")

    seat_data = seat_map_result.get("data") or {}
    seats = seat_data.get("seats") if isinstance(seat_data, dict) else None
    seats = seats if isinstance(seats, list) else []
    chosen, available, seat_note = _choose_seat(seats, slots.seat_no)
    if chosen is None:
        return output(
            f"{slots.room_name} 在 {slots.date_text} "
            f"{timeutil.slot_range_label(slots.start_slot, slots.end_slot)} 已没有空位，"
            "请换个时段或房间。"
        )

    slots.seat_id = int(chosen.get("seatId")) if chosen.get("seatId") is not None else None
    slots.seat_no = str(chosen.get("seatNo") or "")

    propose_result = await _call(
        "propose_reservation",
        {
            "room_id": slots.room_id,
            "date": slots.date_text,
            "start_slot": slots.start_slot,
            "end_slot": slots.end_slot,
            "seat_id": slots.seat_id,
        },
        ctx,
        trace,
    )

    if not propose_result.get("ok"):
        error_code = propose_result.get("errorCode")
        message = propose_result.get("message") or "生成提案失败，请稍后重试。"
        if error_code == 40902:
            alternatives = propose_result.get("alternatives") or []
            alt_text = "、".join(
                str(item.get("seatNo")) for item in alternatives if item.get("seatNo")
            )
            reply = f"{message}。"
            if alt_text:
                reply += f"备选座位：{alt_text}。你可以换个座位再试。"
            return output(reply)
        if error_code == 40904:
            return output(f"预约被拒绝：{message}。信用分恢复后再试。")
        if error_code == 40905:
            return output(f"预约被拒绝：{message}。请按提示处理后再试。")
        if error_code == 40001 and "开放时间" in message:
            window = _room_window_text(room)
            if window:
                return output(f"{message}（{room.get('name')} 可预约 {window}）。")
        return output(message)

    proposal = propose_result.get("proposal")
    if not proposal:
        return output("提案生成结果异常，请稍后重试或手动预约。")

    alternatives = proposal.get("alternatives") or []
    alt_text = "、".join(
        str(item.get("seatNo")) for item in alternatives if item.get("seatNo")
    )
    notes = [seat_note] if seat_note else []
    for note in slots.notes:
        notes.append(note)
    lines = [line for line in notes if line]
    if lines:
        lines.append("")
    lines.append(
        f"已为你生成预约提案：{proposal.get('roomName')} {proposal.get('seatNo')}，"
        f"{proposal.get('date')} {_time_label(proposal.get('startTime'))}–{_time_label(proposal.get('endTime'))}。"
    )
    if alt_text:
        lines.append(f"备选座位：{alt_text}。")
    lines.append(
        "这是待确认提案（10 分钟内有效），请在下方卡片中点击“确认预约”后才会正式生效。"
    )
    return output("\n".join(lines))


def _extract_book_keyword(text: str) -> str:
    keyword = (text or "").strip()
    keyword = re.sub(r"^(帮我|请|我想|想要|想)?\s*", "", keyword)
    keyword = re.sub(r"^(有没有|有哪些|有什么|找一下|找找|找|搜索|搜|检索|推荐)\s*", "", keyword)
    keyword = re.sub(r"^(关于|有关)\s*", "", keyword)
    keyword = re.sub(r"^(几本|一些|一本)\s*", "", keyword)
    keyword = re.sub(r"(相关的|有关的)?(图书|书籍|书)\s*(吗|呢)?[？?。！!]*$", "", keyword)
    keyword = re.sub(r"(的|之|相关|有关)$", "", keyword)
    return keyword.strip(" ，。？！?!")
