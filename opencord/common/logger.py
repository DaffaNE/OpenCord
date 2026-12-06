"""Centralized logging configuration with secret redaction."""

from __future__ import annotations

import logging
from pathlib import Path

from opencord.common.common_helpers import ensure_directory
from opencord.common.common_constants import DEFAULT_LOG_LEVEL
from opencord.common.log_tail import LogTail

_SECRETS: set[str] = set()
_LOG_TAIL = LogTail(capacity=5)


def get_log_tail() -> LogTail:
    """Return the shared per-key log tail used by live activity cards."""

    return _LOG_TAIL


class SecretRedactingFilter(logging.Filter):
    """Remove registered secrets from log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        for secret in _SECRETS:
            if secret:
                message = message.replace(secret, "[REDACTED]")
        record.msg = message
        record.args = ()
        return True


def register_secret(secret: str | None) -> None:
    """Register a value that must never appear in logs."""

    if secret:
        _SECRETS.add(secret)


def configure_logging(
    level: str = DEFAULT_LOG_LEVEL,
    log_file: str | None = None,
    logger_name: str = "opencord",
) -> logging.Logger:
    """Configure and return the application logger."""

    logger = logging.getLogger(logger_name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(SecretRedactingFilter())
    logger.addHandler(console)

    _LOG_TAIL.setFormatter(formatter)
    _LOG_TAIL.addFilter(SecretRedactingFilter())
    logger.addHandler(_LOG_TAIL)

    if log_file:
        path = ensure_directory(Path(log_file).parent) / Path(log_file).name
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(formatter)
        handler.addFilter(SecretRedactingFilter())
        logger.addHandler(handler)

    return logger


def get_logger(name: str = "opencord") -> logging.Logger:
    """Return a named child of the application logger."""

    return logging.getLogger(name)
