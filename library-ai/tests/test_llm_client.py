"""LLMClient 重试与异常转换测试（不访问外网）。"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.agent import llm_client
from app.agent.llm_client import LLMClient, LLMUnavailable
from app.config import get_settings


class _FakeCompletions:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError("transient network error")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))]
        )


class _FakeClient:
    def __init__(self, failures: int) -> None:
        self.completions = _FakeCompletions(failures)
        self.chat = SimpleNamespace(completions=self.completions)


def _settings():
    return replace(
        get_settings(),
        llm_api_key="test-key",
        llm_base_url="http://llm.invalid/v1",
        llm_model="fake-model",
    )


def test_llm_client_retries_once_then_succeeds(monkeypatch):
    fake = _FakeClient(failures=1)
    monkeypatch.setattr(llm_client, "_get_client", lambda settings: fake)
    monkeypatch.setattr(llm_client, "_RETRY_DELAY_SECONDS", 0)

    message = asyncio.run(LLMClient(_settings()).chat([{"role": "user", "content": "hi"}]))

    assert message.content == "ok"
    assert fake.completions.calls == 2


def test_llm_client_raises_unavailable_after_retry(monkeypatch):
    fake = _FakeClient(failures=5)
    monkeypatch.setattr(llm_client, "_get_client", lambda settings: fake)
    monkeypatch.setattr(llm_client, "_RETRY_DELAY_SECONDS", 0)

    with pytest.raises(LLMUnavailable):
        asyncio.run(LLMClient(_settings()).chat([{"role": "user", "content": "hi"}]))
    assert fake.completions.calls == 2
