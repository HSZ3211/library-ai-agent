from app.common.ratelimit import RateLimiter


def test_allows_up_to_limit():
    limiter = RateLimiter(limit=3, window_seconds=60)
    assert [limiter.hit(1)[0] for _ in range(3)] == [True, True, True]
    allowed, retry_after = limiter.hit(1)
    assert allowed is False
    assert retry_after >= 1


def test_different_users_have_separate_buckets():
    limiter = RateLimiter(limit=1, window_seconds=60)
    assert limiter.hit(1)[0] is True
    assert limiter.hit(2)[0] is True
    assert limiter.hit(1)[0] is False


def test_zero_limit_disables_limiting():
    limiter = RateLimiter(limit=0, window_seconds=60)
    assert all(limiter.hit(1)[0] for _ in range(100))


def test_reset_clears_user_bucket():
    limiter = RateLimiter(limit=1, window_seconds=60)
    assert limiter.hit(1)[0] is True
    limiter.reset(1)
    assert limiter.hit(1)[0] is True


def test_stale_buckets_are_purged():
    from collections import deque

    limiter = RateLimiter(limit=5, window_seconds=60)
    limiter._PURGE_THRESHOLD = 2
    # 注入很多窗口已过期的历史用户键
    for user_id in range(100, 200):
        limiter._hits[user_id] = deque([0.0])
    limiter._last_purge = 0.0
    assert limiter.hit(1)[0] is True
    assert len(limiter._hits) == 1
