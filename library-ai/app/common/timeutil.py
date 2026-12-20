"""Asia/Shanghai 时间与 14 个预约时段的统一换算。

时段约定（与开发文档一致）：
1=08:00-09:00，2=09:00-10:00，……，14=21:00-22:00。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
SLOT_COUNT = 14
SLOT_START_HOUR = 8
SLOT_END_HOUR = 22


def now() -> datetime:
    return datetime.now(TZ)


def today() -> date:
    return now().date()


def slot_start_hour(slot: int) -> int:
    return SLOT_START_HOUR + slot - 1


def slot_end_hour(slot: int) -> int:
    """时段结束的整点（不含）。"""
    return slot_start_hour(slot) + 1


def slot_label(slot: int) -> str:
    return f"{slot_start_hour(slot):02d}:00-{slot_end_hour(slot):02d}:00"


SLOT_LABELS: dict[int, str] = {i: slot_label(i) for i in range(1, SLOT_COUNT + 1)}


def slot_range_label(start_slot: int, end_slot: int) -> str:
    return f"{slot_start_hour(start_slot):02d}:00-{slot_end_hour(end_slot):02d}:00"


def max_reserve_date(base: date | None = None) -> date:
    return (base or today()) + timedelta(days=6)


def format_datetime(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")


def format_date(value: date) -> str:
    return value.isoformat()


def weekday_cn(value: date) -> str:
    return "周" + "一二三四五六日"[value.weekday()]


def now_text() -> str:
    current = now()
    return f"{current.strftime('%Y-%m-%d %H:%M:%S')}（{weekday_cn(current.date())}）"


def parse_date(value: str) -> date:
    return date.fromisoformat(value)


def date_range_text(base: date | None = None) -> str:
    start = base or today()
    return f"{start.isoformat()} 至 {max_reserve_date(start).isoformat()}"
