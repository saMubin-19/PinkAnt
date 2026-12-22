"""Small process-local sliding-window limiter for login attempts."""

from collections import OrderedDict, deque
from collections.abc import Callable
from hashlib import sha256
from threading import Lock
from time import monotonic


class LoginRateLimiter:
    """Bound login attempts by client IP with bounded, process-local state.

    Least-recently-used buckets are evicted when the bounded map is full and
    all remaining buckets are still active. State is local to one API process;
    deployments with multiple workers or replicas need a shared gateway or
    rate-limit store for a deployment-wide limit.
    """

    def __init__(
        self,
        *,
        ip_limit: int = 20,
        ip_window_seconds: float = 60,
        max_tracked_keys: int = 10_000,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if min(ip_limit, max_tracked_keys) < 1:
            raise ValueError("Rate-limit counts must be positive.")
        if ip_window_seconds <= 0:
            raise ValueError("Rate-limit windows must be positive.")
        self.ip_limit = ip_limit
        self.ip_window_seconds = ip_window_seconds
        self.max_tracked_keys = max_tracked_keys
        self._clock = clock
        self._lock = Lock()
        self._by_ip: OrderedDict[bytes, deque[float]] = OrderedDict()

    @staticmethod
    def _key(value: str) -> bytes:
        return sha256(value.strip().casefold().encode("utf-8")).digest()

    @staticmethod
    def _prune(bucket: deque[float], now: float, window_seconds: float) -> None:
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def _get_bucket(self, key: bytes, *, now: float) -> deque[float]:
        bucket = self._by_ip.get(key)
        if bucket is not None:
            self._prune(bucket, now, self.ip_window_seconds)
            if bucket:
                self._by_ip.move_to_end(key)
                return bucket
            del self._by_ip[key]

        if len(self._by_ip) >= self.max_tracked_keys:
            for stale_key, stale_bucket in list(self._by_ip.items()):
                self._prune(stale_bucket, now, self.ip_window_seconds)
                if not stale_bucket:
                    del self._by_ip[stale_key]
            if len(self._by_ip) >= self.max_tracked_keys:
                self._by_ip.popitem(last=False)

        bucket = deque()
        self._by_ip[key] = bucket
        return bucket

    def check_and_record(self, client_ip: str) -> bool:
        """Atomically record an attempt if its IP window has capacity."""
        now = self._clock()
        ip_key = self._key(client_ip or "unknown")
        with self._lock:
            bucket = self._get_bucket(ip_key, now=now)
            if len(bucket) >= self.ip_limit:
                return False
            bucket.append(now)
            return True
