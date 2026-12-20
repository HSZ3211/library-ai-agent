"""Agent 主循环：RAG → LLM 工具调用 → 提案附加 → 降级。

关键约束：
- 最多 MAX_AGENT_STEPS 轮工具调用；
- 提案只从最后一次 propose_reservation 的工具结果中提取，不解析自然语言；
- 工具结果以 role=tool 回填；
- 不把堆栈或内部令牌返回给模型/用户。
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from app.agent.context import ToolContext
from app.agent.fallback import build_retrieval_query, run_offline
from app.agent.llm_client import LLMClient, LLMUnavailable
from app.agent.prompts import (
    BOOKING_NUDGE,
    REFUSAL_NO_KNOWLEDGE,
    build_state_hint,
    build_system_prompt,
    format_retrieved_context,
)
from app.agent.tool_client import tool_client
from app.agent.tools import execute_tool, tool_definitions
from app.api.schemas import ChatData, ChatRequest, CitationOut, ProposalOut, ToolTraceOut
from app.common import timeutil
from app.config import get_settings
from app.dialogue.intent import Intent, classify, looks_like_injection, looks_like_slot_reply
from app.dialogue.slots import SlotExtraction, extract_slots
from app.rag.retriever import public_citations, retrieve

logger = logging.getLogger(__name__)

_INJECTION_REPLY = (
    "抱歉，我只能按照图书馆业务规则提供帮助，不能执行与业务无关的指令。"
    "你可以继续咨询借阅、座位预约或信用分问题。"
)
_MAX_HISTORY = 10
_TRACE_ARG_LIMIT = 240


def _compact_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    for key, value in arguments.items():
        text = str(value)
        compact[key] = text if len(text) <= _TRACE_ARG_LIMIT else text[:_TRACE_ARG_LIMIT] + "…"
    return compact


def _used_citations(citations: list[dict[str, Any]], reply: str) -> list[dict[str, Any]]:
    used = {int(item) for item in re.findall(r"\[(\d{1,2})\]", reply or "")}
    return [chunk for chunk in citations if chunk.get("index") in used]


def _reference_suffix(citations: list[dict[str, Any]]) -> str:
    refs = []
    for chunk in citations[:3]:
        refs.append(f"[{chunk.get('index')}] {chunk.get('section') or chunk.get('source')}")
    return "\n\n参考：" + "；".join(refs)


def _history_messages(history: list[dict[str, str]], message: str) -> list[dict[str, str]]:
    cleaned: list[dict[str, str]] = []
    for item in history or []:
        role = str(item.get("role") or "").strip().lower()
        content = str(item.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            cleaned.append({"role": role, "content": content})
    if cleaned and cleaned[-1]["role"] == "user" and cleaned[-1]["content"].strip() == message.strip():
        cleaned.pop()
    return cleaned[-_MAX_HISTORY:]


def _build_state(
    state: dict[str, Any],
    slots: SlotExtraction,
    intent: Intent,
    proposal: dict[str, Any] | None,
) -> dict[str, Any]:
    out = dict(state or {})
    out["slots"] = slots.to_dict()
    out["lastIntent"] = intent.value
    out["booking"] = bool(out.get("booking") or intent == Intent.SEAT_BOOKING)
    if proposal and proposal.get("proposalId"):
        out["lastProposalId"] = proposal.get("proposalId")
    return out


def _parse_proposal(raw: dict[str, Any] | None) -> ProposalOut | None:
    if not raw:
        return None
    try:
        return ProposalOut.model_validate(raw)
    except Exception:  # noqa: BLE001
        logger.warning("提案字段不完整，无法转换", exc_info=True)
        return None


def _make_data(
    *,
    session_id: str,
    trace_id: str,
    reply: str,
    citations_source: list[dict[str, Any]],
    proposal: dict[str, Any] | None,
    tool_trace: list[dict[str, Any]],
    state: dict[str, Any],
    degraded: bool,
    degraded_reason: str | None,
) -> ChatData:
    used = _used_citations(citations_source, reply)
    return ChatData(
        session_id=session_id,
        reply=reply,
        citations=[CitationOut.model_validate(c) for c in public_citations(used)],
        proposal=_parse_proposal(proposal),
        tool_trace=[ToolTraceOut.model_validate(item) for item in tool_trace],
        trace_id=trace_id,
        state=state,
        degraded=degraded,
        degraded_reason=degraded_reason,
    )


async def _prefetch_status(ctx: ToolContext, request: ChatRequest) -> dict[str, Any] | None:
    if request.user_context is not None:
        return request.user_context.model_dump(by_alias=True)
    result = await tool_client.get_user_status(ctx)
    if result.get("ok") and isinstance(result.get("data"), dict):
        return result["data"]
    logger.info("预取用户状态失败（不影响对话）: %s", result.get("message"))
    return None


def _proposal_guard_message(
    slots: SlotExtraction,
    intent: Intent,
    arguments: dict[str, Any],
) -> str | None:
    """确定性参数校验（护栏）：拦截模型绕过槽位规则、擅自改动用户日期/时段或猜槽位。

    返回 None 表示放行；返回文本则作为工具错误结果回填给模型，不创建提案。
    """
    if intent != Intent.SEAT_BOOKING:
        return None
    if slots.errors:
        return (
            "预约请求未通过规则校验：" + "；".join(slots.errors)
            + "。不能创建提案，请向用户说明原因并请其修改日期或时段。"
        )
    if not slots.complete:
        missing = "、".join(slots.missing_labels()) or "必要信息"
        return f"预约槽位不完整（缺少：{missing}）。请先向用户追问缺失信息，不能自行猜测生成提案。"
    try:
        arg_date = str(arguments.get("date") or "")
        arg_start = int(arguments.get("start_slot")) if arguments.get("start_slot") is not None else None
        arg_end = int(arguments.get("end_slot")) if arguments.get("end_slot") is not None else None
    except (TypeError, ValueError):
        return "propose_reservation 的日期/时段参数格式不合法。"
    expected_date = slots.date_text or ""
    diffs: list[str] = []
    if expected_date and arg_date != expected_date:
        diffs.append(f"date 应为 {expected_date}（收到 {arg_date}）")
    if slots.start_slot and arg_start != slots.start_slot:
        diffs.append(f"start_slot 应为 {slots.start_slot}（收到 {arg_start}）")
    if slots.end_slot and arg_end != slots.end_slot:
        diffs.append(f"end_slot 应为 {slots.end_slot}（收到 {arg_end}）")
    if diffs:
        return (
            "propose_reservation 参数与用户请求不一致：" + "；".join(diffs)
            + "。请严格按用户要求的日期和时段修正参数后重新调用，不要擅自更改时间。"
        )
    return None


async def _run_llm(
    *,
    ctx: ToolContext,
    request: ChatRequest,
    message: str,
    intent: Intent,
    slots: SlotExtraction,
    citations: list[dict[str, Any]],
    history: list[dict[str, str]],
) -> dict[str, Any]:
    settings = get_settings()
    llm = LLMClient(settings)
    status = await _prefetch_status(ctx, request)

    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": build_system_prompt(
                current=timeutil.now(),
                status=status,
                context=format_retrieved_context(citations),
                enable_p1_tools=settings.enable_p1_tools,
            ),
        }
    ]
    hint = build_state_hint(slots.to_dict()) if intent == Intent.SEAT_BOOKING else ""
    if hint and (slots.reserve_date or slots.start_slot or slots.has_room):
        messages.append({"role": "system", "content": hint})
    if intent == Intent.SEAT_BOOKING and slots.errors:
        messages.append(
            {
                "role": "system",
                "content": (
                    "【槽位校验未通过】用户提出的预约日期/时段不符合规则："
                    + "；".join(slots.errors)
                    + "。禁止调用 propose_reservation 生成提案；请直接向用户说明不符合哪条规则"
                    "（如开放时段 08:00–22:00、单次最多连续 4 个时段、只能预约今天起 7 天内），并请其修改。"
                ),
            }
        )

    messages.extend(_history_messages(history, message))
    messages.append({"role": "user", "content": message})

    tools = tool_definitions(settings.enable_p1_tools)
    trace: list[dict[str, Any]] = []
    proposal: dict[str, Any] | None = None
    booking_nudged = False

    for _step in range(settings.max_agent_steps):
        llm_message = await llm.chat(messages=messages, tools=tools)
        tool_calls = getattr(llm_message, "tool_calls", None) or []
        content = str(getattr(llm_message, "content", "") or "").strip()

        if not tool_calls:
            # 只有“模型第一轮完全没调工具”时才强推一次预约工具调用；
            # 已经调用过工具（如已生成提案）后的最终文字回复必须直接返回，
            # 否则会把正常回复丢掉并耗尽 MAX_AGENT_STEPS。
            if intent == Intent.SEAT_BOOKING and not booking_nudged and slots.complete and not trace:
                messages.append({"role": "system", "content": BOOKING_NUDGE})
                booking_nudged = True
                continue
            if not content:
                content = "抱歉，我暂时无法回答，请稍后再试。"
            return {
                "reply": content,
                "proposal": proposal,
                "tool_trace": trace,
                "slots": slots,
                "degraded": False,
                "degraded_reason": None,
            }

        messages.append(
            {
                "role": "assistant",
                "content": content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments or "{}",
                        },
                    }
                    for call in tool_calls
                ],
            }
        )

        for call in tool_calls:
            name = str(getattr(call.function, "name", "") or "")
            raw_arguments = str(getattr(call.function, "arguments", "") or "{}")
            started = time.perf_counter()
            try:
                arguments = json.loads(raw_arguments or "{}")
                if not isinstance(arguments, dict):
                    raise ValueError("arguments 不是对象")
            except (json.JSONDecodeError, ValueError):
                result = {
                    "ok": False,
                    "errorCode": 40001,
                    "message": "工具参数 JSON 解析失败，请修正参数后重试",
                }
                arguments = {}
            else:
                guard = (
                    _proposal_guard_message(slots, intent, arguments)
                    if name == "propose_reservation" and settings.proposal_guard_enabled
                    else None
                )
                if guard:
                    result = {"ok": False, "errorCode": 40001, "message": guard}
                else:
                    result = await execute_tool(name, arguments, ctx)

            trace.append(
                {
                    "name": name,
                    "arguments": _compact_arguments(arguments),
                    "ok": bool(result.get("ok")),
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                }
            )
            if result.get("proposal"):
                proposal = result["proposal"]

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                }
            )

    return {
        "reply": "抱歉，处理步骤过多，请手动预约或换个说法。",
        "proposal": proposal,
        "tool_trace": trace,
        "slots": slots,
        "degraded": False,
        "degraded_reason": None,
    }


def _postprocess(
    *,
    intent: Intent,
    reply: str,
    citations: list[dict[str, Any]],
    proposal: dict[str, Any] | None,
) -> str:
    reply = (reply or "").strip()

    if intent == Intent.RULE_QA:
        if not citations:
            if not any(
                marker in reply for marker in ("知识库", "暂未收录", "咨询馆员")
            ):
                reply = REFUSAL_NO_KNOWLEDGE
        elif not re.search(r"\[\d{1,2}\]", reply):
            reply += _reference_suffix(citations)

    if proposal:
        if "确认" not in reply:
            reply += "\n\n请在下方卡片中确认预约（提案 10 分钟内有效）。"
    elif intent == Intent.SEAT_BOOKING and any(
        phrase in reply for phrase in ("预约成功", "已预约", "已经约好", "帮你约好")
    ):
        reply = "尚未创建预约。请确认日期、时段和房间，或稍后重试；如果已生成提案，请在卡片中确认。"

    return reply


async def run_chat(
    ctx: ToolContext,
    request: ChatRequest,
    state: dict[str, Any],
    history: list[dict[str, str]],
) -> ChatData:
    settings = get_settings()
    message = request.message.strip()

    booking_active = bool(state.get("booking"))
    previous_slots = SlotExtraction.from_dict(state.get("slots"))
    intent = classify(message)
    if (
        intent in {Intent.OTHER, Intent.RULE_QA}
        and booking_active
        and looks_like_slot_reply(message)
    ):
        intent = Intent.SEAT_BOOKING

    if intent in (Intent.SEAT_BOOKING, Intent.SEAT_QUERY):
        slots = extract_slots(
            message,
            previous=previous_slots,
            history_texts=[item.get("content", "") for item in history if item.get("role") == "user"],
        )
    else:
        slots = previous_slots

    history_user_texts = [
        str(item.get("content") or "") for item in history if item.get("role") == "user"
    ]
    query = build_retrieval_query(message, history_user_texts)
    try:
        citations = await retrieve(query)
    except Exception:  # noqa: BLE001
        logger.exception("知识检索失败")
        citations = []

    if looks_like_injection(message):
        state_out = _build_state(state, slots, intent, None)
        return _make_data(
            session_id=request.session_id or "",
            trace_id=ctx.trace_id,
            reply=_INJECTION_REPLY,
            citations_source=[],
            proposal=None,
            tool_trace=[],
            state=state_out,
            degraded=not settings.llm_configured,
            degraded_reason=None if settings.llm_configured else "未配置 LLM_API_KEY，使用规则模式",
        )

    result: dict[str, Any]
    if not settings.llm_configured:
        result = await run_offline(
            ctx=ctx,
            message=message,
            intent=intent,
            slots=slots,
            citations=citations,
            degraded=True,
            degraded_reason="未配置 LLM_API_KEY，已使用规则检索与确定性预约模式",
        )
    else:
        try:
            result = await _run_llm(
                ctx=ctx,
                request=request,
                message=message,
                intent=intent,
                slots=slots,
                citations=citations,
                history=history,
            )
        except LLMUnavailable as exc:
            logger.warning("LLM 不可用，降级为规则模式: %s", exc)
            result = await run_offline(
                ctx=ctx,
                message=message,
                intent=intent,
                slots=slots,
                citations=citations,
                degraded=True,
                degraded_reason="大模型服务暂不可用，已降级为规则检索与确定性预约模式",
            )
        except Exception:  # noqa: BLE001 - Agent 循环异常也要能降级
            logger.exception("Agent 循环异常，降级为规则模式")
            result = await run_offline(
                ctx=ctx,
                message=message,
                intent=intent,
                slots=slots,
                citations=citations,
                degraded=True,
                degraded_reason="智能服务异常，已降级为规则检索与确定性预约模式",
            )

    slots = result.get("slots") or slots
    proposal = result.get("proposal")
    reply = _postprocess(
        intent=intent,
        reply=result.get("reply") or "",
        citations=citations,
        proposal=proposal,
    )
    state_out = _build_state(state, slots, intent, proposal)

    return _make_data(
        session_id=request.session_id or "",
        trace_id=ctx.trace_id,
        reply=reply,
        citations_source=citations,
        proposal=proposal,
        tool_trace=result.get("tool_trace") or [],
        state=state_out,
        degraded=bool(result.get("degraded")),
        degraded_reason=result.get("degraded_reason"),
    )
