"""FastAPI 入口：CORS、内部令牌中间件、统一异常与路由。"""

from __future__ import annotations

import hmac
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from app import __version__
from app.api import internal_chat, internal_health, internal_kb
from app.common.errors import BizError, ErrorCode, failure
from app.config import get_settings

logger = logging.getLogger("library_ai")

_HTTP_CODE_MAP = {
    400: ErrorCode.PARAM,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.PARAM,
    410: ErrorCode.PROPOSAL_EXPIRED,
    429: ErrorCode.RATE_LIMITED,
    500: ErrorCode.INTERNAL,
    503: ErrorCode.AI_UNAVAILABLE,
}


def _configure_logging() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


class InternalTokenMiddleware(BaseHTTPMiddleware):
    """/internal/** 必须携带 X-Internal-Token；缺失或错误直接 401。"""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not path.startswith("/internal") or request.method == "OPTIONS":
            return await call_next(request)

        expected = get_settings().internal_token
        provided = request.headers.get("X-Internal-Token") or ""
        if not expected:
            return JSONResponse(
                status_code=401,
                content=failure(ErrorCode.UNAUTHORIZED, "AI 服务未配置内部令牌"),
            )
        if not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
            return JSONResponse(
                status_code=401,
                content=failure(ErrorCode.UNAUTHORIZED, "内部令牌无效"),
            )

        response = await call_next(request)
        trace_id = request.headers.get("X-Trace-Id")
        if trace_id:
            response.headers.setdefault("X-Trace-Id", trace_id)
        return response


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.chroma_path.mkdir(parents=True, exist_ok=True)
    if not settings.knowledge_dir.exists():
        logger.warning("知识库目录不存在: %s", settings.knowledge_dir)
    if len(settings.internal_token) < 16:
        logger.warning("INTERNAL_TOKEN 过短，生产环境请使用至少 32 字节的随机串")
    logger.info("library-ai 启动: %s", settings.public_summary())
    yield
    logger.info("library-ai 停止")


def _validation_message(exc: RequestValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "参数校验失败"
    first = errors[0]
    location = ".".join(str(part) for part in first.get("loc", []) if part not in ("body", "query", "path"))
    message = first.get("msg") or "参数不合法"
    return f"参数校验失败：{location} {message}".strip()


def create_app() -> FastAPI:
    _configure_logging()
    settings = get_settings()

    app = FastAPI(
        title="图书馆智能服务 Agent",
        version=__version__,
        lifespan=lifespan,
    )

    app.add_middleware(InternalTokenMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(internal_chat.router)
    app.include_router(internal_health.router)
    app.include_router(internal_kb.router)

    @app.exception_handler(BizError)
    async def handle_biz_error(_: Request, exc: BizError):
        return JSONResponse(
            status_code=exc.http_status,
            content=failure(exc.code, exc.message, exc.data),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=400,
            content=failure(ErrorCode.PARAM, _validation_message(exc)),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_: Request, exc: StarletteHTTPException):
        code = _HTTP_CODE_MAP.get(exc.status_code, ErrorCode.INTERNAL)
        detail: Any = exc.detail if isinstance(exc.detail, str) else "请求失败"
        return JSONResponse(status_code=exc.status_code, content=failure(code, detail))

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception):
        logger.exception("未处理异常: %s", exc)
        return JSONResponse(
            status_code=500,
            content=failure(ErrorCode.INTERNAL, "服务器内部错误"),
        )

    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        """公开存活探针，不包含任何配置细节。"""
        return {"status": "ok", "service": "library-ai"}

    @app.get("/health", include_in_schema=False)
    async def health():
        """兼容旧版健康检查：README 与运维脚本读取顶层 status/knowledgeChunks。"""
        from app.rag.retriever import load_chunks

        try:
            chunks = len(load_chunks())
        except Exception:  # noqa: BLE001 - 健康检查不应因知识库异常而 500
            chunks = 0
        return {
            "status": "UP",
            "knowledgeChunks": chunks,
            "llmEnabled": settings.llm_configured,
            "retrievalMode": settings.retrieval_mode,
            "service": "library-ai",
        }

    return app


app = create_app()
