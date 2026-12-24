"""Thread-safe in-memory sliding-window rate limiting for Auth & AI abuse control."""

from collections import deque
import math
import threading
import time
from typing import Callable

from fastapi import Depends, Request

from app.core.dependencies import get_current_user
from app.core.exceptions import RateLimitExceededError
from app.models.user import User


class SlidingWindowRateLimiter:
    """Bounded in-memory sliding-window limiter keyed by ``(scope, subject)``."""

    MAX_TRACKED_KEYS = 10_000

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def check(
        self,
        *,
        scope: str,
        subject: str,
        max_requests: int,
        window_seconds: float,
        message: str | None = None,
        now: float | None = None,
    ) -> None:
        current = time.monotonic() if now is None else now
        cutoff = current - window_seconds
        key = (scope, subject)

        with self._lock:
            if len(self._buckets) >= self.MAX_TRACKED_KEYS and key not in self._buckets:
                self._evict_expired_locked(current, window_seconds)

            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_requests:
                oldest = bucket[0]
                retry_after = max(1, math.ceil((oldest + window_seconds) - current))
                raise RateLimitExceededError(
                    message=message,
                    retry_after_seconds=retry_after,
                )

            bucket.append(current)

    def _evict_expired_locked(self, current: float, fallback_window: float) -> None:
        cutoff = current - max(fallback_window, 300.0)
        stale_keys = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
        for k in stale_keys:
            self._buckets.pop(k, None)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


global_rate_limiter = SlidingWindowRateLimiter()


def reset_all_rate_limiters() -> None:
    global_rate_limiter.reset()


def _client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit_by_ip(
    scope: str,
    *,
    max_requests: int,
    window_seconds: int = 60,
    message: str | None = None,
) -> Callable[[Request], None]:
    def dependency(request: Request) -> None:
        global_rate_limiter.check(
            scope=scope,
            subject=_client_ip(request),
            max_requests=max_requests,
            window_seconds=float(window_seconds),
            message=message,
        )

    return dependency


def rate_limit_by_user(
    scope: str,
    *,
    max_requests: int,
    window_seconds: int = 60,
    message: str | None = None,
) -> Callable[[User], None]:
    def dependency(current_user: User = Depends(get_current_user)) -> None:
        global_rate_limiter.check(
            scope=scope,
            subject=str(current_user.id),
            max_requests=max_requests,
            window_seconds=float(window_seconds),
            message=message,
        )

    return dependency
