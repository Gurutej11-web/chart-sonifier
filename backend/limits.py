"""Keeps the free Gemini quota from running out.

The cache means the same image is only paid for once. The rate limit stops any one
visitor, or everyone together, from using up the whole quota.
"""

import hashlib
import os
import time
from collections import OrderedDict, defaultdict, deque
from typing import Callable

from extract import ExtractError

MINUTE = 60
DAY = 24 * 60 * 60


class TooManyRequests(ExtractError):
    message = "That's a lot of charts at once. Wait a minute and try again."


class DailyLimit(ExtractError):
    message = "The chart reader has reached its limit for today. Try again tomorrow."


def image_key(image: bytes) -> str:
    return hashlib.sha256(image).hexdigest()


class Cache:
    """Remembers recent results. Drops the least recently used when full."""

    def __init__(self, size: int = 500):
        self.size = size
        self.items: OrderedDict = OrderedDict()

    def get(self, key):
        if key in self.items:
            self.items.move_to_end(key)
        return self.items.get(key)

    def put(self, key, value):
        self.items[key] = value
        self.items.move_to_end(key)
        if len(self.items) > self.size:
            self.items.popitem(last=False)


class RateLimit:
    """Counts only charts that really go to Gemini, not cached ones."""

    def __init__(
        self, per_minute: int, per_day: int, clock: Callable[[], float] = time.monotonic
    ):
        self.per_minute = per_minute
        self.per_day = per_day
        self.clock = clock
        self.by_visitor: dict[str, deque] = defaultdict(deque)
        self.everyone: deque = deque()

    def check(self, visitor: str):
        """Count one request, or raise if there have been too many."""
        now = self.clock()
        self._forget_old(now)
        if len(self.everyone) >= self.per_day:
            raise DailyLimit()
        if len(self.by_visitor.get(visitor, ())) >= self.per_minute:
            raise TooManyRequests()
        self.everyone.append(now)
        self.by_visitor[visitor].append(now)

    def _forget_old(self, now: float):
        while self.everyone and self.everyone[0] <= now - DAY:
            self.everyone.popleft()
        for visitor, times in list(self.by_visitor.items()):
            while times and times[0] <= now - MINUTE:
                times.popleft()
            if not times:
                del self.by_visitor[visitor]


def rate_limit_from_env() -> RateLimit:
    return RateLimit(
        per_minute=int(os.getenv("CHARTS_PER_MINUTE", "10")),
        per_day=int(os.getenv("CHARTS_PER_DAY", "300")),
    )
