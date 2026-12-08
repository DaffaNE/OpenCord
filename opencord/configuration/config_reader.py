"""Centralized, typed configuration loading and validation."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from opencord.common.common_constants import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_LOG_LEVEL,
    DEFAULT_TIMEOUT_SECONDS,
)
from opencord.common.common_helpers import (
    coerce_bool,
    expand_env_in_tree,
    is_snowflake,
    parse_csv,
)
from opencord.common.exceptions import ConfigurationError
from opencord.models.request import ModelRef

DEFAULT_CONFIG_PATH = Path(__file__).with_name("config.yaml")
_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ApplicationConfig:
    """Metadata about the application itself."""

    name: str
    version: str
    environment: str


@dataclass(frozen=True)
class DiscordConfig:
    """Discord adapter settings."""

    bot_token: str
    command_prefix: str
    enabled: bool
    allowed_users: frozenset[str]


@dataclass(frozen=True)
class OpenCodeConfig:
    """OpenCode CLI adapter settings."""

    executable: str
    working_directory: str
    timeout: int
    session_persistence: bool
    api_retry_interval: float
    reasoning_effort: str
    primary_model: ModelRef
    fallback_model: ModelRef


@dataclass(frozen=True)
class GatewayConfig:
    """Gateway lifecycle and output settings."""

    log_level: str
    auto_reconnect: bool
    log_file: str
    chunk_size: int


@dataclass(frozen=True)
class Config:
    """Root configuration object."""

    application: ApplicationConfig
    discord: DiscordConfig
    opencode: OpenCodeConfig
    gateway: GatewayConfig


def _as_int(value: Any, default: int, field_name: str) -> int:
    """Convert a configuration value to a positive integer."""

    if value in (None, ""):
        return default
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigurationError(f"{field_name} must be an integer") from exc
    if result <= 0:
        raise ConfigurationError(f"{field_name} must be greater than zero")
    return result


def _as_float(value: Any, default: float, field_name: str) -> float:
    """Convert a configuration value to a positive float."""

    if value in (None, ""):
        return default
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigurationError(f"{field_name} must be a number") from exc
    if result <= 0:
        raise ConfigurationError(f"{field_name} must be greater than zero")
    return result


def _model_ref(value: Any, field_name: str) -> ModelRef:
    """Build a ModelRef from a YAML mapping."""

    if not isinstance(value, dict):
        raise ConfigurationError(f"{field_name} must be a mapping")
    provider = str(value.get("provider_id", "")).strip()
    model = str(value.get("model_id", "")).strip()
    if not provider or not model:
        raise ConfigurationError(f"{field_name} requires provider_id and model_id")
    return ModelRef(provider_id=provider, model_id=model)


def _apply_env_overrides(data: dict[str, Any]) -> dict[str, Any]:
    """Apply flat environment overrides on top of YAML values."""

    discord = data.setdefault("discord", {})
    opencode = data.setdefault("opencode", {})
    gateway = data.setdefault("gateway", {})

    overrides = (
        ("DISCORD_BOT_TOKEN", discord, "bot_token"),
        ("DISCORD_ALLOWED_USERS", discord, "allowed_users"),
        ("OPENCORD_EXECUTABLE", opencode, "executable"),
        ("OPENCORD_WORKING_DIRECTORY", opencode, "working_directory"),
        ("OPENCORD_TIMEOUT", opencode, "timeout"),
        ("OPENCORD_LOG_LEVEL", gateway, "log_level"),
        ("OPENCORD_CHUNK_SIZE", gateway, "chunk_size"),
    )
    for env_name, section, key in overrides:
        if env_name in os.environ:
            section[key] = os.environ[env_name]
    return data


class ConfigReader:
    """Read, expand, validate, and expose OpenCord configuration."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_CONFIG_PATH

    def load(self) -> Config:
        """Load configuration from YAML and environment variables."""

        if not self.path.exists():
            raise ConfigurationError(f"Configuration file not found: {self.path}")
        try:
            raw_text = self.path.read_text(encoding="utf-8")
            loaded = yaml.safe_load(raw_text) or {}
        except yaml.YAMLError as exc:
            raise ConfigurationError(f"Invalid YAML in {self.path}: {exc}") from exc

        if not isinstance(loaded, dict):
            raise ConfigurationError("Configuration root must be a mapping")

        data = _apply_env_overrides(expand_env_in_tree(loaded))
        return self._build(data)

    def _build(self, data: dict[str, Any]) -> Config:
        """Validate expanded data and build typed config objects."""

        app = data.get("application") or {}
        discord = data.get("discord") or {}
        opencode = data.get("opencode") or {}
        gateway = data.get("gateway") or {}

        enabled = coerce_bool(discord.get("enabled", True))
        token = str(discord.get("bot_token", "")).strip()
        if enabled and not token:
            raise ConfigurationError(
                "discord.bot_token is required (set DISCORD_BOT_TOKEN)"
            )

        executable = str(opencode.get("executable", "")).strip() or "opencode"
        working_directory = (
            str(opencode.get("working_directory", "")).strip() or "."
        )
        allowed_users = self._filter_snowflakes(
            parse_csv(str(discord.get("allowed_users", "")))
        )

        return Config(
            application=ApplicationConfig(
                name=str(app.get("name", "OpenCord")),
                version=str(app.get("version", "0.3.0")),
                environment=str(app.get("environment", "development")),
            ),
            discord=DiscordConfig(
                bot_token=token,
                command_prefix=str(discord.get("command_prefix", "!")),
                enabled=enabled,
                allowed_users=allowed_users,
            ),
            opencode=OpenCodeConfig(
                executable=executable,
                working_directory=working_directory,
                timeout=_as_int(
                    opencode.get("timeout"), DEFAULT_TIMEOUT_SECONDS, "opencode.timeout"
                ),
                session_persistence=coerce_bool(
                    opencode.get("session_persistence", True)
                ),
                api_retry_interval=_as_float(
                    opencode.get("api_retry_interval", 1.0),
                    1.0,
                    "opencode.api_retry_interval",
                ),
                reasoning_effort=str(
                    opencode.get("reasoning_effort") or "medium"
                ).strip().lower(),
                primary_model=_model_ref(
                    opencode.get("primary_model"), "opencode.primary_model"
                ),
                fallback_model=_model_ref(
                    opencode.get("fallback_model"), "opencode.fallback_model"
                ),
            ),
            gateway=GatewayConfig(
                log_level=str(gateway.get("log_level") or DEFAULT_LOG_LEVEL),
                auto_reconnect=coerce_bool(gateway.get("auto_reconnect", True)),
                log_file=str(gateway.get("log_file", "logs/opencord.log")),
                chunk_size=_as_int(
                    gateway.get("chunk_size"), DEFAULT_CHUNK_SIZE, "gateway.chunk_size"
                ),
            ),
        )

    @staticmethod
    def _filter_snowflakes(values: frozenset[str]) -> frozenset[str]:
        """Keep valid Discord user IDs and warn about dropped values."""

        kept = frozenset(value for value in values if is_snowflake(value))
        for value in sorted(values.difference(kept)):
            _logger.warning(
                "Ignoring discord.allowed_users entry %r: not a Discord ID", value
            )
        return kept
