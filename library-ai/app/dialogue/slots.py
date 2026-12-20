"""预约槽位抽取与多轮合并。

支持：
- 日期：今天/明天/后天/大后天、周X/下周X、M月D日、YYYY-MM-DD、N天后；
- 时段：上午/下午/晚上 + X点、14:00-16:00、两点到四点；
- 房间：“三层”“3楼”“A201”；
- 座位：“A05”“5号座”；
- 多轮补槽与“改成三点”这类局部修改。

服务端解析只用于理解与追问；最终校验仍由 Spring Boot 完成。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from app.common import timeutil

_CN_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_CN_NUM = "0-9一二三四五六七八九十两"

_CN_NUM_CHARS = "一二三四五六七八九十两"

_ISO_DATE_RE = re.compile(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})\s*日?")
_NUM_MD_RE = re.compile(rf"(\d{{1,2}})\s*月\s*(\d{{1,2}})\s*[日号]?")
_CN_MD_RE = re.compile(rf"([{_CN_NUM_CHARS}]{{1,3}})\s*月\s*([{_CN_NUM_CHARS}]{{1,3}})\s*[日号]?")
_WEEKDAY_RE = re.compile(r"(下)?\s*(?:周|星期|礼拜)\s*([一二三四五六日天])")
_DAYS_LATER_RE = re.compile(r"(\d{1,3})\s*天(?:后|以后)")

_PERIOD = r"(?:上午|早上|早晨|中午|下午|傍晚|晚上|夜里|凌晨)"
_HOUR = rf"(?:\d{{1,2}}|[{_CN_NUM_CHARS}]{{1,3}})"
_COLON_RANGE_RE = re.compile(
    r"(\d{1,2})\s*[:：]\s*(\d{2})\s*(?:-|—|~|～|到|至)\s*(\d{1,2})\s*[:：]\s*(\d{2})"
)
_POINT_RANGE_RE = re.compile(
    rf"(?P<p1>{_PERIOD})?\s*(?P<h1>{_HOUR})\s*点\s*(?P<m1>半)?\s*"
    r"(?:-|—|~|～|到|至)\s*"
    rf"(?P<p2>{_PERIOD})?\s*(?P<h2>{_HOUR})\s*点\s*(?P<m2>半)?"
)
_LEADING_END_RE = re.compile(
    rf"^(?:到|至|-|—|~|～)\s*(?P<p>{_PERIOD})?\s*(?P<h>{_HOUR})\s*点\s*(?P<m>半)?$"
)
_COLON_SINGLE_RE = re.compile(r"(\d{1,2})\s*[:：]\s*(\d{2})")
_POINT_SINGLE_RE = re.compile(rf"(?P<p>{_PERIOD})?\s*(?P<h>{_HOUR})\s*点\s*(?P<m>半)?")
_POINT_MINUTES_RE = re.compile(r"点\s*\d{1,2}\s*分")

_FLOOR_RE = re.compile(rf"([{_CN_NUM}]{{1,3}})\s*(?:层|楼)")
_ROOM_CODE_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]\d{3})(?![0-9])")
_SEAT_CODE_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]\d{2})(?![0-9])")
_SEAT_CN_RE = re.compile(r"(\d{1,3})\s*号座")

_MODIFY_RE = re.compile(r"(改|换|调整|变成|提前|延后|推迟)")


def cn_to_int(value: str) -> int | None:
    value = (value or "").strip()
    if not value:
        return None
    if value.isdigit():
        return int(value)
    if "十" in value:
        left, _, right = value.partition("十")
        if left and left not in _CN_DIGITS:
            return None
        if right and right not in _CN_DIGITS:
            return None
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(value) == 1:
        return _CN_DIGITS.get(value)
    return None


def parse_floor(hint: str | None) -> int | None:
    if not hint:
        return None
    match = _FLOOR_RE.search(hint)
    return cn_to_int(match.group(1)) if match else None


def _normalize(text: str) -> str:
    return (
        (text or "")
        .replace("：", ":")
        .replace("—", "-")
        .replace("～", "-")
        .replace("~", "-")
        .strip()
    )


@dataclass
class SlotExtraction:
    reserve_date: date | None = None
    start_slot: int | None = None
    end_slot: int | None = None
    room_id: int | None = None
    room_name: str | None = None
    room_hint: str | None = None
    seat_id: int | None = None
    seat_no: str | None = None
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def date_text(self) -> str | None:
        return self.reserve_date.isoformat() if self.reserve_date else None

    @property
    def has_room(self) -> bool:
        return bool(self.room_id or self.room_name or self.room_hint)

    @property
    def complete(self) -> bool:
        return bool(
            self.reserve_date
            and self.start_slot
            and self.end_slot
            and self.has_room
            and not self.errors
        )

    def missing_labels(self) -> list[str]:
        missing: list[str] = []
        if not self.reserve_date:
            missing.append(f"日期（今天起 7 天内）")
        if not self.start_slot and not self.end_slot:
            missing.append("时间段（例如 14:00–16:00）")
        elif not self.start_slot:
            missing.append("开始时间")
        elif not self.end_slot:
            missing.append("结束时间")
        if not self.has_room:
            missing.append("房间（例如三层）")
        return missing

    def to_dict(self) -> dict:
        return {
            "date": self.date_text,
            "startSlot": self.start_slot,
            "endSlot": self.end_slot,
            "roomId": self.room_id,
            "roomName": self.room_name,
            "roomHint": self.room_hint,
            "seatId": self.seat_id,
            "seatNo": self.seat_no,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "SlotExtraction":
        if not data:
            return cls()
        raw_date = data.get("date") or data.get("reserveDate") or data.get("reserve_date")
        reserve = None
        if raw_date:
            try:
                reserve = timeutil.parse_date(str(raw_date))
            except ValueError:
                reserve = None
        return cls(
            reserve_date=reserve,
            start_slot=_safe_int(data.get("startSlot", data.get("start_slot"))),
            end_slot=_safe_int(data.get("endSlot", data.get("end_slot"))),
            room_id=_safe_int(data.get("roomId", data.get("room_id"))),
            room_name=data.get("roomName") or data.get("room_name"),
            room_hint=data.get("roomHint") or data.get("room_hint"),
            seat_id=_safe_int(data.get("seatId", data.get("seat_id"))),
            seat_no=data.get("seatNo") or data.get("seat_no"),
        )


def _safe_int(value) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _month_day_date(month: int, day: int, today: date) -> date | None:
    try:
        candidate = date(today.year, month, day)
    except ValueError:
        return None
    # 跨年：例如 12 月 30 日说“1月2日”，应理解为下一年。
    if candidate < today - timedelta(days=30):
        try:
            candidate = date(today.year + 1, month, day)
        except ValueError:
            return None
    return candidate


def _parse_date(text: str, today: date) -> tuple[date | None, str | None]:
    """返回 (date, error)。error 只表示日期本身非法或越界。"""
    candidate: date | None = None

    match = _ISO_DATE_RE.search(text)
    if match:
        try:
            candidate = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None, "日期不合法，请使用 YYYY-MM-DD 格式"

    if candidate is None:
        match = _NUM_MD_RE.search(text)
        if match:
            candidate = _month_day_date(int(match.group(1)), int(match.group(2)), today)
            if candidate is None:
                return None, "日期不合法，请换一个日期"

    if candidate is None:
        match = _CN_MD_RE.search(text)
        if match:
            month = cn_to_int(match.group(1))
            day = cn_to_int(match.group(2))
            if month and day:
                candidate = _month_day_date(month, day, today)
                if candidate is None:
                    return None, "日期不合法，请换一个日期"

    if candidate is None:
        if "大后天" in text:
            candidate = today + timedelta(days=3)
        elif "后天" in text:
            candidate = today + timedelta(days=2)
        elif "明天" in text or "明日" in text:
            candidate = today + timedelta(days=1)
        elif "今天" in text or "今日" in text:
            candidate = today

    if candidate is None:
        match = _WEEKDAY_RE.search(text)
        if match:
            target = "一二三四五六日".index(match.group(2).replace("天", "日"))
            if match.group(1):
                # “下周一”指下一个自然周的周一
                next_monday = today + timedelta(days=7 - today.weekday())
                candidate = next_monday + timedelta(days=target)
            else:
                candidate = today + timedelta(days=(target - today.weekday()) % 7)

    if candidate is None:
        match = _DAYS_LATER_RE.search(text)
        if match:
            candidate = today + timedelta(days=int(match.group(1)))

    if candidate is None:
        return None, None

    if candidate < today or candidate > timeutil.max_reserve_date(today):
        return (
            candidate,
            f"只能预约今天起 7 天内（{timeutil.date_range_text(today)}）的座位",
        )
    return candidate, None


def _to_24h(hour: int, period: str | None) -> int:
    if period in {"下午", "傍晚", "晚上", "夜里"}:
        if hour < 12:
            hour += 12
    elif period == "中午":
        if hour < 11:
            hour += 12
    return hour


def _hour_to_slot(hour: int, is_end: bool) -> int | None:
    if is_end:
        value = hour - 8
    else:
        value = hour - 7
    return value if 1 <= value <= 14 else None


def _time_range_result(
    start_hour: int,
    start_minute: int,
    start_period: str | None,
    end_hour: int,
    end_minute: int,
    end_period: str | None,
) -> dict:
    if start_minute or end_minute:
        return {"error": "仅支持整点时段（例如 14:00–16:00）"}

    # 缺省的一侧沿用另一侧的上午/下午。
    if not start_period and end_period:
        start_period = end_period
    if not end_period and start_period:
        end_period = start_period

    if start_period is None and (start_hour <= 7 or end_hour <= 7):
        return {"error": "请说明是上午还是下午（例如“下午2点到4点”）"}

    start_hour = _to_24h(start_hour, start_period)
    end_hour = _to_24h(end_hour, end_period)

    if not (8 <= start_hour <= 21) or not (9 <= end_hour <= 22):
        return {"error": "开放时段为 08:00–22:00，请选择整点时段"}
    if end_hour <= start_hour:
        return {"error": "结束时间必须晚于开始时间"}

    start_slot = _hour_to_slot(start_hour, False)
    end_slot = _hour_to_slot(end_hour, True)
    if start_slot is None or end_slot is None:
        return {"error": "时段超出开放范围（08:00–22:00）"}
    if end_slot < start_slot:
        return {"error": "时段范围不合法"}
    if end_slot - start_slot + 1 > 4:
        return {"error": "单次预约最多连续 4 个时段（4 小时）"}
    return {"start_slot": start_slot, "end_slot": end_slot}


def _parse_time(
    text: str,
    previous: SlotExtraction,
) -> tuple[dict, bool, bool]:
    """返回 (结果, 是否命中, 是否只给了开始时间)。"""
    text = _normalize(text)

    if _POINT_MINUTES_RE.search(text):
        return {"error": "仅支持整点时段（例如 14:00–16:00）"}, True, False

    # “第5到第8个时段” / “第1-2段”
    match = re.search(
        r"第?\s*(\d{1,2})\s*(?:到|至|-|~|—)\s*第?\s*(\d{1,2})\s*(?:个)?\s*(?:时段|段)",
        text,
    )
    if match:
        start, end = int(match.group(1)), int(match.group(2))
        if not (1 <= start <= 14 and 1 <= end <= 14):
            return {"error": "时段必须在 1–14 之间"}, True, False
        if end <= start:
            return {"error": "结束时间必须晚于开始时间"}, True, False
        if end - start + 1 > 4:
            return {"error": "单次预约最多连续 4 个时段（4 小时）"}, True, False
        return {"start_slot": start, "end_slot": end}, True, False

    match = _COLON_RANGE_RE.search(text)
    if match:
        result = _time_range_result(
            int(match.group(1)),
            int(match.group(2)),
            None,
            int(match.group(3)),
            int(match.group(4)),
            None,
        )
        return result, True, False

    match = _POINT_RANGE_RE.search(text)
    if match:
        start_hour = cn_to_int(match.group("h1"))
        end_hour = cn_to_int(match.group("h2"))
        if start_hour is None or end_hour is None:
            return {"error": "时间格式无法识别，请使用“14:00–16:00”"}, True, False
        result = _time_range_result(
            start_hour,
            30 if match.group("m1") else 0,
            match.group("p1"),
            end_hour,
            30 if match.group("m2") else 0,
            match.group("p2"),
        )
        return result, True, False

    # “到4点”作为结束时间
    match = _LEADING_END_RE.match(text)
    if match:
        hour = cn_to_int(match.group("h"))
        if hour is None:
            return {"error": "时间格式无法识别"}, True, False
        if match.group("m"):
            return {"error": "仅支持整点时段"}, True, False
        if not previous.start_slot:
            return {"error": "请先说明开始时间"}, True, False
        hour = _to_24h(hour, match.group("p"))
        end_slot = _hour_to_slot(hour, True)
        if end_slot is None or end_slot < previous.start_slot:
            return {"error": "结束时间不合法"}, True, False
        if end_slot - previous.start_slot + 1 > 4:
            return {"error": "单次预约最多连续 4 个时段（4 小时）"}, True, False
        return {"start_slot": previous.start_slot, "end_slot": end_slot}, True, False

    match = _COLON_SINGLE_RE.search(text)
    if match:
        if int(match.group(2)) != 0:
            return {"error": "仅支持整点时段（例如 14:00–16:00）"}, True, False
        hour = int(match.group(1))
        return _single_start(hour, None, previous, text)

    match = _POINT_SINGLE_RE.search(text)
    if match:
        hour = cn_to_int(match.group("h"))
        if hour is None:
            return {"error": "时间格式无法识别"}, True, False
        if match.group("m"):
            return {"error": "仅支持整点时段"}, True, False
        return _single_start(hour, match.group("p"), previous, text)

    return {}, False, False


def _single_start(
    hour: int,
    period: str | None,
    previous: SlotExtraction,
    text: str,
) -> tuple[dict, bool, bool]:
    if period is None and hour <= 7:
        # “改成三点”这类追问沿用上一轮的上午/下午。
        if previous.start_slot:
            period = "下午" if timeutil.slot_start_hour(previous.start_slot) >= 12 else "上午"
        else:
            return {"error": "请说明是上午还是下午（例如“下午2点到4点”）"}, True, True
    hour = _to_24h(hour, period)
    start_slot = _hour_to_slot(hour, False)
    if start_slot is None:
        return {"error": "开放时段为 08:00–22:00，请选择整点时段"}, True, True

    # “改成三点”：保留原时长。
    if previous.start_slot and previous.end_slot and _MODIFY_RE.search(text):
        duration = previous.end_slot - previous.start_slot + 1
        end_slot = start_slot + duration - 1
        if end_slot > 14:
            return {"error": "修改后的时段超出 22:00，请换一个开始时间"}, True, False
        return {"start_slot": start_slot, "end_slot": end_slot}, True, False

    # 先说了开始时间，再补充一个更晚的时间，作为结束时间。
    if previous.start_slot and not previous.end_slot and start_slot > previous.start_slot:
        if start_slot - previous.start_slot > 4:
            return {"error": "单次预约最多连续 4 个时段（4 小时）"}, True, False
        return {"start_slot": previous.start_slot, "end_slot": start_slot}, True, False

    return {"start_slot": start_slot}, True, True


def extract_slots(
    message: str,
    *,
    now: datetime | None = None,
    previous: SlotExtraction | dict | None = None,
    history_texts: list[str] | None = None,
) -> SlotExtraction:
    current = now or timeutil.now()
    today = current.date()
    text = _normalize(message)

    if isinstance(previous, dict):
        prev = SlotExtraction.from_dict(previous)
    else:
        prev = previous or SlotExtraction()

    result = SlotExtraction(
        reserve_date=prev.reserve_date,
        start_slot=prev.start_slot,
        end_slot=prev.end_slot,
        room_id=prev.room_id,
        room_name=prev.room_name,
        room_hint=prev.room_hint,
        seat_id=prev.seat_id,
        seat_no=prev.seat_no,
    )

    parsed_date, date_error = _parse_date(text, today)
    if parsed_date:
        result.reserve_date = parsed_date
    if date_error:
        result.errors.append(date_error)

    time_result, time_found, start_only = _parse_time(text, result)
    if time_result.get("error"):
        result.errors.append(str(time_result["error"]))
    elif time_found:
        if "start_slot" in time_result:
            # 如果本轮只给了开始时间且之前已有结束时间，保留原结束时间。
            new_start = int(time_result["start_slot"])
            if (
                start_only
                and "end_slot" not in time_result
                and result.end_slot
                and result.end_slot > new_start
                and not _MODIFY_RE.search(text)
            ):
                result.start_slot = new_start
            else:
                result.start_slot = new_start
                if "end_slot" in time_result:
                    result.end_slot = int(time_result["end_slot"])
                elif not start_only:
                    result.end_slot = None
                elif result.end_slot is not None and result.end_slot <= new_start:
                    result.end_slot = None

    # 房间
    room_hint = None
    match = _ROOM_CODE_RE.search(text)
    if match:
        room_hint = match.group(1).upper()
    if not room_hint:
        match = _FLOOR_RE.search(text)
        if match:
            room_hint = match.group(0).strip()
    if room_hint:
        if room_hint != result.room_hint:
            result.room_id = None
            result.room_name = None
        result.room_hint = room_hint

    # 座位
    match = _SEAT_CODE_RE.search(text)
    if match:
        result.seat_no = match.group(1).upper()
        result.seat_id = None
    else:
        match = _SEAT_CN_RE.search(text)
        if match:
            result.seat_no = f"{match.group(1)}号"
            result.seat_id = None

    if re.search(r"(靠窗|靠门|靠墙|安静|有电源|插座)", text):
        result.notes.append("当前数据模型没有靠窗/靠门/电源等属性，无法按这些条件筛选。")

    # 完整性 / 边界校验
    if result.reserve_date:
        if result.reserve_date < today or result.reserve_date > timeutil.max_reserve_date(today):
            if not any("7 天" in e for e in result.errors):
                result.errors.append(
                    f"只能预约今天起 7 天内（{timeutil.date_range_text(today)}）的座位"
                )
    if result.start_slot and result.end_slot:
        if not (1 <= result.start_slot <= result.end_slot <= 14):
            result.errors.append("时段必须在 1–14 之间，且开始不晚于结束")
        elif result.end_slot - result.start_slot + 1 > 4:
            result.errors.append("单次预约最多连续 4 个时段（4 小时）")
        elif result.reserve_date == today:
            start_dt = datetime.combine(
                today,
                time(timeutil.slot_start_hour(result.start_slot)),
                tzinfo=timeutil.TZ,
            )
            if start_dt <= current:
                result.errors.append("所选时段已开始或已过去，请选择更晚的时间")

    return result


def missing_question(result: SlotExtraction) -> str:
    if result.errors:
        return "\n".join(result.errors)
    missing = result.missing_labels()
    if not missing:
        return ""
    if len(missing) == 3 and not result.reserve_date:
        return "好的，请告诉我预约的日期（今天起 7 天内）、时间段（例如 14:00–16:00）和房间（例如三层）。"
    prefix = f"已记录：{result.reserve_date.isoformat()}，" if result.reserve_date else ""
    return f"{prefix}还需要补充：{'、'.join(missing)}。"
