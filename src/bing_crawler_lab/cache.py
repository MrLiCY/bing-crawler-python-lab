import time
from typing import Generic, TypeVar

T = TypeVar("T")


class TTLCache(Generic[T]):
    def __init__(self, ttl_seconds: int = 600, max_size: int = 256) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_size = max_size
        self._store: dict[str, tuple[float, T]] = {}

    def get(self, key: str) -> T | None:
        item = self._store.get(key)
        if item is None:
            return None

        expires_at, value = item
        if expires_at <= time.time():
            self._store.pop(key, None)
            return None

        return value

    def set(self, key: str, value: T) -> None:
        self._prune_expired()
        if len(self._store) >= self.max_size:
            oldest_key = min(self._store, key=lambda k: self._store[k][0])
            self._store.pop(oldest_key, None)

        self._store[key] = (time.time() + self.ttl_seconds, value)

    def stats(self) -> dict[str, int]:
        self._prune_expired()
        return {
            "size": len(self._store),
            "maxSize": self.max_size,
            "ttlSeconds": self.ttl_seconds,
        }

    def _prune_expired(self) -> None:
        now = time.time()
        expired_keys = [
            key for key, (expires_at, _) in self._store.items() if expires_at <= now
        ]
        for key in expired_keys:
            self._store.pop(key, None)
