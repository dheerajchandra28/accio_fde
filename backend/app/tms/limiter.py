import asyncio
import hashlib
import time
from collections import deque


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


class KeyedRateLimiter:
    """Per-key sliding-window rate limiter where customer-facing calls (priority=0)
    outrank background polling (priority=2)."""

    def __init__(self, max_per_minute: int = 28, window_seconds: float = 60.0):
        self.max_per_minute = max_per_minute
        self.window_seconds = window_seconds
        self._timestamps: dict[str, deque[float]] = {}
        self._cooldown_until: dict[str, float] = {}
        self._high_prio_waiters: dict[str, int] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock_for(self, key_hash: str) -> asyncio.Lock:
        if key_hash not in self._locks:
            self._locks[key_hash] = asyncio.Lock()
            self._timestamps[key_hash] = deque()
            self._cooldown_until[key_hash] = 0.0
            self._high_prio_waiters[key_hash] = 0
        return self._locks[key_hash]

    def notify_retry_after(self, api_key: str, retry_after_seconds: float) -> None:
        kh = hash_api_key(api_key)
        until = time.monotonic() + max(0.1, retry_after_seconds)
        if until > self._cooldown_until.get(kh, 0.0):
            self._cooldown_until[kh] = until

    async def acquire(self, api_key: str, priority: int = 0) -> None:
        kh = hash_api_key(api_key)
        lock = self._lock_for(kh)
        if priority == 0:
            self._high_prio_waiters[kh] += 1
        try:
            while True:
                wait_for = 0.0
                async with lock:
                    now = time.monotonic()
                    # Yield background calls while any customer-facing call is waiting
                    if priority > 0 and self._high_prio_waiters.get(kh, 0) > 0:
                        wait_for = 0.05
                    else:
                        cooldown = self._cooldown_until.get(kh, 0.0)
                        if cooldown > now:
                            wait_for = cooldown - now
                        else:
                            q = self._timestamps[kh]
                            while q and (now - q[0]) >= self.window_seconds:
                                q.popleft()
                            if len(q) < self.max_per_minute:
                                q.append(now)
                                return
                            wait_for = max(0.05, self.window_seconds - (now - q[0]))
                await asyncio.sleep(min(wait_for, 1.0))
        finally:
            if priority == 0:
                self._high_prio_waiters[kh] = max(0, self._high_prio_waiters[kh] - 1)


_global_limiter = KeyedRateLimiter()


def get_rate_limiter() -> KeyedRateLimiter:
    return _global_limiter
