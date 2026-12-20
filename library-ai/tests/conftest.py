"""测试环境：必须在导入 app 之前设置环境变量。

不访问外网、不使用真实 API Key、不写业务库。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parents[1]

os.environ["APP_ENV"] = "test"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["LLM_API_KEY"] = ""
os.environ["EMBEDDING_API_KEY"] = ""
os.environ["USE_MOCK_BACKEND"] = "true"
os.environ["INTERNAL_TOKEN"] = "test-internal-token-0123456789abcdef"
os.environ["RATE_LIMIT_PER_HOUR"] = "1000"
os.environ["ENABLE_P1_TOOLS"] = "true"
os.environ["KNOWLEDGE_DIR"] = str(SERVICE_ROOT / "knowledge")
os.environ["CHROMA_PATH"] = tempfile.mkdtemp(prefix="library-ai-chroma-")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.agent import mock_backend  # noqa: E402
from app.common.ratelimit import limiter  # noqa: E402
from app.config import reset_settings_cache  # noqa: E402
from app.main import app  # noqa: E402
from app.rag.retriever import clear_chunk_cache  # noqa: E402

INTERNAL_TOKEN = os.environ["INTERNAL_TOKEN"]

HEADERS = {
    "X-Internal-Token": INTERNAL_TOKEN,
    "X-User-Id": "1",
    "X-User-Role": "STUDENT",
    "X-Trace-Id": "t_test_001",
}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _reset_state():
    reset_settings_cache()
    clear_chunk_cache()
    mock_backend.reset_mock_state()
    limiter.reset()
    limiter.limit = 1000
    yield
    limiter.reset()
    limiter.limit = 1000
