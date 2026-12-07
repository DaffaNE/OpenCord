"""Message normalization and Discord response formatting."""

from __future__ import annotations

import logging

from opencord.common.common_constants import (
    DISCORD_CONTEXT_PROMPT,
    DISCORD_THREAD_NAME_LIMIT,
    MAX_RESPONSE_CHARS,
    MODEL_UNAVAILABLE_TEXT,
    NO_REPLY_TEXT,
    TRUNCATE_MARKER,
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

        cleaned = self.format_mobile(text)
        if not cleaned:
            return NO_REPLY_TEXT
        return self.truncate_tail(cleaned, MAX_RESPONSE_CHARS)

    def format_mobile(self, text: str) -> str:
        """Normalize whitespace so the reply reads well on a phone."""

        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        lines: list[str] = []
        blank_lines = 0
        for line in normalized.split("\n"):
            stripped = line.rstrip()
            if stripped:
                blank_lines = 0
                lines.append(stripped)
                continue
            blank_lines += 1
            if blank_lines <= 1:
                lines.append("")
        return "\n".join(lines).strip()

    def truncate_tail(self, text: str, limit: int) -> str:
        """Keep the first line and the tail of an oversized reply."""

        if limit <= 0:
            raise ValueError("limit must be positive")
        if len(text) <= limit:
            return text
        first_line = text.split("\n", 1)[0]
        keep = max(0, limit - 40)
        tail = text[-keep:] if keep else ""
        if first_line:
            return f"{first_line}\n{TRUNCATE_MARKER}\n{tail}"
        return f"{TRUNCATE_MARKER}\n{tail}"

    @staticmethod
    def format_usage(
        input_tokens: int, output_tokens: int, cost: float
    ) -> str:
        """Return a short token and cost line, or an empty string."""

        lines: list[str] = []
        if input_tokens or output_tokens:
            lines.append(f"📊 Tokens: {input_tokens} in / {output_tokens} out")
        if cost:
            lines.append(f"💰 ${cost:.4f}")
        return "\n".join(lines)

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
