"""Small thread-safe LRU for process caches whose key already names the data version (run id, sync id)."""
import threading
import time
from collections import OrderedDict
from typing import Any, Hashable, Optional


class LruCache:
    def __init__(self, size: int, ttl: Optional[float] = None):
        self.size, self.ttl = size, ttl
        self._data: "OrderedDict[Hashable, tuple]" = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: Hashable) -> Any:
        """The cached value, or None when absent / older than ttl."""
        with self._lock:
            hit = self._data.get(key)
            if hit is None or (self.ttl is not None and time.monotonic() - hit[0] >= self.ttl):
                return None
            self._data.move_to_end(key)
            return hit[1]

    def put(self, key: Hashable, value: Any) -> None:
        with self._lock:
            self._data[key] = (time.monotonic(), value)
            self._data.move_to_end(key)
            while len(self._data) > self.size:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
