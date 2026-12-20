from datetime import datetime

import pytest

from app.common import timeutil
from app.dialogue.slots import SlotExtraction, extract_slots

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=timeutil.TZ)


def test_full_booking_slots():
    result = extract_slots("帮我约明天下午2点到4点，图书馆三层", now=NOW)
    assert result.reserve_date.isoformat() == "2026-12-13"
    assert result.start_slot == 7
    assert result.end_slot == 8
    assert result.room_hint == "三层"
    assert result.errors == []
    assert result.complete


def test_colon_range_and_room_code():
    result = extract_slots("帮我约2026-12-14 14:00-16:00 A201", now=NOW)
    assert result.reserve_date.isoformat() == "2026-12-14"
    assert (result.start_slot, result.end_slot) == (7, 8)
    assert result.room_hint == "A201"


def test_slot_index_range_phrase():
    result = extract_slots("帮我预约明天第5到第8个时段，五层", now=NOW)
    assert (result.start_slot, result.end_slot) == (5, 8)
    assert result.room_hint == "五层"
    assert result.errors == []


def test_slot_index_range_more_than_four_rejected():
    result = extract_slots("帮我预约明天第1到第6个时段，五层", now=NOW)
    assert any("4 个时段" in error for error in result.errors)


def test_out_of_window_date():
    result = extract_slots("帮我约2026-12-25 14:00-16:00 三层", now=NOW)
    assert result.errors
    assert "7 天" in result.errors[0]


def test_more_than_four_slots_rejected():
    result = extract_slots("帮我约明天13点到18点，三层", now=NOW)
    assert any("4 个时段" in error for error in result.errors)


def test_half_hour_rejected():
    result = extract_slots("帮我约明天14:30-16:00，三层", now=NOW)
    assert any("整点" in error for error in result.errors)


def test_missing_room():
    result = extract_slots("帮我约明天下午2点到4点", now=NOW)
    assert not result.errors
    assert not result.complete
    assert "房间" in "".join(result.missing_labels())


def test_previous_slots_are_merged():
    previous = SlotExtraction(
        reserve_date=datetime(2026, 12, 13).date(),
        start_slot=7,
        end_slot=8,
        room_hint="三层",
    )
    result = extract_slots("三层", now=NOW, previous=previous)
    assert result.reserve_date.isoformat() == "2026-12-13"
    assert (result.start_slot, result.end_slot) == (7, 8)
    assert result.complete


def test_modify_start_keeps_duration():
    previous = SlotExtraction(
        reserve_date=datetime(2026, 12, 13).date(),
        start_slot=7,
        end_slot=8,
        room_hint="三层",
    )
    result = extract_slots("改成三点", now=NOW, previous=previous)
    assert (result.start_slot, result.end_slot) == (8, 9)
    assert result.errors == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("约下周一上午9点到11点，三层", "2026-12-14"),
        ("约后天下午2点到3点，三层", "2026-12-14"),
        ("约12月18日下午2点到3点，三层", "2026-12-18"),
    ],
)
def test_relative_dates(text, expected):
    result = extract_slots(text, now=NOW)
    assert result.reserve_date.isoformat() == expected


def test_past_same_day_time_rejected():
    result = extract_slots("今天9点到10点，三层", now=datetime(2026, 12, 12, 10, 30, tzinfo=timeutil.TZ))
    assert any("已开始或已过去" in error for error in result.errors)
