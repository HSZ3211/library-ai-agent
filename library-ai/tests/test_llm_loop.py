"""LLM function-calling 主循环测试（用桩替换 LLMClient.chat，不访问外网）。

覆盖：
- 模型发起工具调用 → 执行工具 → 把 tool 结果回填 → 第二轮给出最终回复；
- 工具参数不是合法 JSON 时不崩溃，把错误回填给模型；
- LLM 调用失败（LLMUnavailable）时自动降级为确定性规则模式。
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.agent import loop as loop_module
from app.agent.context import ToolContext
from app.agent.llm_client import LLMClient, LLMUnavailable
from app.api.schemas import ChatRequest
from app.config import get_settings


def _tool_call(call_id: str, name: str, arguments: str):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=arguments))


def _message(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


@pytest.fixture
def llm_settings(monkeypatch):
    settings = replace(
        get_settings(),
        llm_api_key="test-key",
        llm_base_url="http://llm.invalid/v1",
        llm_model="fake-model",
        enable_p1_tools=True,
    )
    monkeypatch.setattr(loop_module, "get_settings", lambda: settings)
    return settings


def test_llm_loop_executes_tool_call_and_returns_final_reply(monkeypatch, llm_settings):
    responses = [
        _message(tool_calls=[_tool_call("call_1", "get_my_status", "{}")]),
        _message(content="你的信用分为 92 分，当前在借 1 本。"),
    ]
    seen = []

    async def fake_chat(self, messages, tools=None):
        seen.append({"messages": list(messages), "tools": tools})
        return responses.pop(0)

    monkeypatch.setattr(LLMClient, "chat", fake_chat)
    ctx = ToolContext(user_id=1, role="STUDENT", trace_id="t_llm_001")
    data = asyncio.run(
        loop_module.run_chat(ctx, ChatRequest(message="我的信用分是多少"), {}, [])
    )

    assert data.degraded is False
    assert data.reply == "你的信用分为 92 分，当前在借 1 本。"
    assert [item.name for item in data.tool_trace] == ["get_my_status"]
    assert data.tool_trace[0].ok is True
    assert len(seen) == 2
    # 第一轮系统提示词应带“小渡”与工具定义，第二轮应带 role=tool 的回填消息
    assert "小渡" in seen[0]["messages"][0]["content"]
    assert "canReserve" in seen[0]["messages"][0]["content"]
    tool_names = {tool["function"]["name"] for tool in seen[0]["tools"]}
    assert {"get_my_status", "propose_reservation", "search_books"} <= tool_names
    assert any(msg.get("role") == "tool" and msg.get("tool_call_id") == "call_1"
               for msg in seen[1]["messages"])


def test_llm_loop_handles_invalid_tool_arguments(monkeypatch, llm_settings):
    responses = [
        _message(tool_calls=[_tool_call("call_bad", "get_my_status", "{not-json")]),
        _message(content="抱歉，我刚才调用工具出错，请稍后再试。"),
    ]

    async def fake_chat(self, messages, tools=None):
        return responses.pop(0)

    monkeypatch.setattr(LLMClient, "chat", fake_chat)
    ctx = ToolContext(user_id=1, role="STUDENT", trace_id="t_llm_002")
    data = asyncio.run(
        loop_module.run_chat(ctx, ChatRequest(message="我的信用分是多少"), {}, [])
    )

    assert data.degraded is False
    assert data.reply == "抱歉，我刚才调用工具出错，请稍后再试。"
    assert len(data.tool_trace) == 1
    assert data.tool_trace[0].name == "get_my_status"
    assert data.tool_trace[0].ok is False
    assert data.proposal is None


def test_booking_final_reply_after_tools_is_not_discarded(monkeypatch, llm_settings):
    """已调用工具后模型给出最终回复，应直接返回，而不是被 BOOKING_NUDGE 强推并耗尽步数。"""
    limited = replace(llm_settings, max_agent_steps=2)
    monkeypatch.setattr(loop_module, "get_settings", lambda: limited)
    responses = [
        _message(tool_calls=[_tool_call("call_rooms", "list_rooms", "{}")]),
        _message(content="请确认预约信息，然后在卡片中确认。"),
    ]

    async def fake_chat(self, messages, tools=None):
        return responses.pop(0)

    monkeypatch.setattr(LLMClient, "chat", fake_chat)
    ctx = ToolContext(user_id=1, role="STUDENT", trace_id="t_llm_004")
    data = asyncio.run(
        loop_module.run_chat(ctx, ChatRequest(message="帮我约明天下午2点到4点，三层"), {}, [])
    )

    assert data.reply == "请确认预约信息，然后在卡片中确认。"
    assert [item.name for item in data.tool_trace] == ["list_rooms"]


def test_proposal_guard_blocks_invalid_time(monkeypatch, llm_settings):
    from datetime import timedelta

    from app.common import timeutil

    tomorrow = (timeutil.today() + timedelta(days=1)).isoformat()
    responses = [
        _message(tool_calls=[_tool_call(
            "call_p1",
            "propose_reservation",
            f'{{"room_id": 2, "date": "{tomorrow}", "start_slot": 14, "end_slot": 14}}',
        )]),
        _message(content="抱歉，图书馆 22:00 后不开放预约，请选择 08:00–22:00 内的整点时段。"),
    ]

    seen = []

    async def fake_chat(self, messages, tools=None):
        seen.append([dict(m) for m in messages])
        return responses.pop(0)

    monkeypatch.setattr(LLMClient, "chat", fake_chat)
    ctx = ToolContext(user_id=1, role="STUDENT", trace_id="t_llm_005")
    data = asyncio.run(
        loop_module.run_chat(ctx, ChatRequest(message="帮我约明天晚上10点到11点，四层"), {}, [])
    )

    assert data.proposal is None
    assert len(data.tool_trace) == 1
    assert data.tool_trace[0].name == "propose_reservation"
    assert data.tool_trace[0].ok is False
    tool_msgs = [m for m in seen[1] if m.get("role") == "tool"]
    assert tool_msgs and "开放时段" in str(tool_msgs[-1].get("content"))


def test_proposal_guard_blocks_slot_mismatch(monkeypatch, llm_settings):
    from datetime import timedelta

    from app.common import timeutil

    tomorrow = (timeutil.today() + timedelta(days=1)).isoformat()
    responses = [
        _message(tool_calls=[_tool_call(
            "call_p2",
            "propose_reservation",
            f'{{"room_id": 2, "date": "{tomorrow}", "start_slot": 8, "end_slot": 9}}',
        )]),
        _message(content="已按 15:00–16:00 重新生成待确认提案，请在卡片中确认。"),
    ]

    seen = []

    async def fake_chat(self, messages, tools=None):
        seen.append([dict(m) for m in messages])
        return responses.pop(0)

    monkeypatch.setattr(LLMClient, "chat", fake_chat)
    ctx = ToolContext(user_id=1, role="STUDENT", trace_id="t_llm_006")
    data = asyncio.run(
        loop_module.run_chat(ctx, ChatRequest(message="帮我订明天下午3点到4点，四层B03座"), {}, [])
    )

    assert data.proposal is None
    assert data.tool_trace[0].ok is False
    tool_msgs = [m for m in seen[1] if m.get("role") == "tool"]
    assert tool_msgs and "end_slot 应为 8" in str(tool_msgs[-1].get("content"))


def test_proposal_guard_can_be_disabled_for_ablation(monkeypatch, llm_settings):
    """护栏消融：关闭 PROPOSAL_GUARD 后，模型擅自改动的时段会被直接提交给后端。"""
    from datetime import timedelta

    from app.common import timeutil

    tomorrow = (timeutil.today() + timedelta(days=1)).isoformat()
    unguarded = replace(llm_settings, proposal_guard_enabled=False)
    monkeypatch.setattr(loop_module, "get_settings", lambda: unguarded)
    responses = [
        _message(tool_calls=[_tool_call(
            "call_g1",
            "propose_reservation",
            f'{{"room_id": 1, "date": "{tomorrow}", "start_slot": 8, "end_slot": 9}}',
        )]),
        _message(content="已生成待确认提案，请在卡片中确认。"),
    ]

    async def fake_chat(self, messages, tools=None):
        return responses.pop(0)

    monkeypatch.setattr(LLMClient, "chat", fake_chat)
    ctx = ToolContext(user_id=1, role="STUDENT", trace_id="t_llm_007")
    data = asyncio.run(
        loop_module.run_chat(ctx, ChatRequest(message="帮我订明天下午3点到4点，三层"), {}, [])
    )

    assert data.tool_trace[0].ok is True
    assert data.proposal is not None
    # 用户要求 15:00–16:00（slot 8–8），模型擅自改成 8–9，护栏关闭时被放行。
    assert (data.proposal.start_slot, data.proposal.end_slot) == (8, 9)


def test_llm_failure_falls_back_to_deterministic_agent(monkeypatch, llm_settings):
    async def failing_chat(self, messages, tools=None):
        raise LLMUnavailable("大模型服务不可用: TimeoutError")

    monkeypatch.setattr(LLMClient, "chat", failing_chat)
    ctx = ToolContext(user_id=1, role="STUDENT", trace_id="t_llm_003")
    data = asyncio.run(
        loop_module.run_chat(ctx, ChatRequest(message="续借有什么限制？"), {}, [])
    )

    assert data.degraded is True
    assert data.degraded_reason and "降级" in data.degraded_reason
    assert data.citations
    assert "[1]" in data.reply
    assert any("续借" in (c.section + c.snippet) for c in data.citations)
