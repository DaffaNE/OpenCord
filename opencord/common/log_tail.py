"""Bounded per-key log tails used by live activity cards."""

from __future__ import annotations

import logging
from collections import defaultdict, deque
from contextvars import ContextVar

_current_key: ContextVar[str | None] = ContextVar(
    "opencord_activity_key", default=None
)


def set_log_key(key: str):
    """Bind the current async context to a conversation key."""

    return _current_key.set(key)


def reset_log_key(token) -> None:
    """Restore the previous conversation key binding."""

    _current_key.reset(token)


def current_log_key() -> str | None:
    """Return the conversation key bound to the current context."""

    return _current_key.get()


class LogTail(logging.Handler):
    """Keep recent formatted log records for each conversation key."""

    def __init__(self, capacity: int = 5) -> None:
        super().__init__(level=logging.INFO)
        self._capacity = capacity
        self._records: dict[str, deque[str]] = defaultdict(
            lambda: deque(maxlen=capacity)
        )
        self.setFormatter(logging.Formatter("%(levelname)s %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        """Store one formatted record under the current key."""

        key = current_log_key()
        if not key:
            return
        try:
            self._records[key].append(self.format(record))
        except Exception:
            self.handleError(record)

    def latest(self, key: str, limit: int = 5) -> list[str]:
        """Return the newest records for one key, oldest first."""

        return list(self._records.get(key, ()))[-limit:]

    def clear(self, key: str) -> None:
        """Drop stored records for a key before a new run."""

        self._records.pop(key, None)
