"""Normalized Discord message model."""

from __future__ import annotations

import re
from dataclasses import dataclass

from opencord.common.common_helpers import build_session_key


@dataclass(frozen=True)
class Message:
    """A Discord message reduced to SDK-independent fields.

    Attributes:
        message_id: Discord snowflake as a string.
        author_id: Discord user snowflake as a string.
        channel_id: Discord channel snowflake as a string.
        content: Raw message text.
        is_dm: True when the message came from a direct message.
        mentions_bot: True when the bot was explicitly mentioned.
        bot_id: The bot's Discord user ID, used to strip mentions.
    thread_id: Discord thread snowflake when the message came from a thread.
    """

    message_id: str
    author_id: str
    channel_id: str
    content: str
    is_dm: bool
    mentions_bot: bool
    bot_id: str = ""
    thread_id: str | None = None
    history: tuple[str, ...] = ()

    @property
    def clean_content(self) -> str:
        """Return the prompt text with bot mentions removed."""

        if self.bot_id:
            pattern = rf"<@!?{re.escape(self.bot_id)}>"
            return re.sub(pattern, "", self.content).strip()
        return self.content.strip()

    @property
    def session_key(self) -> str:
        """Return the key used to persist one session per conversation."""

        if self.is_dm:
            identifier = self.author_id
        else:
            identifier = self.thread_id or self.channel_id
        return build_session_key(self.is_dm, str(identifier))
