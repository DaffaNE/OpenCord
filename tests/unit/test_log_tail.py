"""Per-thread log isolation tests."""

import asyncio
import logging

import pytest

from opencord.common.log_tail import LogTail, reset_log_key, set_log_key

pytestmark = [pytest.mark.unit]


def _record(log, key, message):
    """Emit one log record inside a bound key context."""

    token = set_log_key(key)
    try:
        log.info(message)
    finally:
        reset_log_key(token)


class TestLogTail:
    """Logs must stay inside the thread that produced them."""

    def test_latest_should_only_return_records_for_requested_key(self):
        """Two keys never see each other's log lines."""

        tail = LogTail(capacity=5)
        log = logging.getLogger("log-tail-test")
        log.handlers.clear()
        log.setLevel(logging.INFO)
        log.addHandler(tail)
        log.propagate = False

        _record(log, "ch:thread-a", "from-a")
        _record(log, "ch:thread-b", "from-b")

        a_logs = tail.latest("ch:thread-a")
        b_logs = tail.latest("ch:thread-b")

        assert len(a_logs) == 1
        assert "from-a" in a_logs[0]
        assert "from-b" not in a_logs[0]
        assert len(b_logs) == 1
        assert "from-b" in b_logs[0]
        assert "from-a" not in b_logs[0]

    def test_latest_should_not_include_timestamps(self):
        """Log lines contain only level and message text."""

        tail = LogTail(capacity=5)
        log = logging.getLogger("log-tail-no-time")
        log.handlers.clear()
        log.setLevel(logging.INFO)
        log.addHandler(tail)
        log.propagate = False

        _record(log, "ch:a", "plain message")

        line = tail.latest("ch:a")[0]
        assert line == "INFO plain message"

    def test_clear_should_only_remove_requested_key(self):
        """Clearing one thread leaves other threads untouched."""

        tail = LogTail(capacity=5)
        log = logging.getLogger("log-tail-clear-test")
        log.handlers.clear()
        log.setLevel(logging.INFO)
        log.addHandler(tail)
        log.propagate = False

        _record(log, "ch:a", "alpha")
        _record(log, "ch:b", "bravo")
        tail.clear("ch:a")

        assert tail.latest("ch:a") == []
        assert len(tail.latest("ch:b")) == 1
