from __future__ import annotations

import time
import threading
from dataclasses import dataclass

@dataclass
class Bucket:
    tokens: float
    updated_at: float

class TokenBucketRateLimiter:
    """Simple in-memory token bucket.
    - No external deps.
    - Good enough for a single instance.
    For multi-instance, replace storage with shared store (e.g., Redis).
    """

    def __init__(self, capacity: int, refill_per_sec: float, idle_ttl_sec: int = 600):
        self.capacity = float(capacity)
        self.refill_per_sec = float(refill_per_sec)
        self.idle_ttl_sec = int(idle_ttl_sec)
        self._buckets: dict[str, Bucket] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, cost: float = 1.0) -> bool:
        now = time.time()
        with self._lock:
            b = self._buckets.get(key)
            if b is None:
                self._buckets[key] = Bucket(tokens=max(0.0, self.capacity - cost), updated_at=now)
                return True

            elapsed = max(0.0, now - b.updated_at)
            b.tokens = min(self.capacity, b.tokens + elapsed * self.refill_per_sec)
            b.updated_at = now

            if b.tokens >= cost:
                b.tokens -= cost
                return True
            return False

    def cleanup(self) -> None:
        now = time.time()
        with self._lock:
            dead = [k for k, b in self._buckets.items() if (now - b.updated_at) > self.idle_ttl_sec]
            for k in dead:
                del self._buckets[k]