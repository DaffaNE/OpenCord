"""Shared pytest fixtures and factories for OpenCord unit tests.

The fixtures follow pytest's factory-as-fixture pattern so each test can build
independent data without sharing mutable state.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from opencord.configuration.config_reader import ConfigReader
from opencord.models.message import Message
from opencord.models.response import ExecutionResult
from tests.constants.mock_constants import (
    CONFIG_TEMPLATE,
    MOCK_BOT_ID,
    MOCK_CHANNEL_ID,
    MOCK_PROMPT,
    MOCK_THREAD_ID,
    MOCK_USER_ID,
)


class FakeExecutor:
    """Deterministic stand-in for ``OpenCodeExecutor``."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []
        self.responses: dict[str, list[ExecutionResult]] = {}

    def queue(self, method: str, *results: ExecutionResult) -> None:
        """Queue responses for a given HTTP method."""

        self.responses.setdefault(method, []).extend(results)

    async def execute(
        self,
        method: str,
        path: str,
        data: dict | None = None,
        timeout: int | None = None,
    ) -> ExecutionResult:
        """Record the call and return the next queued result."""

        self.calls.append((method, path, data))
        queued = self.responses.get(method, [])
        if queued:
            return queued.pop(0)
        return ExecutionResult(success=True, data={})


class FakeSender:
    """Deterministic stand-in for ``DiscordSender``."""

    def __init__(self, thread_id: str = MOCK_THREAD_ID) -> None:
        self.sent: list[tuple[str, str]] = []
        self.thread_id = thread_id
        self.threads: list[tuple[str, str, str]] = []
        self.reactions: list[tuple[str, str, str]] = []
        self.removed_reactions: list[tuple[str, str, str]] = []
        self.cards: list[tuple[str, object]] = []
        self.card_edits: list[tuple[str, str, object]] = []

    async def send_message(self, channel_id: str, content: str) -> None:
        """Record an outbound Discord message."""

        self.sent.append((channel_id, content))

    async def create_thread(
        self, channel_id: str, message_id: str, name: str
    ) -> str:
        """Record thread creation and return the fake thread ID."""

        self.threads.append((channel_id, message_id, name))
        return self.thread_id

    async def add_reaction(
        self, channel_id: str, message_id: str, emoji: str
    ) -> None:
        """Record an emoji reaction."""

        self.reactions.append((channel_id, message_id, emoji))

    async def remove_reaction(
        self, channel_id: str, message_id: str, emoji: str
    ) -> None:
        """Record a removed emoji reaction."""

        self.removed_reactions.append((channel_id, message_id, emoji))

    async def create_activity_card(self, channel_id: str, state: object) -> str:
        """Record an activity card post and return a fake card ID."""

        self.cards.append((channel_id, state))
        return "card-1"

    async def edit_activity_card(
        self, channel_id: str, card_id: str, state: object
    ) -> None:
        """Record an activity card edit."""

        self.card_edits.append((channel_id, card_id, state))

    @asynccontextmanager
    async def typing(self, channel_id: str):
        """Provide a no-op typing indicator context."""

        yield


class FakeProcess:
    """Minimal asyncio subprocess stand-in."""

    def __init__(
        self,
        stdout: bytes = b"",
        stderr: bytes = b"",
        returncode: int = 0,
        timeout: bool = False,
    ) -> None:
        self._stdout = stdout
        self._stderr = stderr
        self.returncode = returncode
        self._timeout = timeout
        self.killed = False

    async def communicate(self) -> tuple[bytes, bytes]:
        """Return recorded output or simulate a timeout."""

        if self._timeout:
            raise asyncio.TimeoutError
        return self._stdout, self._stderr

    def kill(self) -> None:
        """Record that the process was terminated."""

        self.killed = True

    async def wait(self) -> int:
        """Return the configured return code."""

        return self.returncode


@pytest.fixture(scope="function")
def logger() -> logging.Logger:
    """Return a silent logger so tests do not emit noise."""

    test_logger = logging.getLogger("opencord-test")
    test_logger.addHandler(logging.NullHandler())
    return test_logger


@pytest.fixture(scope="function")
def config_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write a valid config file and set its environment variables."""

    monkeypatch.setenv("DISCORD_BOT_TOKEN", "test-token-value")
    monkeypatch.setenv("DISCORD_ALLOWED_USERS", "")
    monkeypatch.setenv("OPENCORD_WORKING_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("OPENCORD_STATE", str(tmp_path / "state.json"))
    # Ambient overrides must not mask the YAML values under test.
    for name in (
        "OPENCORD_TIMEOUT",
        "OPENCORD_CHUNK_SIZE",
        "OPENCORD_EXECUTABLE",
        "OPENCORD_LOG_LEVEL",
        "OPENCORD_CONFIG",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(
        "OPENCORD_LEGACY_SESSIONS", str(tmp_path / "sessions.json")
    )
    path = tmp_path / "config.yaml"
    path.write_text(CONFIG_TEMPLATE, encoding="utf-8")
    return path


@pytest.fixture(scope="function")
def config(config_path: Path):
    """Load a valid typed configuration object."""

    return ConfigReader(config_path).load()


@pytest.fixture(scope="function")
def sample_message() -> Message:
    """Return a guild message that mentions the bot."""

    return Message(
        message_id="100",
        author_id=MOCK_USER_ID,
        channel_id=MOCK_CHANNEL_ID,
        content=f"hey <@{MOCK_BOT_ID}>",
        is_dm=False,
        mentions_bot=True,
        bot_id=MOCK_BOT_ID,
    )


@pytest.fixture(scope="function")
def dm_message() -> Message:
    """Return a direct message that does not mention the bot."""

    return Message(
        message_id="101",
        author_id=MOCK_USER_ID,
        channel_id=MOCK_CHANNEL_ID,
        content=MOCK_PROMPT,
        is_dm=True,
        mentions_bot=False,
        bot_id=MOCK_BOT_ID,
    )


@pytest.fixture(scope="function")
def make_message():
    """Return a factory that builds independent Message objects."""

    def _make_message(**overrides) -> Message:
        values = {
            "message_id": "100",
            "author_id": MOCK_USER_ID,
            "channel_id": MOCK_CHANNEL_ID,
            "content": MOCK_PROMPT,
            "is_dm": False,
            "mentions_bot": True,
            "bot_id": MOCK_BOT_ID,
        }
        values.update(overrides)
        return Message(**values)

    return _make_message


@pytest.fixture(scope="function")
def make_execution_result():
    """Return a factory that builds successful execution results."""

    def _make_result(data=None, **overrides) -> ExecutionResult:
        return ExecutionResult(success=True, data={} if data is None else data, **overrides)

    return _make_result


@pytest.fixture(scope="function")
def make_session_messages(make_execution_result):
    """Return a factory that builds descending session message lists."""

    user_id = "msg_user"
    assistant_id = "msg_assistant"

    def _make_messages(
        reply: str = "reply",
        failed: bool = False,
        message_id: str = user_id,
    ):
        messages = [
            {
                "id": "msg_idle",
                "type": "idle",
                "outcome": "failed" if failed else "succeeded",
            },
            {"id": message_id, "type": "user", "text": MOCK_PROMPT},
        ]
        if reply and not failed:
            messages.insert(
                1,
                {
                    "id": assistant_id,
                    "type": "assistant",
                    "content": [{"type": "text", "text": reply}],
                    "finish": "stop",
                },
            )
        return make_execution_result(messages)

    return _make_messages


@pytest.fixture(scope="function")
def fake_executor() -> FakeExecutor:
    """Return a deterministic OpenCode executor."""

    return FakeExecutor()


@pytest.fixture(scope="function")
def fake_sender() -> FakeSender:
    """Return a deterministic Discord sender."""

    return FakeSender()


def pytest_collection_modifyitems(items) -> None:
    """Expose each test's first docstring line as a structured description."""

    for item in items:
        function = getattr(item, "function", None)
        docstring = (getattr(function, "__doc__", None) or "").strip()
        if not docstring:
            continue
        if item.get_closest_marker("description") is None:
            item.add_marker(pytest.mark.description(docstring.splitlines()[0]))
