from collections import OrderedDict
from dataclasses import dataclass
from math import ceil
from threading import Lock
from time import monotonic


@dataclass
class Window:
    resets_at: float
    used: int = 1


class FixedWindowLimiter:
    def __init__(self, limit: int, seconds: int, *, max_keys: int = 10_000) -> None:
        self._limit = limit
        self._seconds = seconds
        self._max_keys = max_keys
        self._windows: OrderedDict[bytes | int, Window] = OrderedDict()
        self._lock = Lock()

    def retry_after(self, key: bytes | int) -> int | None:
        """Reserve one request or return the number of seconds until a slot is available."""
        with self._lock:
            now = monotonic()
            while self._windows:
                oldest = next(iter(self._windows.values()))
                if oldest.resets_at > now:
                    break
                self._windows.popitem(last=False)

            window = self._windows.get(key)
            if window is not None:
                if window.used == self._limit:
                    return ceil(window.resets_at - now)
                window.used += 1
            elif len(self._windows) == self._max_keys:
                # Keep live quotas in place until an identity expires.
                oldest = next(iter(self._windows.values()))
                return ceil(oldest.resets_at - now)
            else:
                self._windows[key] = Window(resets_at=now + self._seconds)
            return None


class AuthRateLimits:
    def __init__(self) -> None:
        self.login = FixedWindowLimiter(limit=5, seconds=60)
        self.writes = FixedWindowLimiter(limit=60, seconds=10)
