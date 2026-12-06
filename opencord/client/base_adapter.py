"""Adapter interfaces and common lifecycle contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Awaitable, Callable, Protocol

from opencord.models.response import ExecutionResult


class BaseAdapter(ABC):
    """Common lifecycle contract for external-system adapters."""

    @abstractmethod
    async def start(self) -> None:
        """Start the adapter."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop the adapter and release resources."""


class DiscordSender(Protocol):
    """Interface used by services to send Discord messages."""

    async def send_message(self, channel_id: str, content: str) -> None:
        """Send a text message to a Discord channel."""

    def typing(self, channel_id: str) -> Awaitable[Any]:
        """Return an async context manager showing a typing indicator."""

    async def create_thread(
        self, channel_id: str, message_id: str, name: str
    ) -> str:
        """Create a thread on a message and return the new thread ID."""

    async def add_reaction(
        self, channel_id: str, message_id: str, emoji: str
    ) -> None:
        """Add an emoji reaction to a message."""

    async def remove_reaction(
        self, channel_id: str, message_id: str, emoji: str
    ) -> None:
        """Remove a bot emoji reaction from a message."""

    async def create_activity_card(
        self, channel_id: str, state: Any
    ) -> str:
        """Post a live activity card and return its message ID."""

    async def edit_activity_card(
        self, channel_id: str, card_id: str, state: Any
    ) -> None:
        """Edit an existing activity card to a new state."""


class OpenCodeExecutor(Protocol):
    """Interface used by services to execute OpenCode CLI operations."""

    async def execute(
        self,
        method: str,
        path: str,
        data: dict[str, Any] | None = None,
        timeout: int | None = None,
    ) -> ExecutionResult:
        """Execute one OpenCode API operation."""
