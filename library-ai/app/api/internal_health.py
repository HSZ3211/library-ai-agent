"""GET /internal/agent/health"""

from __future__ import annotations

from fastapi import APIRouter

from app import __version__
from app.common import timeutil
from app.common.errors import success
from app.config import get_settings
from app.rag.indexer import index_status

router = APIRouter(prefix="/internal/agent", tags=["agent"])


@router.get("/health")
async def health():
    settings = get_settings()
    status = index_status(settings)
    vector_ready = bool(status.get("vectorAvailable") and status.get("vectorChunks"))
    mode = settings.retrieval_mode
    if mode != "keyword" and not vector_ready:
        mode = "keyword"
    return success(
        {
            "status": "ok",
            "version": __version__,
            "time": timeutil.format_datetime(timeutil.now()),
            "llmConfigured": settings.llm_configured,
            "embeddingConfigured": settings.embedding_configured,
            "mockBackend": settings.use_mock_backend,
            "enableP1Tools": settings.enable_p1_tools,
            "proposalGuard": settings.proposal_guard_enabled,
            "retrievalMode": mode,
            "ragMode": settings.rag_mode,
            "knowledgeDocuments": status.get("documents", 0),
            "knowledgeChunks": status.get("chunks", 0),
            "vectorChunks": status.get("vectorChunks", 0),
        }
    )
