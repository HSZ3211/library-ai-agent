"""每用户对话限流：默认每用户每小时 20 次。"""

from __future__ import annotations

import time
from collections import deque

from app.config import get_settings


class RateLimiter:
    _PURGE_INTERVAL_SECONDS = 300
    _PURGE_THRESHOLD = 64

    def __init__(self, limit: int | None = None, window_seconds: int = 3600) -> None:
        self.limit = get_settings().rate_limit_per_hour if limit is None else limit
        self.window_seconds = window_seconds
        self._hits: dict[int, deque[float]] = {}
        self._last_purge = time.monotonic()

    def _purge_stale(self, now: float) -> None:
        """定期清理窗口已过期的空桶，避免长期运行时用户键无限增长。"""
        if len(self._hits) < self._PURGE_THRESHOLD:
            return
        if now - self._last_purge < self._PURGE_INTERVAL_SECONDS:
            return
        stale = [
            user_id
            for user_id, bucket in self._hits.items()
            if not bucket or now - bucket[-1] >= self.window_seconds
        ]
        for user_id in stale:
            self._hits.pop(user_id, None)
        self._last_purge = now

    def hit(self, user_id: int) -> tuple[bool, int]:
        """返回 (是否允许, 建议重试秒数)。limit<=0 表示关闭限流。"""
        if self.limit <= 0:
            return True, 0

        now = time.monotonic()
        self._purge_stale(now)
        bucket = self._hits.setdefault(user_id, deque())
        while bucket and now - bucket[0] >= self.window_seconds:
            bucket.popleft()

        if len(bucket) >= self.limit:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
            return False, retry_after

        bucket.append(now)
        return True, 0

    def reset(self, user_id: int | None = None) -> None:
        if user_id is None:
            self._hits.clear()
        else:
            self._hits.pop(user_id, None)
        self._last_purge = time.monotonic()


limiter = RateLimiter()
