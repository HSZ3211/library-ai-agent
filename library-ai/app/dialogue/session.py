"""会话状态（进程内 LRU + TTL）。

Spring Boot 负责持久化 agent_message；本服务只保存最近槽位与提案，
用于无后端本地演示以及“多轮补槽”兜底。请求体中的 state 优先于内存状态。
"""

from __future__ import annotations

import asyncio
import copy
import time
from collections import OrderedDict
from typing import Any


class SessionStore:
    def __init__(self, ttl_seconds: int = 2 * 60 * 60, max_sessions: int = 1000) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_sessions = max_sessions
        self._data: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._lock = asyncio.Lock()

    def _purge_expired(self, now: float) -> None:
        expired = [
            key
            for key, (updated, _) in self._data.items()
            if now - updated > self.ttl_seconds
        ]
        for key in expired:
            self._data.pop(key, None)

    async def get(self, session_id: str) -> dict[str, Any]:
        async with self._lock:
            now = time.monotonic()
            self._purge_expired(now)
            item = self._data.get(session_id)
            if not item:
                return {}
            updated, value = item
            self._data.move_to_end(session_id)
            self._data[session_id] = (updated, value)
            return copy.deepcopy(value)

    async def put(self, session_id: str, value: dict[str, Any]) -> None:
        async with self._lock:
            now = time.monotonic()
            self._purge_expired(now)
            self._data[session_id] = (now, copy.deepcopy(value))
            self._data.move_to_end(session_id)
            while len(self._data) > self.max_sessions:
                self._data.popitem(last=False)

    async def delete(self, session_id: str) -> None:
        async with self._lock:
            self._data.pop(session_id, None)

    async def clear(self) -> None:
        async with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        return len(self._data)


session_store = SessionStore()
