"""Message normalization and Discord response formatting."""

from __future__ import annotations

import logging

from opencord.common.common_constants import (
    DISCORD_CONTEXT_PROMPT,
    DISCORD_THREAD_NAME_LIMIT,
    MODEL_UNAVAILABLE_TEXT,
    NO_REPLY_TEXT,
)
from opencord.common.common_helpers import chunk_text
from opencord.models.message import Message


class MessageService:
    """Translate between Discord messages and internal prompt/response text."""

    def __init__(self, chunk_size: int, logger: logging.Logger) -> None:
        self.chunk_size = chunk_size
        self._logger = logger

    def normalize(self, message: Message) -> str:
        """Return the prompt text with bot mentions removed."""

        return message.clean_content

    def format_response(self, text: str) -> str:
        """Return Discord-safe response text."""

        return text.strip() or NO_REPLY_TEXT

    def chunk(self, text: str) -> list[str]:
        """Split response text into Discord-sized chunks."""

        return chunk_text(text, self.chunk_size)

    def with_discord_context(self, prompt: str, history: tuple[str, ...] = ()) -> str:
        """Prepend Discord guidance and prior thread messages to a prompt."""

        parts = [DISCORD_CONTEXT_PROMPT]
        if history:
            parts.append(
                "Previous thread messages:\n" + "\n".join(history)
            )
        parts.append(prompt)
        return "\n\n".join(parts)

    def thread_name(self, prompt: str) -> str:
        """Build a short thread name from the prompt."""

        cleaned = " ".join(prompt.split())
        if not cleaned:
            cleaned = "OpenCord reply"
        prefix = "Topic : "
        available = DISCORD_THREAD_NAME_LIMIT - len(prefix)
        return f"{prefix}{cleaned[:available]}"

    def format_error(self, error: Exception) -> str:
        """Format an exception for Discord output."""

        self._logger.error("Message processing failed: %s", error)
        return MODEL_UNAVAILABLE_TEXT
