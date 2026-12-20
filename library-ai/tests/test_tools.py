import asyncio
from datetime import timedelta

from app.agent import mock_backend
from app.agent.context import ToolContext
from app.agent.tools import execute_tool
from app.common import timeutil


def _ctx(user_id: int = 1) -> ToolContext:
    return ToolContext(user_id=user_id, role="STUDENT", trace_id="t_tool_test")


def _tomorrow() -> str:
    return (timeutil.today() + timedelta(days=1)).isoformat()


def test_get_my_status():
    result = asyncio.run(execute_tool("get_my_status", {}, _ctx(1)))
    assert result["ok"] is True
    assert result["data"]["creditScore"] == 92


def test_status_fields_follow_reader_type_and_borrow_rules():
    undergrad = asyncio.run(execute_tool("get_my_status", {}, _ctx(1)))["data"]
    assert undergrad["borrowLimit"] == 10
    assert undergrad["canBorrow"] is True
    assert undergrad["canReserve"] is True

    low_credit = asyncio.run(execute_tool("get_my_status", {}, _ctx(2)))["data"]
    assert low_credit["canBorrow"] is False
    assert low_credit["canReserve"] is False

    # 用户 3：研究生（20 册），信用 78（≥60），欠款 2.4 元已达学生 1 元锁定阈值，且有逾期。
    # 欠款只锁定借阅权限，不阻止预约座位。
    graduate = asyncio.run(execute_tool("get_my_status", {}, _ctx(3)))["data"]
    assert graduate["borrowLimit"] == 20
    assert graduate["canBorrow"] is False
    assert graduate["canReserve"] is True


def test_user_id_argument_is_rejected():
    result = asyncio.run(execute_tool("get_my_status", {"user_id": 2}, _ctx(1)))
    assert result["ok"] is False
    assert result["errorCode"] == 40001
    assert "userId" in result["message"] or "user_id" in result["message"]


def test_list_rooms():
    result = asyncio.run(execute_tool("list_rooms", {}, _ctx()))
    assert result["ok"] is True
    assert result["data"]["total"] >= 3


def test_propose_reservation_success():
    result = asyncio.run(
        execute_tool(
            "propose_reservation",
            {"room_id": 1, "date": _tomorrow(), "start_slot": 7, "end_slot": 8},
            _ctx(1),
        )
    )
    assert result["ok"] is True
    proposal = result["proposal"]
    assert proposal["proposalId"].startswith("p_")
    assert proposal["status"] == "PENDING"
    assert proposal["startSlot"] == 7
    assert any(log["toolName"] == "propose_reservation" for log in mock_backend.action_logs())


def test_low_credit_cannot_propose():
    result = asyncio.run(
        execute_tool(
            "propose_reservation",
            {"room_id": 1, "date": _tomorrow(), "start_slot": 7, "end_slot": 8},
            _ctx(2),
        )
    )
    assert result["ok"] is False
    assert result["errorCode"] == 40904


def test_overdue_fine_user_with_enough_credit_can_still_propose():
    # 用户 3 信用 78、有逾期和 2.4 元罚金：后端只校验信用分 < 60 才禁止预约。
    result = asyncio.run(
        execute_tool(
            "propose_reservation",
            {"room_id": 1, "date": _tomorrow(), "start_slot": 7, "end_slot": 8},
            _ctx(3),
        )
    )
    assert result["ok"] is True
    assert result["proposal"]["status"] == "PENDING"


def test_seat_conflict_returns_alternatives():
    seat_id = None
    date_text = _tomorrow()
    for offset in range(7):
        candidate_date = (timeutil.today() + timedelta(days=offset)).isoformat()
        seat_map = asyncio.run(
            execute_tool(
                "get_seat_map",
                {"room_id": 1, "date": candidate_date, "start_slot": 7, "end_slot": 8},
                _ctx(),
            )
        )
        assert seat_map["ok"] is True
        occupied = [seat for seat in seat_map["data"]["seats"] if not seat["available"]]
        if occupied:
            seat_id = occupied[0]["seatId"]
            date_text = candidate_date
            break

    assert seat_id is not None, "Mock 数据应至少有一个被占用座位"
    result = asyncio.run(
        execute_tool(
            "propose_reservation",
            {"room_id": 1, "date": date_text, "start_slot": 7, "end_slot": 8, "seat_id": seat_id},
            _ctx(),
        )
    )
    assert result["ok"] is False
    assert result["errorCode"] == 40902
    assert result["alternatives"]


def test_invalid_slot_range():
    result = asyncio.run(
        execute_tool(
            "propose_reservation",
            {"room_id": 1, "date": _tomorrow(), "start_slot": 1, "end_slot": 6},
            _ctx(),
        )
    )
    assert result["ok"] is False
    assert result["errorCode"] == 40001
    assert "4 个时段" in result["message"]


def test_p1_book_search():
    result = asyncio.run(execute_tool("search_books", {"keyword": "算法"}, _ctx()))
    assert result["ok"] is True
    assert result["data"]["total"] >= 1
