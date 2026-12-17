"""Keep per-key locks alive only while a caller holds or waits on them."""
import threading
from weakref import WeakValueDictionary


class KeyedLocks:
    def __init__(self, factory=threading.Lock):
        self._factory = factory
        self._locks = WeakValueDictionary()
        self._guard = threading.Lock()

    def for_key(self, key):
        with self._guard:
            lock = self._locks.get(key)
            if lock is None:
                lock = self._factory()
                self._locks[key] = lock
            return lock
