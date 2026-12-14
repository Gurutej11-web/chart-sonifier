import pytest

from limits import Cache, DailyLimit, RateLimit, TooManyRequests


def test_cache_drops_the_least_recently_used():
    cache = Cache(size=2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.get("a")
    cache.put("c", 3)
    assert (cache.get("a"), cache.get("b"), cache.get("c")) == (1, None, 3)


def test_limits_per_visitor_and_per_day():
    now = [0.0]
    limit = RateLimit(per_minute=2, per_day=4, clock=lambda: now[0])
    limit.check("ann")
    limit.check("ann")
    with pytest.raises(TooManyRequests):
        limit.check("ann")
    limit.check("bob")  # other visitors aren't affected

    now[0] = 61
    limit.check("ann")  # a minute later she can go again
    with pytest.raises(DailyLimit):
        limit.check("cat")

    now[0] = 90_000
    limit.check("cat")
    assert list(limit.by_visitor) == ["cat"]  # old visitors are forgotten
