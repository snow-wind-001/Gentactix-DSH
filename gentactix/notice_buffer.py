"""Keep transient UI messages with the request that produced them."""
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock


class RequestNotices:
    def __init__(self):
        self._messages = []

    def append(self, notice):
        with _lock:
            if self._messages is not None:
                self._messages.append(notice)

    def drain(self):
        with _lock:
            messages = self._messages
            if messages is None:
                return []
            self._messages = []
            return messages

    def close(self):
        # A callback can outlive its HTTP response. Drop late messages.
        with _lock:
            self._messages = None


_lock = Lock()
_current = ContextVar('request_notices', default=None)


@contextmanager
def request_scope():
    target = RequestNotices()
    token = _current.set(target)
    try:
        yield
    finally:
        target.close()
        _current.reset(token)


def current_or(fallback):
    target = _current.get()
    return target if target is not None else fallback
