"""统一错误码与 Result 响应。

错误码与开发文档 7.6 保持一致；内部接口统一返回：
{"code": 0, "message": "success", "data": ...}
"""

from __future__ import annotations

from typing import Any


class ErrorCode:
    OK = 0
    PARAM = 40001
    UNAUTHORIZED = 40100
    FORBIDDEN = 40300
    NOT_FOUND = 40400
    COPY_UNAVAILABLE = 40901
    SEAT_CONFLICT = 40902
    LIMIT_EXCEEDED = 40903
    CREDIT_NOT_ENOUGH = 40904
    OVERDUE_OR_FINE = 40905
    STATUS_INVALID = 40906
    PROPOSAL_EXPIRED = 41001
    RATE_LIMITED = 42900
    INTERNAL = 50000
    AI_UNAVAILABLE = 50300


_HTTP_STATUS = {
    ErrorCode.PARAM: 400,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.COPY_UNAVAILABLE: 409,
    ErrorCode.SEAT_CONFLICT: 409,
    ErrorCode.LIMIT_EXCEEDED: 409,
    ErrorCode.CREDIT_NOT_ENOUGH: 409,
    ErrorCode.OVERDUE_OR_FINE: 409,
    ErrorCode.STATUS_INVALID: 409,
    ErrorCode.PROPOSAL_EXPIRED: 410,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.INTERNAL: 500,
    ErrorCode.AI_UNAVAILABLE: 503,
}

_CODE_MESSAGES = {
    ErrorCode.PARAM: "参数校验失败",
    ErrorCode.UNAUTHORIZED: "未授权",
    ErrorCode.FORBIDDEN: "无权限",
    ErrorCode.NOT_FOUND: "资源不存在",
    ErrorCode.SEAT_CONFLICT: "该座位在所选时段已被预约",
    ErrorCode.LIMIT_EXCEEDED: "超过预约/借阅限额",
    ErrorCode.CREDIT_NOT_ENOUGH: "信用分不足",
    ErrorCode.OVERDUE_OR_FINE: "存在逾期未还或未缴罚金",
    ErrorCode.STATUS_INVALID: "当前状态不允许该操作",
    ErrorCode.PROPOSAL_EXPIRED: "提案已过期",
    ErrorCode.RATE_LIMITED: "对话过于频繁，请稍后再试",
    ErrorCode.INTERNAL: "服务器内部错误",
    ErrorCode.AI_UNAVAILABLE: "AI 服务暂不可用",
}


class BizError(Exception):
    """可预期的业务异常，由全局异常处理器转成 Result。"""

    def __init__(
        self,
        code: int,
        message: str | None = None,
        *,
        http_status: int | None = None,
        data: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.code = code
        self.message = message or _CODE_MESSAGES.get(code, "请求失败")
        self.http_status = http_status or _HTTP_STATUS.get(code, 500)
        self.data = data
        self.headers = headers or {}
        super().__init__(self.message)


def success(data: Any = None) -> dict[str, Any]:
    return {"code": ErrorCode.OK, "message": "success", "data": data}


def failure(code: int, message: str | None = None, data: Any = None) -> dict[str, Any]:
    return {
        "code": code,
        "message": message or _CODE_MESSAGES.get(code, "请求失败"),
        "data": data,
    }
