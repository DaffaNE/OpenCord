"""Interactive first-run setup wizard.

The wizard asks for the few values OpenCord needs, writes them to ``.env``,
validates the result through :class:`ConfigReader`, and prints the Discord
invite URL. It never prints the bot token back.
"""

from __future__ import annotations

import getpass
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from opencord.common.common_helpers import is_snowflake
from opencord.common.exceptions import ConfigurationError
from opencord.configuration.config_reader import Config, ConfigReader

INVITE_PERMISSIONS = 326417902656
INVITE_URL = (
    "https://discord.com/api/oauth2/authorize"
    "?client_id={client_id}&permissions={permissions}"
    "&scope=bot%20applications.commands"
)

ENV_BOT_TOKEN = "DISCORD_BOT_TOKEN"
ENV_CLIENT_ID = "DISCORD_CLIENT_ID"
ENV_GUILD_ID = "DISCORD_GUILD_ID"
ENV_OWNER_ID = "DISCORD_OWNER_ID"
ENV_ALLOWED_USERS = "DISCORD_ALLOWED_USERS"
ENV_WORKING_DIRECTORY = "OPENCORD_WORKING_DIRECTORY"
ENV_EXECUTABLE = "OPENCORD_EXECUTABLE"

_DEFAULT_EXECUTABLE = "opencode"


@dataclass(frozen=True)
class WizardAnswers:
    """Values collected from the operator."""

    bot_token: str
    client_id: str
    guild_id: str
    owner_user_id: str
    working_directory: str
    executable: str


@dataclass(frozen=True)
class WizardResult:
    """Outcome of a completed wizard run."""

    env_path: Path
    answers: WizardAnswers
    invite_url: str
    config: Config


def build_invite_url(client_id: str) -> str:
    """Return the Discord bot invite URL for a client ID."""

    return INVITE_URL.format(
        client_id=client_id, permissions=INVITE_PERMISSIONS
    )


def run_wizard(
    env_path: str | Path = ".env",
    ask: Callable[[str, str], str] | None = None,
    ask_secret: Callable[[str, str], str] | None = None,
    echo: Callable[[str], None] = print,
    loader: Callable[[], Config] | None = None,
) -> WizardResult:
    """Collect settings, write ``.env``, and validate the configuration."""

    ask = ask or _ask
    ask_secret = ask_secret or _ask_secret
    target = Path(env_path).expanduser()

    bot_token = _require(ask_secret("Discord bot token", ""), "bot token")
    client_id = _ask_snowflake(
        ask,
        echo,
        "Discord application (client) ID",
        "",
        allow_empty=False,
    )
    guild_id = _ask_snowflake(
        ask,
        echo,
        "Discord server (guild) ID (blank for global commands)",
        "",
        allow_empty=True,
    )
    owner_id = _ask_snowflake(
        ask, echo, "Your Discord user ID", "", allow_empty=False
    )
    working_directory = _require(
        ask("OpenCode working directory", str(Path.cwd())),
        "working directory",
    )
    executable = (
        ask("OpenCode executable", _DEFAULT_EXECUTABLE).strip()
        or _DEFAULT_EXECUTABLE
    )

    answers = WizardAnswers(
        bot_token=bot_token,
        client_id=client_id,
        guild_id=guild_id,
        owner_user_id=owner_id,
        working_directory=str(Path(working_directory).expanduser()),
        executable=executable,
    )
    values = _env_values(answers)

    previous = {name: os.environ.get(name) for name in values}
    try:
        os.environ.update(values)
        config = (loader or ConfigReader().load)()
    except Exception:
        _restore_environment(previous)
        raise

    _write_env(target, values)
    echo(f"Saved settings to {target}")
    echo("Bot token: saved (hidden)")
    echo(f"Client ID: {answers.client_id}")
    echo(f"Guild ID: {answers.guild_id or '(global commands)'}")
    echo(f"Owner ID: {answers.owner_user_id}")
    echo(f"Working directory: {answers.working_directory}")
    echo(f"Executable: {answers.executable}")
    invite_url = build_invite_url(answers.client_id)
    echo(f"Invite URL: {invite_url}")

    return WizardResult(
        env_path=target,
        answers=answers,
        invite_url=invite_url,
        config=config,
    )


def _env_values(answers: WizardAnswers) -> dict[str, str]:
    """Return the environment keys the wizard writes."""

    return {
        ENV_BOT_TOKEN: answers.bot_token,
        ENV_CLIENT_ID: answers.client_id,
        ENV_GUILD_ID: answers.guild_id,
        ENV_OWNER_ID: answers.owner_user_id,
        ENV_ALLOWED_USERS: answers.owner_user_id,
        ENV_WORKING_DIRECTORY: answers.working_directory,
        ENV_EXECUTABLE: answers.executable,
    }


def _write_env(path: Path, values: Mapping[str, str]) -> None:
    """Merge the wizard values into an existing ``.env`` file."""

    lines: list[str] = []
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
    remaining = dict(values)
    output: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            output.append(line)
            continue
        name = stripped.split("=", 1)[0].strip()
        if name in remaining:
            output.append(f"{name}={_quote(remaining.pop(name))}")
        else:
            output.append(line)
    for name, value in remaining.items():
        output.append(f"{name}={_quote(value)}")
    path.write_text("\n".join(output) + "\n", encoding="utf-8")


def _quote(value: str) -> str:
    """Quote a value when it contains whitespace or shell characters."""

    if value and all(char not in value for char in " \t\"'#"):
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _restore_environment(previous: Mapping[str, str | None]) -> None:
    """Put environment values back the way they were."""

    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def _ask(label: str, default: str) -> str:
    """Read a visible answer, using the default when the input is blank."""

    suffix = f" [{default}]" if default else ""
    answer = input(f"{label}{suffix}: ").strip()
    return answer or default


def _ask_secret(label: str, default: str) -> str:
    """Read a hidden answer without echoing it."""

    answer = getpass.getpass(f"{label}: ").strip()
    return answer or default


def _require(value: str, label: str) -> str:
    """Return a trimmed value or raise a clear error."""

    cleaned = str(value).strip()
    if not cleaned:
        raise ConfigurationError(f"A {label} is required.")
    return cleaned


def _ask_snowflake(
    ask: Callable[[str, str], str],
    echo: Callable[[str], None],
    label: str,
    default: str,
    allow_empty: bool,
) -> str:
    """Prompt until the answer is a Discord ID or an allowed blank."""

    while True:
        answer = ask(label, default).strip()
        if not answer and allow_empty:
            return ""
        if is_snowflake(answer):
            return answer
        if not answer:
            echo("A Discord ID is required.")
            continue
        echo(f"{answer!r} is not a Discord ID. Copy it with Developer Mode on.")
