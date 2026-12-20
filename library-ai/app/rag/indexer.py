"""Chroma 向量索引写入与重建。"""

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings, get_settings
from app.rag.embedder import Embedder, EmbeddingUnavailable
from app.rag.loader import load_documents
from app.rag.splitter import Chunk, split_documents

logger = logging.getLogger(__name__)

_client_cache: dict[str, Any] = {}


class IndexUnavailable(RuntimeError):
    pass


def _get_client(settings: Settings) -> Any:
    key = str(settings.chroma_path)
    if key in _client_cache:
        return _client_cache[key]
    try:
        import chromadb
        from chromadb.config import Settings as ChromaSettings
    except Exception as exc:  # noqa: BLE001
        raise IndexUnavailable("Chroma 未安装或无法加载") from exc

    settings.chroma_path.mkdir(parents=True, exist_ok=True)
    try:
        client = chromadb.PersistentClient(
            path=key,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    except TypeError:
        client = chromadb.PersistentClient(path=key)
    _client_cache[key] = client
    return client


def reset_client_cache() -> None:
    _client_cache.clear()


def get_collection(settings: Settings | None = None) -> Any:
    settings = settings or get_settings()
    client = _get_client(settings)
    try:
        return client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
        )
    except Exception as exc:  # noqa: BLE001
        raise IndexUnavailable("无法打开 Chroma 集合") from exc


def vector_available(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if not settings.embedding_configured:
        return False
    try:
        _get_client(settings)
        return True
    except IndexUnavailable:
        return False


def collection_count(settings: Settings | None = None) -> int:
    try:
        collection = get_collection(settings)
        return int(collection.count())
    except Exception:  # noqa: BLE001
        return 0


async def rebuild_index(settings: Settings | None = None) -> dict[str, Any]:
    """全量重建：按 source 删除旧 chunk 后写入新 chunk。"""
    settings = settings or get_settings()
    if not settings.embedding_configured:
        raise IndexUnavailable(
            "未配置 EMBEDDING_API_KEY，无法重建向量索引；当前检索会降级为关键词模式"
        )

    docs = load_documents(settings.knowledge_dir)
    if not docs:
        raise IndexUnavailable(f"知识库目录为空：{settings.knowledge_dir}")

    chunks: list[Chunk] = split_documents(
        docs,
        max_chars=settings.rag_chunk_max_chars,
        overlap=settings.rag_chunk_overlap,
    )
    if not chunks:
        raise IndexUnavailable("知识文档切分后为空")

    try:
        vectors = await Embedder(settings).embed([c.text for c in chunks])
    except EmbeddingUnavailable as exc:
        raise IndexUnavailable(str(exc)) from exc

    collection = get_collection(settings)

    # 先删除所有已知 source 的旧数据，再删除已经下线的文档 source。
    existing_sources: set[str] = set()
    try:
        existing = collection.get(include=["metadatas"])
        for meta in existing.get("metadatas") or []:
            if meta and meta.get("source"):
                existing_sources.add(str(meta["source"]))
    except Exception:  # noqa: BLE001
        logger.debug("读取已有 chunk 元数据失败，忽略", exc_info=True)

    new_sources = {c.source for c in chunks}
    for source in existing_sources | new_sources:
        try:
            collection.delete(where={"source": source})
        except Exception:  # noqa: BLE001
            logger.warning("删除旧索引失败: source=%s", source)

    batch_size = 64
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        collection.add(
            ids=[c.id for c in batch],
            documents=[c.text for c in batch],
            embeddings=vectors[start : start + len(batch)],
            metadatas=[
                {
                    "source": c.source,
                    "section": c.section,
                    "chunk_index": c.index,
                    "version": c.version,
                }
                for c in batch
            ],
        )

    count = int(collection.count())
    logger.info("知识库重建完成：docs=%s chunks=%s", len(docs), count)
    return {
        "documents": len(docs),
        "chunks": count,
        "collection": settings.chroma_collection,
        "embeddingModel": settings.embedding_model,
    }


def index_status(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    docs = load_documents(settings.knowledge_dir)
    chunks = split_documents(
        docs,
        max_chars=settings.rag_chunk_max_chars,
        overlap=settings.rag_chunk_overlap,
    )
    return {
        "documents": len(docs),
        "chunks": len(chunks),
        "vectorChunks": collection_count(settings),
        "vectorAvailable": vector_available(settings),
    }
