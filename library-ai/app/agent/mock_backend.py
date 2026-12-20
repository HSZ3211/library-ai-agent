"""开发期 Mock 的 Spring Boot 内部接口。

USE_MOCK_BACKEND=true 时，FastAPI 不发起真实 HTTP，而是调用这里，
用确定性的假数据跑通“规则问答 → 查房间/座位 → 生成提案”的完整链路。
正式联调时把 USE_MOCK_BACKEND 设为 false。

注意：业务校验的唯一权威仍是 Spring Boot；Mock 只模拟接口契约。
"""

from __future__ import annotations

import hashlib
import re
from datetime import timedelta
from typing import Any

from app.common import timeutil
from app.common.errors import ErrorCode, failure, success
from app.common.trace import new_proposal_id

_ROOMS: list[dict[str, Any]] = [
    {
        "roomId": 1,
        "name": "图书馆三层自习室",
        "building": "图书馆",
        "floor": 3,
        "openStart": "08:00",
        "openEnd": "22:00",
        "bookableStart": 8,
        "bookableEnd": 22,
        "seatCount": 20,
        "seatPrefix": "A",
    },
    {
        "roomId": 2,
        "name": "图书馆四层静音自习室",
        "building": "图书馆",
        "floor": 4,
        "openStart": "08:00",
        "openEnd": "22:00",
        "bookableStart": 8,
        "bookableEnd": 22,
        "seatCount": 16,
        "seatPrefix": "B",
    },
    {
        "roomId": 3,
        "name": "图书馆五层研讨自习室",
        "building": "图书馆",
        "floor": 5,
        "openStart": "08:30",
        "openEnd": "21:30",
        "bookableStart": 9,
        "bookableEnd": 21,
        "seatCount": 12,
        "seatPrefix": "C",
    },
]

_MOCK_USERS: dict[int, dict[str, Any]] = {
    1: {
        "userId": 1,
        "realName": "张同学",
        "userNo": "2023001",
        "readerType": "UNDERGRAD",
        "creditScore": 92,
        "activeBorrows": 2,
        "overdueCount": 0,
        "unpaidFine": 0.0,
    },
    2: {
        "userId": 2,
        "realName": "李同学",
        "userNo": "2023002",
        "readerType": "UNDERGRAD",
        "creditScore": 55,
        "activeBorrows": 0,
        "overdueCount": 0,
        "unpaidFine": 0.0,
    },
    3: {
        "userId": 3,
        "realName": "王同学",
        "userNo": "2023003",
        "readerType": "GRADUATE",
        "creditScore": 78,
        "activeBorrows": 3,
        "overdueCount": 1,
        "unpaidFine": 2.4,
    },
}

_BOOKS: list[dict[str, Any]] = [
    {"bookId": 1, "title": "数据结构与算法分析", "author": "Mark Allen Weiss", "category": "计算机", "availableCopies": 3},
    {"bookId": 2, "title": "算法导论", "author": "Thomas H. Cormen", "category": "计算机", "availableCopies": 2},
    {"bookId": 3, "title": "深入理解计算机系统", "author": "Randal E. Bryant", "category": "计算机", "availableCopies": 1},
    {"bookId": 4, "title": "中国图书馆分类法", "author": "国家图书馆", "category": "图书馆学", "availableCopies": 2},
    {"bookId": 5, "title": "平凡的世界", "author": "路遥", "category": "文学", "availableCopies": 4},
]

_BORROWS: dict[int, list[dict[str, Any]]] = {
    1: [
        {"borrowId": 101, "bookTitle": "算法导论", "dueDate": (timeutil.today() + timedelta(days=12)).isoformat(), "status": "BORROWED", "overdueDays": 0, "fine": 0.0},
        {"borrowId": 102, "bookTitle": "数据结构与算法分析", "dueDate": (timeutil.today() + timedelta(days=3)).isoformat(), "status": "BORROWED", "overdueDays": 0, "fine": 0.0},
    ],
    3: [
        {"borrowId": 201, "bookTitle": "深入理解计算机系统", "dueDate": (timeutil.today() - timedelta(days=3)).isoformat(), "status": "OVERDUE", "overdueDays": 3, "fine": 0.6},
    ],
}

_proposals: dict[str, dict[str, Any]] = {}
_action_logs: list[dict[str, Any]] = []
_reservations: dict[int, list[dict[str, Any]]] = {
    1: [
        {
            "reservationId": 9001,
            "reservationNo": "R20261212001",
            "roomId": 1,
            "roomName": "图书馆三层自习室",
            "seatId": 3,
            "seatNo": "A03",
            "date": (timeutil.today() + timedelta(days=1)).isoformat(),
            "startSlot": 3,
            "endSlot": 3,
            "startTime": f"{(timeutil.today() + timedelta(days=1)).isoformat()} 10:00",
            "endTime": f"{(timeutil.today() + timedelta(days=1)).isoformat()} 11:00",
            "status": "PENDING",
            "checkinCode": "482913",
        }
    ]
}

def reset_mock_state() -> None:
    _proposals.clear()
    _action_logs.clear()


def _ok(data: Any = None) -> dict[str, Any]:
    return success(data)


def _fail(code: int, message: str, data: Any = None) -> dict[str, Any]:
    return failure(code, message, data)


def _room(room_id: int) -> dict[str, Any] | None:
    return next((room for room in _ROOMS if room["roomId"] == room_id), None)


def _seats(room: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "seatId": (room["roomId"] - 1) * 100 + i,
            "seatNo": f"{room['seatPrefix']}{i:02d}",
            "roomId": room["roomId"],
            "enabled": True,
        }
        for i in range(1, room["seatCount"] + 1)
    ]


def _occupied(date_text: str, slot: int, seat_id: int) -> bool:
    digest = hashlib.sha256(f"{date_text}:{slot}:{seat_id}".encode("utf-8")).digest()
    # 约 30% 的座位时段被占用，保证演示时既有空位也会遇到冲突。
    return digest[0] % 10 < 3


def _seat_map(room: dict[str, Any], date_text: str, start_slot: int, end_slot: int) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for seat in _seats(room):
        busy = [slot for slot in range(start_slot, end_slot + 1) if _occupied(date_text, slot, seat["seatId"])]
        items.append(
            {
                "seatId": seat["seatId"],
                "seatNo": seat["seatNo"],
                "available": not busy,
                "busySlots": busy,
                "status": "AVAILABLE" if not busy else "OCCUPIED",
            }
        )
    return {
        "roomId": room["roomId"],
        "roomName": room["name"],
        "date": date_text,
        "startSlot": start_slot,
        "endSlot": end_slot,
        "openStart": room["openStart"],
        "openEnd": room["openEnd"],
        "seats": items,
    }


def _user_status(user_id: int) -> dict[str, Any]:
    base = dict(
        _MOCK_USERS.get(
            user_id,
            {
                "userId": user_id,
                "realName": "演示同学",
                "userNo": f"2023{user_id:03d}",
                "readerType": "UNDERGRAD",
                "creditScore": 100,
                "activeBorrows": 0,
                "overdueCount": 0,
                "unpaidFine": 0.0,
            },
        )
    )
    # 与 Spring Boot BorrowRules / CreditService / ReservationService 保持一致：
    # - 借阅上限按读者类型：本科生 10 册，研究生与教职工 20 册；
    # - 欠款锁定阈值：学生（本科/研究生）1 元，教职工 5 元，仅影响借阅；
    # - 信用分低于 60 分才暂停预约。
    reader_type = str(base.get("readerType") or "UNDERGRAD").upper()
    credit = int(base["creditScore"])
    active = int(base["activeBorrows"])
    fine = float(base["unpaidFine"])
    limit = 20 if reader_type in {"GRADUATE", "STAFF"} else 10
    fine_threshold = 5.0 if reader_type == "STAFF" else 1.0
    fine_locked = fine >= fine_threshold
    can_reserve = credit >= 60
    can_borrow = can_reserve and active < limit and not fine_locked
    reasons: list[str] = []
    if credit < 60:
        reasons.append("信用分低于 60")
    if fine_locked:
        reasons.append(f"未缴超期欠款已达 {fine_threshold:g} 元，借阅权限已锁定")
    if active >= limit:
        reasons.append(f"已达借阅上限（{limit} 册）")
    base["borrowLimit"] = limit
    base["canBorrow"] = can_borrow
    base["canReserve"] = can_reserve
    base["restrictionReasons"] = reasons
    return base


def _validate_slots(start_slot: int, end_slot: int) -> str | None:
    if not (1 <= start_slot <= end_slot <= 14):
        return "时段参数必须在 1–14 之间，且开始不晚于结束"
    if end_slot - start_slot + 1 > 4:
        return "单次预约最多连续 4 个时段"
    return None


def _validate_room_window(room: dict[str, Any], start_slot: int, end_slot: int) -> str | None:
    start_hour = timeutil.slot_start_hour(start_slot)
    end_hour = timeutil.slot_end_hour(end_slot)
    if start_hour < room["bookableStart"] or end_hour > room["bookableEnd"]:
        return f"该房间可预约时间为 {room['bookableStart']:02d}:00–{room['bookableEnd']:02d}:00"
    return None


def _create_proposal(body: dict[str, Any], user_id: int, session_id: str | None, conversation_id: int | None) -> dict[str, Any]:
    room_id = int(body.get("roomId") or 0)
    date_text = str(body.get("date") or "")
    start_slot = int(body.get("startSlot") or 0)
    end_slot = int(body.get("endSlot") or 0)
    seat_id = body.get("seatId")
    seat_id = int(seat_id) if seat_id not in (None, "") else None

    room = _room(room_id)
    if not room:
        return _fail(ErrorCode.NOT_FOUND, "自习室不存在")

    slot_error = _validate_slots(start_slot, end_slot)
    if slot_error:
        return _fail(ErrorCode.PARAM, slot_error)
    window_error = _validate_room_window(room, start_slot, end_slot)
    if window_error:
        return _fail(ErrorCode.PARAM, window_error)

    try:
        reserve_date = timeutil.parse_date(date_text)
    except ValueError:
        return _fail(ErrorCode.PARAM, "日期格式应为 YYYY-MM-DD")
    today = timeutil.today()
    if reserve_date < today or reserve_date > timeutil.max_reserve_date(today):
        return _fail(
            ErrorCode.PARAM,
            f"只能预约今天起 7 天内（{timeutil.date_range_text(today)}）的座位",
        )

    status = _user_status(user_id)
    if not status["canReserve"]:
        return _fail(ErrorCode.CREDIT_NOT_ENOUGH, "信用分低于 60，暂不能预约座位", status)

    seat_map = _seat_map(room, date_text, start_slot, end_slot)
    available = [seat for seat in seat_map["seats"] if seat["available"]]
    if not available:
        return _fail(ErrorCode.SEAT_CONFLICT, "该时段已无可用座位", {"alternatives": []})

    chosen: dict[str, Any] | None = None
    if seat_id is not None:
        chosen = next((seat for seat in seat_map["seats"] if seat["seatId"] == seat_id), None)
        if chosen is None:
            return _fail(ErrorCode.NOT_FOUND, "座位不存在")
        if not chosen["available"]:
            alternatives = [{"seatId": s["seatId"], "seatNo": s["seatNo"]} for s in available[:3]]
            return _fail(ErrorCode.SEAT_CONFLICT, "该座位在所选时段已被预约", {"alternatives": alternatives})
    else:
        chosen = available[0]

    alternatives = [
        {"seatId": s["seatId"], "seatNo": s["seatNo"]}
        for s in available
        if s["seatId"] != chosen["seatId"]
    ][:3]

    proposal_id = new_proposal_id()
    now = timeutil.now()
    proposal = {
        "proposalId": proposal_id,
        "userId": user_id,
        "conversationId": conversation_id,
        "sessionId": session_id,
        "roomId": room["roomId"],
        "roomName": room["name"],
        "seatId": chosen["seatId"],
        "seatNo": chosen["seatNo"],
        "date": date_text,
        "startSlot": start_slot,
        "endSlot": end_slot,
        "startTime": f"{date_text} {timeutil.slot_start_hour(start_slot):02d}:00",
        "endTime": f"{date_text} {timeutil.slot_end_hour(end_slot):02d}:00",
        "alternatives": alternatives,
        "status": "PENDING",
        "expiresAt": (now + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S"),
        "createTime": now.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _proposals[proposal_id] = proposal
    return _ok({"proposal": proposal})


def _filter_reservations(user_id: int, params: dict[str, Any]) -> list[dict[str, Any]]:
    items = _reservations.get(user_id, [])
    date_filter = params.get("date")
    status_filter = params.get("status")
    if date_filter:
        items = [item for item in items if item["date"] == date_filter]
    if status_filter:
        items = [item for item in items if item["status"] == status_filter]
    return items


def _cancel_reservation(reservation_id: int, user_id: int, reason: str) -> dict[str, Any]:
    for item in _reservations.get(user_id, []):
        if int(item["reservationId"]) == reservation_id:
            if item["status"] != "PENDING":
                return _fail(ErrorCode.STATUS_INVALID, "当前预约状态不允许取消")
            item["status"] = "CANCELLED"
            item["cancelReason"] = reason
            return _ok({"reservationId": reservation_id, "status": "CANCELLED"})
    return _fail(ErrorCode.NOT_FOUND, "预约不存在或不属于当前用户")


def handle(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
    user_id: int,
    role: str = "STUDENT",
    trace_id: str = "",
    session_id: str | None = None,
    conversation_id: int | None = None,
) -> dict[str, Any]:
    params = params or {}
    body = body or {}
    method = method.upper()

    match = re.fullmatch(r"/internal/agent/users/(\d+)/status", path)
    if method == "GET" and match:
        target = int(match.group(1))
        if target != user_id:
            return _fail(ErrorCode.FORBIDDEN, "不允许查询其他用户")
        return _ok(_user_status(user_id))

    if method == "GET" and path == "/internal/agent/rooms":
        building = params.get("building")
        rooms = [
            {
                "roomId": room["roomId"],
                "name": room["name"],
                "building": room["building"],
                "floor": room["floor"],
                "openStart": room["openStart"],
                "openEnd": room["openEnd"],
                "seatCount": room["seatCount"],
            }
            for room in _ROOMS
            if not building or building in room["building"] or building in room["name"]
        ]
        return _ok({"items": rooms, "total": len(rooms)})

    match = re.fullmatch(r"/internal/agent/rooms/(\d+)/seat-map", path)
    if method == "GET" and match:
        room = _room(int(match.group(1)))
        if not room:
            return _fail(ErrorCode.NOT_FOUND, "自习室不存在")
        try:
            date_text = str(params.get("date") or "")
            timeutil.parse_date(date_text)
            start_slot = int(params.get("startSlot") or 0)
            end_slot = int(params.get("endSlot") or 0)
        except (ValueError, TypeError):
            return _fail(ErrorCode.PARAM, "座位查询参数不合法")
        error = _validate_slots(start_slot, end_slot)
        if error:
            return _fail(ErrorCode.PARAM, error)
        return _ok(_seat_map(room, date_text, start_slot, end_slot))

    if method == "GET" and path == "/internal/agent/reservations/my":
        items = _filter_reservations(user_id, params)
        return _ok({"items": items, "total": len(items)})

    if method == "GET" and path == "/internal/agent/borrows/my":
        items = _BORROWS.get(user_id, [])
        status_filter = params.get("status")
        if status_filter:
            items = [item for item in items if item["status"] == status_filter]
        return _ok({"items": items, "total": len(items)})

    if method == "GET" and path == "/internal/agent/books":
        keyword = str(params.get("keyword") or "").strip().lower()
        category = params.get("category")
        items = [
            book
            for book in _BOOKS
            if (not keyword or keyword in book["title"].lower() or keyword in book["author"].lower())
            and (not category or category == book["category"])
        ]
        return _ok({"items": items, "total": len(items)})

    if method == "POST" and path == "/internal/agent/proposals":
        return _create_proposal(
            body,
            user_id=user_id,
            session_id=session_id or body.get("sessionId"),
            conversation_id=conversation_id or body.get("conversationId"),
        )

    match = re.fullmatch(r"/internal/agent/proposals/([\w-]+)", path)
    if method == "GET" and match:
        proposal = _proposals.get(match.group(1))
        if not proposal:
            return _fail(ErrorCode.NOT_FOUND, "提案不存在")
        if int(proposal["userId"]) != user_id:
            return _fail(ErrorCode.FORBIDDEN, "无权访问该提案")
        return _ok({"proposal": proposal})

    if method == "POST" and path == "/internal/agent/action-logs":
        _action_logs.append({**body, "userId": user_id, "traceId": trace_id})
        return _ok({"logged": True})

    match = re.fullmatch(r"/internal/agent/reservations/(\d+)/cancel", path)
    if method == "POST" and match:
        return _cancel_reservation(
            int(match.group(1)),
            user_id,
            str(body.get("reason") or "用户取消"),
        )

    return _fail(ErrorCode.NOT_FOUND, f"内部接口不存在：{method} {path}")


def action_logs() -> list[dict[str, Any]]:
    """测试辅助。"""
    return list(_action_logs)


def proposals() -> dict[str, dict[str, Any]]:
    """测试辅助。"""
    return dict(_proposals)
