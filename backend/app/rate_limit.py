"""Small per-process rate limiter for the public API.

It is intentionally dependency-free and protects a single Render/Uvicorn
instance from accidental or abusive bursts.  A distributed limiter should
replace it if the service is later scaled to multiple processes or instances.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from time import monotonic


class SlidingWindowRateLimiter:
    def __init__(self, window_seconds: float = 60.0) -> None:
        self.window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def allow(self, key: str, limit: int) -> bool:
        now = monotonic()
        cutoff = now - self.window_seconds
        async with self._lock:
            entries = self._requests[key]
            while entries and entries[0] <= cutoff:
                entries.popleft()
            if len(entries) >= limit:
                return False
            entries.append(now)
            return True


def client_key(forwarded_for: str | None, fallback: str | None) -> str:
    """Use Render's first forwarded address, with a safe local fallback."""
    if forwarded_for:
        address = forwarded_for.split(",", 1)[0].strip()
        if address:
            return address
    return fallback or "unknown"
