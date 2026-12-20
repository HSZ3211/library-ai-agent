"""AI 服务配置。

所有密钥只从环境变量 / .env 读取，不写入仓库。
未配置 LLM_API_KEY 时，服务自动进入“规则检索 + 确定性预约”降级模式，
用于本地开发和演示；配置后自动切换为大模型 + 工具调用模式。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT_DIR / ".env"

# 测试里通常会先设置环境变量，override=False 保证外部环境优先。
load_dotenv(ENV_FILE, override=False)


def _str(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return default if value is None else value.strip()


def _int(name: str, default: int) -> int:
    try:
        return int(_str(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(_str(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _path(name: str, default: str) -> Path:
    raw = Path(_str(name, default))
    return raw if raw.is_absolute() else (ROOT_DIR / raw).resolve()


@dataclass
class Settings:
    # 运行环境
    app_env: str
    log_level: str
    cors_origins: tuple[str, ...]

    # LLM
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_timeout_seconds: float
    llm_max_tokens: int
    llm_temperature: float

    # Embedding
    embedding_base_url: str
    embedding_api_key: str
    embedding_model: str
    embedding_batch_size: int

    # 服务间鉴权与回调
    internal_token: str
    spring_boot_base_url: str
    internal_timeout_seconds: float

    # RAG
    rag_mode: str
    rag_top_k: int
    rag_score_threshold: float
    rag_chunk_max_chars: int
    rag_chunk_overlap: int
    rag_keyword_min_score: float
    chroma_path: Path
    chroma_collection: str
    knowledge_dir: Path

    # Agent
    max_agent_steps: int
    rate_limit_per_hour: int
    enable_p1_tools: bool
    proposal_guard_enabled: bool
    use_mock_backend: bool

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_base_url and self.llm_model)

    @property
    def embedding_configured(self) -> bool:
        return bool(self.embedding_api_key and self.embedding_base_url and self.embedding_model)

    @property
    def retrieval_mode(self) -> str:
        """按配置推断的检索模式（未检查向量索引是否就绪）。"""
        mode = self.rag_mode if self.rag_mode in {"auto", "keyword", "vector", "hybrid"} else "auto"
        if mode == "keyword":
            return "keyword"
        if mode == "auto":
            return "vector" if self.embedding_configured else "keyword"
        return mode if self.embedding_configured else "keyword"

    def public_summary(self) -> dict:
        """启动日志/健康检查可用，绝不包含密钥。"""
        return {
            "env": self.app_env,
            "llmConfigured": self.llm_configured,
            "llmModel": self.llm_model if self.llm_configured else "",
            "embeddingConfigured": self.embedding_configured,
            "embeddingModel": self.embedding_model if self.embedding_configured else "",
            "ragMode": self.rag_mode,
            "retrievalMode": self.retrieval_mode,
            "mockBackend": self.use_mock_backend,
            "enableP1Tools": self.enable_p1_tools,
            "proposalGuard": self.proposal_guard_enabled,
            "knowledgeDir": str(self.knowledge_dir),
            "chromaPath": str(self.chroma_path),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    cors = tuple(x for x in (_str("CORS_ORIGINS", "http://localhost:5173").split(",")) if x.strip())
    return Settings(
        app_env=_str("APP_ENV", "dev"),
        log_level=_str("LOG_LEVEL", "INFO").upper(),
        cors_origins=cors,
        llm_base_url=_str("LLM_BASE_URL", "https://api.deepseek.com/v1"),
        llm_api_key=_str("LLM_API_KEY", ""),
        llm_model=_str("LLM_MODEL", "deepseek-chat"),
        llm_timeout_seconds=_float("LLM_TIMEOUT_SECONDS", 30.0),
        llm_max_tokens=_int("LLM_MAX_TOKENS", 800),
        llm_temperature=_float("LLM_TEMPERATURE", 0.2),
        embedding_base_url=_str("EMBEDDING_BASE_URL", "https://api.siliconflow.cn/v1"),
        embedding_api_key=_str("EMBEDDING_API_KEY", ""),
        embedding_model=_str("EMBEDDING_MODEL", "BAAI/bge-m3"),
        embedding_batch_size=max(1, _int("EMBEDDING_BATCH_SIZE", 32)),
        internal_token=_str("INTERNAL_TOKEN", ""),
        # 兼容旧版变量名：SPRING_BOOT_BASE_URL 优先，其次 JAVA_BASE_URL。
        spring_boot_base_url=(
            _str("SPRING_BOOT_BASE_URL") or _str("JAVA_BASE_URL", "http://127.0.0.1:8080")
        ).rstrip("/"),
        internal_timeout_seconds=(
            _float("INTERNAL_TIMEOUT_SECONDS", 0.0)
            or _float("INTERNAL_TIMEOUT", 5.0)
        ),
        rag_mode=(_str("RAG_MODE", "auto").lower() or "auto"),
        rag_top_k=max(1, _int("RAG_TOP_K", 4)),
        rag_score_threshold=_float("RAG_SCORE_THRESHOLD", 0.65),
        rag_chunk_max_chars=max(120, _int("RAG_CHUNK_MAX_CHARS", 600)),
        rag_chunk_overlap=max(0, _int("RAG_CHUNK_OVERLAP", 80)),
        rag_keyword_min_score=_float("RAG_KEYWORD_MIN_SCORE", 0.12),
        chroma_path=_path("CHROMA_PATH", "./data/chroma"),
        chroma_collection=_str("CHROMA_COLLECTION", "library_knowledge"),
        knowledge_dir=_path("KNOWLEDGE_DIR", "./knowledge"),
        max_agent_steps=max(1, _int("MAX_AGENT_STEPS", 6)),
        rate_limit_per_hour=max(0, _int("RATE_LIMIT_PER_HOUR", 20)),
        enable_p1_tools=_bool("ENABLE_P1_TOOLS", False),
        # 确定性参数护栏开关：默认开启；仅在护栏消融实验中设为 false。
        proposal_guard_enabled=_bool("PROPOSAL_GUARD", True),
        use_mock_backend=_bool("USE_MOCK_BACKEND", False),
    )


def reset_settings_cache() -> None:
    """测试辅助：环境变量变化后重新读取。"""
    get_settings.cache_clear()
