"""Application lifecycle coordination."""

from __future__ import annotations

import asyncio
import logging

from opencord.client.discord_adapter import DiscordAdapter
from opencord.client.discord_commands import (
    CommandContext,
    CommandTree,
    register_commands,
)
from opencord.client.opencode_adapter import OpenCodeAdapter
from opencord.common.common_constants import ACTIVITY_REFRESH_SECONDS
from opencord.common.logger import get_log_tail
from opencord.configuration.config_reader import Config
from opencord.service.access_service import AccessService
from opencord.service.activity_service import ActivityMonitor
from opencord.service.discord_service import DiscordService
from opencord.service.message_service import MessageService
from opencord.service.opencode_service import OpenCodeService
from opencord.service.state_store import StateStore


class GatewayService:
    """Wire adapters and services and manage the gateway lifecycle."""

    def __init__(self, config: Config, logger: logging.Logger) -> None:
        self._config = config
        self._logger = logger
        self._running = False
        self.discord_adapter: DiscordAdapter | None = None
        self.opencode_adapter: OpenCodeAdapter | None = None
        self.discord_service: DiscordService | None = None
        self.opencode_service: OpenCodeService | None = None
        self.activity: ActivityMonitor | None = None
        self.state_store: StateStore | None = None
        self.access_service: AccessService | None = None

    @property
    def is_running(self) -> bool:
        """Whether the gateway has started."""

        return self._running

    async def initialize(self) -> None:
        """Construct adapters and services with injected dependencies."""

        self.state_store = StateStore(logger=self._logger)
        await self.state_store.load()
        self.access_service = AccessService(
            store=self.state_store,
            fallback=self._config.discord.allowed_users,
            logger=self._logger,
        )
        self.opencode_adapter = OpenCodeAdapter(
            executable=self._config.opencode.executable,
            working_directory=self._config.opencode.working_directory,
            default_timeout=self._config.opencode.timeout,
            logger=self._logger,
        )
        self.opencode_service = OpenCodeService(
            executor=self.opencode_adapter,
            config=self._config.opencode,
            logger=self._logger,
        )
        self.activity = ActivityMonitor(
            sender=self,
            logger=self._logger,
            get_logs=get_log_tail().latest,
            clear_logs=get_log_tail().clear,
            get_activity=self._recent_activity,
            get_permission=self._pending_permission,
            refresh_seconds=ACTIVITY_REFRESH_SECONDS,
            effort=self._config.opencode.reasoning_effort,
            working_directory=self._config.opencode.working_directory,
        )
        message_service = MessageService(
            chunk_size=self._config.gateway.chunk_size,
            logger=self._logger,
        )
        self.discord_service = DiscordService(
            message_service=message_service,
            opencode_service=self.opencode_service,
            sender=self,
            logger=self._logger,
            allowed_users=self._config.discord.allowed_users,
            activity=self.activity,
            model=self._model_name(self._config.opencode.primary_model),
            access=self.access_service,
        )
        self.discord_adapter = DiscordAdapter(
            token=self._config.discord.bot_token,
            on_message=self.discord_service.handle_message,
            logger=self._logger,
            on_cancel=self.cancel,
            on_permission=self.reply_permission,
            on_wait=self.request_wait,
            command_registrar=self._register_commands,
        )

    def _register_commands(self, tree: CommandTree) -> int:
        """Register slash commands on a command tree."""

        context = CommandContext(access=self.access_service)
        return register_commands(tree, context)

    async def _recent_activity(self, key: str, limit: int) -> list[str]:
        """Return OpenCode activity lines for a conversation."""

        if not self.opencode_service:
            return []
        return await self.opencode_service.recent_activity(key, limit)

    async def _pending_permission(self, key: str) -> object:
        """Return pending permission data for a conversation."""

        if not self.opencode_service:
            return None
        return await self.opencode_service.pending_permission(key)

    async def reply_permission(
        self, key: str, request_id: str, decision: str
    ) -> None:
        """Reply to a permission request from a card button."""

        if self.opencode_service:
            await self.opencode_service.reply_permission(
                key, request_id, decision
            )

    async def request_wait(self, key: str) -> None:
        """Mark a run as waiting for user confirmation."""

        if self.opencode_service:
            await self.opencode_service.mark_waiting(key)
        if self.discord_service:
            await self.discord_service.request_wait(key)

    @staticmethod
    def _model_name(model: object) -> str:
        """Return a readable provider/model label."""

        return f"{model.provider_id}/{model.model_id}"

    async def cancel(self, key: str) -> None:
        """Cancel the OpenCode run associated with a conversation key."""

        self._logger.info("Cancel requested for %s", key)
        if self.discord_service:
            await self.discord_service.request_cancel(key)
        elif self.opencode_service:
            await self.opencode_service.cancel(key)

    async def start(self) -> None:
        """Start all adapters and mark the gateway running."""

        await self.initialize()
        if self.opencode_adapter:
            await self.opencode_adapter.start()
        if self.discord_adapter:
            await self.discord_adapter.start()
        self._running = True

    async def stop(self) -> None:
        """Stop adapters in reverse order."""

        if self.discord_adapter:
            await self.discord_adapter.stop()
        if self.opencode_adapter:
            await self.opencode_adapter.stop()
        self._running = False
        self._logger.info("OpenCord stopped")

    async def send_message(self, channel_id: str, content: str) -> None:
        """Adapter-backed sender used by DiscordService."""

        if not self.discord_adapter:
            raise RuntimeError("Discord adapter is not initialized")
        await self.discord_adapter.send_message(channel_id, content)

    def typing(self, channel_id: str):
        """Adapter-backed typing context used by DiscordService."""

        if not self.discord_adapter:
            raise RuntimeError("Discord adapter is not initialized")
        return self.discord_adapter.typing(channel_id)

    async def create_thread(
        self, channel_id: str, message_id: str, name: str
    ) -> str:
        """Adapter-backed thread creation used by DiscordService."""

        if not self.discord_adapter:
            raise RuntimeError("Discord adapter is not initialized")
        return await self.discord_adapter.create_thread(
            channel_id, message_id, name
        )

    async def add_reaction(
        self, channel_id: str, message_id: str, emoji: str
    ) -> None:
        """Adapter-backed reaction used by DiscordService."""

        if not self.discord_adapter:
            raise RuntimeError("Discord adapter is not initialized")
        await self.discord_adapter.add_reaction(channel_id, message_id, emoji)

    async def remove_reaction(
        self, channel_id: str, message_id: str, emoji: str
    ) -> None:
        """Adapter-backed reaction removal used by DiscordService."""

        if not self.discord_adapter:
            raise RuntimeError("Discord adapter is not initialized")
        await self.discord_adapter.remove_reaction(
            channel_id, message_id, emoji
        )

    async def create_activity_card(self, channel_id: str, state: object) -> str:
        """Adapter-backed card creation used by ActivityMonitor."""

        if not self.discord_adapter:
            raise RuntimeError("Discord adapter is not initialized")
        return await self.discord_adapter.create_activity_card(channel_id, state)

    async def edit_activity_card(
        self, channel_id: str, card_id: str, state: object
    ) -> None:
        """Adapter-backed card editing used by ActivityMonitor."""

        if not self.discord_adapter:
            raise RuntimeError("Discord adapter is not initialized")
        await self.discord_adapter.edit_activity_card(
            channel_id, card_id, state
        )
