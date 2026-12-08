"""Discord interaction orchestration."""

from __future__ import annotations

import asyncio
import logging

from opencord.client.base_adapter import DiscordSender
from opencord.common.common_constants import (
    BUSY_REACTION,
    CANCEL_REACTION,
    DONE_REACTION,
    FAILED_REACTION,
    MENTION_REACTION,
    QUEUED_REACTION,
)
from opencord.common.common_helpers import build_session_key
from opencord.common.log_tail import reset_log_key, set_log_key
from opencord.models.message import Message
from opencord.service.access_service import AccessService
from opencord.service.activity_service import ActivityMonitor
from opencord.service.message_service import MessageService
from opencord.service.opencode_service import OpenCodeService


class DiscordService:
    """Apply access rules, dispatch prompts, and send formatted replies."""

    def __init__(
        self,
        message_service: MessageService,
        opencode_service: OpenCodeService,
        sender: DiscordSender,
        logger: logging.Logger,
        allowed_users: frozenset[str] = frozenset(),
        activity: ActivityMonitor | None = None,
        model: str = "",
        access: AccessService | None = None,
    ) -> None:
        self._messages = message_service
        self._opencode = opencode_service
        self._sender = sender
        self._logger = logger
        self._allowed_users = allowed_users
        self._access = access
        self._activity = activity
        self._model = model
        self._locks: dict[str, asyncio.Lock] = {}
        self._cancelled: set[str] = set()
        self._waiting: set[str] = set()
        self._reaction_tasks: set[asyncio.Task[None]] = set()

    async def handle_message(self, message: Message) -> None:
        """Process an incoming message when it is a valid trigger."""

        if not await self._should_handle(message):
            return
        inquiry = self._messages.normalize(message)
        if not inquiry:
            return
        target = self._fallback_target(message)
        try:
            target = await self._reply_target(message, inquiry)
        except Exception as exc:
            await self._sender.send_message(
                target, self._messages.format_error(exc)
            )
            return
        key = self._conversation_key(message, target)
        lock = self._locks.setdefault(key, asyncio.Lock())
        queued = lock.locked()
        if queued:
            self._react(message, QUEUED_REACTION)
        async with lock:
            self._cancelled.discard(key)
            self._waiting.discard(key)
            if queued:
                self._unreact(message, QUEUED_REACTION)
            token = set_log_key(key)
            try:
                try:
                    new_thread = not message.is_dm and not message.thread_id
                    model_prompt = inquiry
                    if new_thread or message.history:
                        model_prompt = self._messages.with_discord_context(
                            inquiry, message.history
                        )
                    self._react(message, MENTION_REACTION)
                    await self._opencode.clear_cancel(key)
                    if self._activity:
                        self._activity.clear_logs(key)
                    self._logger.info(
                        "Processing Discord inquiry from %s", message.author_id
                    )
                    if self._activity:
                        await self._activity.start(
                            target, key, inquiry, self._model
                        )
                    response = await self._opencode.process(key, model_prompt)
                    if key in self._cancelled or await self._opencode.is_cancelled(key):
                        status = "cancelled"
                        self._react(message, CANCEL_REACTION)
                    elif key in self._waiting or await self._opencode.is_waiting(key):
                        status = "waiting"
                        self._react(message, BUSY_REACTION)
                    elif response.failed:
                        status = "failed"
                        self._react(message, FAILED_REACTION)
                    else:
                        status = "done"
                        self._react(message, DONE_REACTION)
                    self._unreact(message, MENTION_REACTION)
                    if self._activity:
                        await self._activity.finish(
                            key, status, response.model_used or self._model
                        )
                    body = self._messages.format_response(response.text)
                    usage = self._messages.format_usage(
                        response.input_tokens,
                        response.output_tokens,
                        response.cost,
                    )
                    if usage:
                        body = f"{body}\n\n{usage}"
                    chunks = self._messages.chunk(body)
                    for chunk in chunks:
                        await self._sender.send_message(target, chunk)
                    self._logger.info(
                        "Replied to %s (%s chars)", key, len(response.text)
                    )
                except Exception as exc:
                    error_text = self._messages.format_error(exc)
                    self._unreact(message, MENTION_REACTION)
                    self._react(message, FAILED_REACTION)
                    if self._activity:
                        await self._activity.finish(key, "failed", self._model)
                    await self._sender.send_message(target, error_text)
            finally:
                reset_log_key(token)

    def _react(self, message: Message, emoji: str) -> None:
        """Add a reaction without blocking the request."""

        task = asyncio.create_task(
            self._sender.add_reaction(
                message.channel_id, message.message_id, emoji
            )
        )
        self._reaction_tasks.add(task)
        task.add_done_callback(self._reaction_tasks.discard)

    def _unreact(self, message: Message, emoji: str) -> None:
        """Remove a bot reaction without blocking the request."""

        task = asyncio.create_task(
            self._sender.remove_reaction(
                message.channel_id, message.message_id, emoji
            )
        )
        self._reaction_tasks.add(task)
        task.add_done_callback(self._reaction_tasks.discard)

    async def request_cancel(self, key: str) -> None:
        """Mark a run as cancelled and interrupt its OpenCode session."""

        self._cancelled.add(key)
        self._logger.info("Cancel requested for %s", key)
        await self._opencode.cancel(key)

    async def request_wait(self, key: str) -> None:
        """Mark a run as waiting for the user to write the action."""

        self._waiting.add(key)
        self._logger.info("Waiting for user confirmation on %s", key)
        await self._opencode.mark_waiting(key)

    async def _reply_target(self, message: Message, prompt: str) -> str:
        """Return the channel or thread where the reply should be sent."""

        if message.is_dm:
            return message.channel_id
        if message.thread_id:
            return message.thread_id
        name = self._messages.thread_name(prompt)
        return await self._sender.create_thread(
            message.channel_id, message.message_id, name
        )

    def _fallback_target(self, message: Message) -> str:
        """Return a safe target for error replies when threading fails."""

        return message.thread_id or message.channel_id

    @staticmethod
    def _conversation_key(message: Message, target: str) -> str:
        """Return the session key for the reply destination.

        A channel message creates a new Discord thread, so the thread ID is the
        stable conversation identity. Keying by the parent channel would make
        every thread in that channel share one OpenCode session and leak
        activity between them.
        """

        if message.is_dm:
            return message.session_key
        return build_session_key(False, target)

    async def _should_handle(self, message: Message) -> bool:
        """Return True for DMs and explicit mentions from allowed users."""

        if not message.is_dm and not message.mentions_bot:
            return False
        if self._access is not None:
            return await self._access.is_allowed(message.author_id)
        if self._allowed_users and message.author_id not in self._allowed_users:
            return False
        return True
