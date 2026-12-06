"""Logging configuration tests."""

import logging
from pathlib import Path

import pytest

from opencord.common.logger import (
    configure_logging,
    get_logger,
    register_secret,
)

pytestmark = [pytest.mark.unit]


class TestLogger:
    """Central logging behavior."""

    def test_configure_logging_should_add_console_handler(self):
        """Console logging is configured with a formatter."""

        configured = configure_logging("INFO", logger_name="opencord-console-test")

        assert configured.level == logging.INFO
        assert any(isinstance(handler, logging.StreamHandler) for handler in configured.handlers)

    def test_configure_logging_should_add_file_handler(self, tmp_path):
        """A log file is created when configured."""

        log_file = tmp_path / "logs" / "gateway.log"
        configured = configure_logging(
            "DEBUG", str(log_file), logger_name="opencord-file-test"
        )

        assert Path(log_file).exists()
        assert any(isinstance(handler, logging.FileHandler) for handler in configured.handlers)

    def test_registered_secret_should_be_redacted(self, tmp_path):
        """Registered secrets never appear in log output."""

        log_file = tmp_path / "secret.log"
        configured = configure_logging(
            "INFO", str(log_file), logger_name="opencord-secret-test"
        )
        register_secret("super-secret-token")

        configured.info("token is super-secret-token")

        assert "super-secret-token" not in log_file.read_text(encoding="utf-8")
        assert "[REDACTED]" in log_file.read_text(encoding="utf-8")

    def test_get_logger_should_return_named_logger(self):
        """Named loggers are children of the application logger."""

        assert get_logger("opencord.child").name == "opencord.child"
