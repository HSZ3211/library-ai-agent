"""知识库内部接口（P1）。

- GET  /internal/agent/knowledge/docs     管理端查看知识分块
- POST /internal/agent/knowledge/rebuild  重建向量索引

未配置 Embedding Key 时重建返回 50300，服务继续以关键词检索模式工作。
Spring Boot 读取的是顶层字段（total/chunks/ok），因此这里不使用 Result 包装。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter

from app.common.errors import BizError, ErrorCode, success
from app.config import get_settings
from app.rag.indexer import IndexUnavailable, rebuild_index
from app.rag.loader import load_documents
from app.rag.splitter import split_documents

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal/agent", tags=["agent"])


@router.get("/knowledge/docs")
async def docs() -> dict[str, Any]:
    settings = get_settings()
    documents = load_documents(settings.knowledge_dir)
    chunks = split_documents(
        documents,
        max_chars=settings.rag_chunk_max_chars,
        overlap=settings.rag_chunk_overlap,
    )
    return {
        "total": len(chunks),
        "chunks": [
            {
                "id": chunk.id,
                "source": chunk.source,
                "section": chunk.section,
                # 前端知识库页面展开行使用 content/length；chars/preview 保留给新调用方。
                "length": len(chunk.text),
                "content": chunk.text,
                "chars": len(chunk.text),
                "preview": chunk.text[:120],
            }
            for chunk in chunks
        ],
    }


@router.post("/knowledge/rebuild")
async def rebuild():
    try:
        stats = await rebuild_index()
    except IndexUnavailable as exc:
        raise BizError(ErrorCode.AI_UNAVAILABLE, str(exc), http_status=503) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("知识库重建失败")
        raise BizError(ErrorCode.INTERNAL, "知识库重建失败") from exc
    result = success(stats)
    # Spring Boot 读取顶层 ok/chunks。
    result.update(
        {
            "ok": True,
            "documents": stats.get("documents", 0),
            "chunks": stats.get("chunks", 0),
        }
    )
    return result
