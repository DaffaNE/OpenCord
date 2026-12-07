"""Configuration loading and validation tests.

Covers environment expansion, typed access, required fields, and malformed YAML.
"""

import pytest

from opencord.common.exceptions import ConfigurationError
from opencord.configuration.config_reader import ConfigReader
from tests.constants.mock_constants import MOCK_BOT_TOKEN

pytestmark = [pytest.mark.unit, pytest.mark.config]


class TestConfigReader:
    """Behavior of the centralized configuration reader."""

    def test_load_should_return_typed_config_when_environment_is_valid(
        self, config
    ):
        """A valid environment produces typed, populated configuration sections."""

        assert config.application.name == "OpenCord"
        assert config.discord.bot_token == MOCK_BOT_TOKEN
        assert config.opencode.primary_model.model_id == "hy4-flash-free"
        assert config.gateway.chunk_size == 1900

    def test_load_should_raise_when_bot_token_is_missing(
        self, config_path, monkeypatch
    ):
        """A missing bot token is reported as a configuration error."""

        monkeypatch.delenv("DISCORD_BOT_TOKEN", raising=False)
        with pytest.raises(ConfigurationError):
            ConfigReader(config_path).load()

    @pytest.mark.parametrize(
        ("yaml_line", "replacement"),
        [
            ("timeout: 30", "timeout: not-a-number"),
            ("chunk_size: 1900", "chunk_size: zero"),
        ],
        ids=["bad-timeout", "bad-chunk-size"],
    )
    def test_load_should_raise_when_numeric_field_is_invalid(
        self, config_path, yaml_line, replacement
    ):
        """Non-numeric numeric fields are rejected during validation."""

        text = config_path.read_text(encoding="utf-8").replace(yaml_line, replacement)
        config_path.write_text(text, encoding="utf-8")

        with pytest.raises(ConfigurationError):
            ConfigReader(config_path).load()

    def test_load_should_raise_when_config_file_is_missing(self, tmp_path):
        """A missing configuration file fails with a clear error."""

        with pytest.raises(ConfigurationError):
            ConfigReader(tmp_path / "missing.yaml").load()

    def test_load_should_raise_when_yaml_is_malformed(self, config_path):
        """Malformed YAML cannot be loaded."""

        config_path.write_text("discord: [invalid", encoding="utf-8")

        with pytest.raises(ConfigurationError):
            ConfigReader(config_path).load()

    def test_load_should_allow_disabled_discord_without_token(
        self, config_path, monkeypatch
    ):
        """Disabling Discord removes the bot token requirement."""

        monkeypatch.delenv("DISCORD_BOT_TOKEN", raising=False)
        text = config_path.read_text(encoding="utf-8").replace(
            "enabled: true", "enabled: false"
        )
        config_path.write_text(text, encoding="utf-8")

        loaded = ConfigReader(config_path).load()

        assert loaded.discord.enabled is False
        assert loaded.discord.bot_token == ""

    @pytest.mark.parametrize(
        ("yaml_line", "replacement"),
        [
            ("timeout: 30", "timeout: -1"),
            ("api_retry_interval: 0.01", "api_retry_interval: 0"),
            ("model_id: hy4-flash-free", "model_id: ''"),
        ],
        ids=["negative-timeout", "zero-retry", "empty-model-id"],
    )
    def test_load_should_reject_invalid_optional_values(
        self, config_path, yaml_line, replacement
    ):
        """Invalid optional values are rejected during validation."""

        text = config_path.read_text(encoding="utf-8").replace(yaml_line, replacement)
        config_path.write_text(text, encoding="utf-8")

        with pytest.raises(ConfigurationError):
            ConfigReader(config_path).load()

    def test_load_should_reject_non_mapping_root(self, config_path):
        """A YAML list cannot be used as the configuration root."""

        config_path.write_text("- item1\n- item2\n", encoding="utf-8")

        with pytest.raises(ConfigurationError):
            ConfigReader(config_path).load()

    def test_load_should_expand_environment_placeholders(self, config, tmp_path):
        """Environment placeholders resolve to runtime values."""

        assert config.opencode.working_directory == str(tmp_path)

    def test_load_should_drop_invalid_allowed_user_ids(
        self, config_path, monkeypatch
    ):
        """Allowlist entries that are not Discord IDs are dropped."""

        valid_a = "111111111111111111"
        valid_b = "222222222222222222"
        monkeypatch.setenv(
            "DISCORD_ALLOWED_USERS", f"{valid_a},not-an-id,{valid_b},12345"
        )

        loaded = ConfigReader(config_path).load()

        assert loaded.discord.allowed_users == frozenset({valid_a, valid_b})

    def test_load_should_warn_for_dropped_allowed_users(
        self, config_path, monkeypatch, caplog
    ):
        """Dropping an invalid allowlist entry logs a warning."""

        monkeypatch.setenv("DISCORD_ALLOWED_USERS", "bogus-entry")

        with caplog.at_level("WARNING"):
            ConfigReader(config_path).load()

        assert "bogus-entry" in caplog.text
