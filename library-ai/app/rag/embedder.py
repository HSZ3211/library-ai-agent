"""Embedding API 客户端（OpenAI 兼容协议）。

未配置 EMBEDDING_API_KEY 时抛 EmbeddingUnavailable，由检索层降级为关键词检索。
"""

from __future__ import annotations

import logging

from openai import AsyncOpenAI

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmbeddingUnavailable(RuntimeError):
    pass


class Embedder:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def configured(self) -> bool:
        return self.settings.embedding_configured

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.configured:
            raise EmbeddingUnavailable("未配置 EMBEDDING_API_KEY，无法进行向量化")

        client = AsyncOpenAI(
            base_url=self.settings.embedding_base_url,
            api_key=self.settings.embedding_api_key,
            timeout=self.settings.llm_timeout_seconds,
        )
        vectors: list[list[float]] = []
        batch_size = self.settings.embedding_batch_size
        try:
            for start in range(0, len(texts), batch_size):
                batch = texts[start : start + batch_size]
                response = await client.embeddings.create(
                    model=self.settings.embedding_model,
                    input=batch,
                )
                ordered = sorted(response.data, key=lambda item: item.index)
                if len(ordered) != len(batch):
                    raise EmbeddingUnavailable("Embedding 返回数量与输入不一致")
                vectors.extend([list(item.embedding) for item in ordered])
        except EmbeddingUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 - 统一转为可降级异常
            logger.warning("Embedding API 调用失败: %s", exc)
            raise EmbeddingUnavailable(f"Embedding 服务不可用: {type(exc).__name__}") from exc
        finally:
            await client.close()

        return vectors

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed([text])
        if not vectors:
            raise EmbeddingUnavailable("Embedding 返回为空")
        return vectors[0]
