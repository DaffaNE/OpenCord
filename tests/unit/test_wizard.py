"""Setup wizard tests.

Prompts are injected, so no test reads from a real terminal.
"""

import pytest

from opencord.common.exceptions import ConfigurationError
from opencord.setup import wizard

pytestmark = [pytest.mark.unit, pytest.mark.config]

USER_ID = "111222333444555666"
CLIENT_ID = "999888777666555444"
GUILD_ID = "123456789012345678"
TOKEN = "secret-token-value"

ENV_KEYS = (
    wizard.ENV_BOT_TOKEN,
    wizard.ENV_CLIENT_ID,
    wizard.ENV_GUILD_ID,
    wizard.ENV_OWNER_ID,
    wizard.ENV_ALLOWED_USERS,
    wizard.ENV_WORKING_DIRECTORY,
    wizard.ENV_EXECUTABLE,
)


def _scripted(answers):
    """Return an ask function that yields answers in order."""

    remaining = list(answers)

    def ask(label, default):
        return remaining.pop(0)

    return ask


def _env_text(path):
    """Read a written env file."""

    return path.read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Restore every wizard-owned variable after the test."""

    for name in ENV_KEYS:
        monkeypatch.delenv(name, raising=False)


class TestRunWizard:
    """Collection, validation, and persistence of setup answers."""

    def test_should_write_env_and_print_invite(self, tmp_path):
        """A complete run writes .env and prints the invite URL."""

        echo_lines = []
        ask = _scripted([CLIENT_ID, GUILD_ID, USER_ID, str(tmp_path), "opencode"])
        result = wizard.run_wizard(
            env_path=tmp_path / ".env",
            ask=ask,
            ask_secret=lambda label, default: TOKEN,
            echo=echo_lines.append,
            loader=lambda: "config",
        )

        text = _env_text(tmp_path / ".env")
        assert f"{wizard.ENV_BOT_TOKEN}={TOKEN}" in text
        assert f"{wizard.ENV_CLIENT_ID}={CLIENT_ID}" in text
        assert f"{wizard.ENV_GUILD_ID}={GUILD_ID}" in text
        assert f"{wizard.ENV_ALLOWED_USERS}={USER_ID}" in text
        assert result.config == "config"
        assert any(result.invite_url in line for line in echo_lines)

    def test_should_never_print_the_token(self, tmp_path):
        """The token is saved but never echoed."""

        echo_lines = []
        ask = _scripted([CLIENT_ID, "", USER_ID, str(tmp_path), ""])

        wizard.run_wizard(
            env_path=tmp_path / ".env",
            ask=ask,
            ask_secret=lambda label, default: TOKEN,
            echo=echo_lines.append,
            loader=lambda: "config",
        )

        assert TOKEN not in "\n".join(echo_lines)
        assert any("hidden" in line for line in echo_lines)
        assert f"{wizard.ENV_GUILD_ID}=" in _env_text(tmp_path / ".env")

    def test_should_accept_blank_guild_for_global_commands(self, tmp_path):
        """A blank guild ID is stored as an empty value."""

        ask = _scripted([CLIENT_ID, "", USER_ID, str(tmp_path), "opencode"])

        result = wizard.run_wizard(
            env_path=tmp_path / ".env",
            ask=ask,
            ask_secret=lambda label, default: TOKEN,
            echo=lambda line: None,
            loader=lambda: "config",
        )

        assert result.answers.guild_id == ""
        assert f'{wizard.ENV_GUILD_ID}=""' in _env_text(tmp_path / ".env")

    def test_should_reprompt_after_invalid_id(self, tmp_path):
        """An invalid snowflake is rejected and asked again."""

        echo_lines = []
        ask = _scripted(
            ["not-an-id", CLIENT_ID, "", USER_ID, str(tmp_path), "opencode"]
        )

        wizard.run_wizard(
            env_path=tmp_path / ".env",
            ask=ask,
            ask_secret=lambda label, default: TOKEN,
            echo=echo_lines.append,
            loader=lambda: "config",
        )

        assert any("not a Discord ID" in line for line in echo_lines)

    def test_should_require_a_bot_token(self, tmp_path):
        """A blank token stops the wizard with a clear error."""

        ask = _scripted([CLIENT_ID, "", USER_ID, str(tmp_path), "opencode"])

        with pytest.raises(ConfigurationError):
            wizard.run_wizard(
                env_path=tmp_path / ".env",
                ask=ask,
                ask_secret=lambda label, default: "   ",
                echo=lambda line: None,
                loader=lambda: "config",
            )
        assert not (tmp_path / ".env").exists()

    def test_should_not_write_env_when_validation_fails(self, tmp_path, monkeypatch):
        """A failing config loader leaves no env file and restores the env."""

        monkeypatch.setenv(wizard.ENV_BOT_TOKEN, "previous-token")
        ask = _scripted([CLIENT_ID, "", USER_ID, str(tmp_path), "opencode"])

        def broken_loader():
            raise ConfigurationError("bad config")

        with pytest.raises(ConfigurationError):
            wizard.run_wizard(
                env_path=tmp_path / ".env",
                ask=ask,
                ask_secret=lambda label, default: TOKEN,
                echo=lambda line: None,
                loader=broken_loader,
            )

        assert not (tmp_path / ".env").exists()
        assert wizard.os.environ[wizard.ENV_BOT_TOKEN] == "previous-token"
        assert wizard.ENV_CLIENT_ID not in wizard.os.environ

    def test_should_default_executable(self, tmp_path):
        """A blank executable falls back to the default name."""

        ask = _scripted([CLIENT_ID, "", USER_ID, str(tmp_path), "  "])

        result = wizard.run_wizard(
            env_path=tmp_path / ".env",
            ask=ask,
            ask_secret=lambda label, default: TOKEN,
            echo=lambda line: None,
            loader=lambda: "config",
        )

        assert result.answers.executable == "opencode"


class TestEnvWriting:
    """Merging values into an existing env file."""

    def test_should_keep_unrelated_lines(self, tmp_path):
        """Comments and unknown keys survive a rewrite."""

        path = tmp_path / ".env"
        path.write_text(
            "# keep me\nOTHER=value\nDISCORD_BOT_TOKEN=old\n", encoding="utf-8"
        )

        wizard._write_env(path, {wizard.ENV_BOT_TOKEN: "new"})

        text = _env_text(path)
        assert "# keep me" in text
        assert "OTHER=value" in text
        assert f"{wizard.ENV_BOT_TOKEN}=new" in text
        assert "old" not in text

    def test_should_quote_values_with_spaces(self, tmp_path):
        """A value with spaces is quoted so dotenv reads it whole."""

        path = tmp_path / ".env"
        value = "C:/Users/demo/My Projects"

        wizard._write_env(path, {wizard.ENV_WORKING_DIRECTORY: value})

        assert _env_text(path).strip() == (
            f'{wizard.ENV_WORKING_DIRECTORY}="{value}"'
        )


class TestInviteUrl:
    """Invite link construction."""

    def test_should_include_client_id_and_command_scope(self):
        """The URL carries the client ID and the command scope."""

        url = wizard.build_invite_url(CLIENT_ID)

        assert CLIENT_ID in url
        assert "applications.commands" in url
        assert str(wizard.INVITE_PERMISSIONS) in url


class TestPromptHelpers:
    """Terminal prompt helpers with injected input."""

    def test_ask_should_use_default_when_blank(self, monkeypatch):
        """A blank answer falls back to the shown default."""

        monkeypatch.setattr("builtins.input", lambda prompt: "")

        assert wizard._ask("Label", "fallback") == "fallback"

    def test_ask_should_trim_the_answer(self, monkeypatch):
        """Surrounding whitespace is removed."""

        monkeypatch.setattr("builtins.input", lambda prompt: "  value  ")

        assert wizard._ask("Label", "fallback") == "value"

    def test_ask_secret_should_hide_input(self, monkeypatch):
        """The secret helper reads through getpass."""

        monkeypatch.setattr(
            wizard.getpass, "getpass", lambda prompt: " secret "
        )

        assert wizard._ask_secret("Token", "") == "secret"

    def test_snowflake_should_reprompt_until_valid(self):
        """Blank and malformed answers are asked again."""

        answers = iter(["", "not-an-id", USER_ID])
        echoes = []

        result = wizard._ask_snowflake(
            lambda label, default: next(answers),
            echoes.append,
            "ID",
            "",
            False,
        )

        assert result == USER_ID
        assert any("required" in line for line in echoes)
        assert any("not a Discord ID" in line for line in echoes)
