"""OpenAI 兼容协议的大模型客户端。

- 复用 AsyncOpenAI 客户端（按 base_url / api_key / timeout 缓存），避免每次调用都重建连接；
- 单次调用失败后重试 1 次，减少偶发网络抖动导致的整体降级。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from openai import AsyncOpenAI

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 2
_RETRY_DELAY_SECONDS = 0.5
_clients: dict[tuple[str, str, float], AsyncOpenAI] = {}


def _get_client(settings: Settings) -> AsyncOpenAI:
    key = (settings.llm_base_url, settings.llm_api_key, float(settings.llm_timeout_seconds))
    client = _clients.get(key)
    if client is None:
        client = AsyncOpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            timeout=settings.llm_timeout_seconds,
            # 关闭 SDK 内置重试，由 LLMClient.chat 统一控制重试次数（共 2 次尝试），
            # 避免 SDK 重试与业务重试叠加导致故障时等待过久。
            max_retries=0,
        )
        _clients[key] = client
    return client


async def close_clients() -> None:
    """释放缓存的客户端（测试或应用关闭时调用）。"""
    clients = list(_clients.values())
    _clients.clear()
    for client in clients:
        try:
            await client.close()
        except Exception:  # noqa: BLE001
            pass


class LLMUnavailable(RuntimeError):
    pass


class LLMClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def configured(self) -> bool:
        return self.settings.llm_configured

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> Any:
        if not self.configured:
            raise LLMUnavailable("未配置 LLM_API_KEY")

        client = _get_client(self.settings)
        kwargs: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": self.settings.llm_temperature,
            "max_tokens": self.settings.llm_max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        last_exc: Exception | None = None
        response: Any = None
        for attempt in range(_MAX_ATTEMPTS):
            try:
                response = await client.chat.completions.create(**kwargs)
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt + 1 < _MAX_ATTEMPTS:
                    logger.warning("LLM 调用失败，%.1fs 后重试: %s", _RETRY_DELAY_SECONDS, exc)
                    await asyncio.sleep(_RETRY_DELAY_SECONDS)
        else:
            logger.warning("LLM 调用失败（已重试 %d 次）: %s", _MAX_ATTEMPTS, last_exc)
            raise LLMUnavailable(f"大模型服务不可用: {type(last_exc).__name__}") from last_exc

        if not response.choices:
            raise LLMUnavailable("大模型返回空结果")
        return response.choices[0].message
