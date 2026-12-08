"""Discord SDK adapter. No business logic lives in this module."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Awaitable, Callable

import discord

from opencord.client.base_adapter import BaseAdapter
from opencord.client.discord_commands import CommandTree
from opencord.common.common_helpers import truncate_for_log
from opencord.common.common_constants import THREAD_HISTORY_LIMIT
from opencord.common.exceptions import DiscordAdapterError
from opencord.models.activity import ActivityState
from opencord.models.message import Message


class DiscordAdapter(BaseAdapter):
    """Translate Discord events into normalized messages and send replies."""

    def __init__(
        self,
        token: str,
        on_message: Callable[[Message], Awaitable[None]],
        logger: logging.Logger,
        on_cancel: Callable[[str], Awaitable[None]] | None = None,
        on_permission: Callable[[str, str, str], Awaitable[None]] | None = None,
        on_wait: Callable[[str], Awaitable[None]] | None = None,
        command_registrar: Callable[[CommandTree], int] | None = None,
    ) -> None:
        self._token = token
        self._on_message = on_message
        self._logger = logger
        self._on_cancel = on_cancel
        self._on_permission = on_permission
        self._on_wait = on_wait
        self._command_registrar = command_registrar
        self._client: discord.Client | None = None
        self._commands: CommandTree | None = None
        self._task: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()
        self._views: dict[str, Any] = {}

    @property
    def bot_id(self) -> str:
        """Return the connected bot's user ID, or an empty string."""

        if self._client and self._client.user:
            return str(self._client.user.id)
        return ""

    @property
    def commands(self) -> CommandTree | None:
        """Return the command tree, or None when no registrar was supplied."""

        return self._commands

    async def deploy_commands(self, guild_id: str | int | None = None) -> int:
        """Publish slash commands globally or to one guild."""

        if self._commands is None:
            raise DiscordAdapterError("Command tree is not available")
        return await self._commands.deploy(guild_id)

    async def undeploy_commands(self, guild_id: str | int | None = None) -> int:
        """Remove published slash commands globally or from one guild."""

        if self._commands is None:
            raise DiscordAdapterError("Command tree is not available")
        return await self._commands.undeploy(guild_id)

    async def start(self) -> None:
        """Connect the Discord bot and wait until it is ready."""

        intents = discord.Intents.default()
        intents.message_content = True
        self._client = discord.Client(intents=intents)
        if self._command_registrar is not None:
            self._commands = CommandTree(client=self._client)
            self._command_registrar(self._commands)
        self._client.event(self.on_ready)
        self._client.event(self.on_message)
        self._task = asyncio.create_task(self._client.start(self._token))
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=30)
        except asyncio.TimeoutError as exc:
            raise DiscordAdapterError("Discord client did not become ready") from exc

    async def stop(self) -> None:
        """Close the Discord client and wait for the task to finish."""

        if self._client:
            await self._client.close()
        if self._task:
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._logger.info("Discord adapter stopped")

    async def send_message(self, channel_id: str, content: str) -> None:
        """Send a text message to a Discord channel."""

        if not self._client:
            raise DiscordAdapterError("Discord adapter is not started")
        try:
            channel = await self._client.fetch_channel(int(channel_id))
            await channel.send(content)
        except Exception as exc:
            raise DiscordAdapterError(
                f"could not send Discord message: {exc}"
            ) from exc

    async def create_thread(
        self, channel_id: str, message_id: str, name: str
    ) -> str:
        """Create a thread on a message and return its ID."""

        if not self._client:
            raise DiscordAdapterError("Discord adapter is not started")
        try:
            channel = await self._client.fetch_channel(int(channel_id))
            message = await channel.fetch_message(int(message_id))
            thread = await message.create_thread(name=name)
            return str(thread.id)
        except Exception as exc:
            raise DiscordAdapterError(
                f"could not create Discord thread: {exc}"
            ) from exc

    async def add_reaction(
        self, channel_id: str, message_id: str, emoji: str
    ) -> None:
        """Add an emoji reaction to a Discord message."""

        if not self._client:
            return
        try:
            channel = await self._client.fetch_channel(int(channel_id))
            message = await channel.fetch_message(int(message_id))
            await message.add_reaction(emoji)
        except Exception as exc:
            self._logger.warning("Could not add reaction: %s", exc)

    async def remove_reaction(
        self, channel_id: str, message_id: str, emoji: str
    ) -> None:
        """Remove the bot's emoji reaction from a Discord message."""

        if not self._client:
            return
        try:
            channel = await self._client.fetch_channel(int(channel_id))
            message = await channel.fetch_message(int(message_id))
            await message.remove_reaction(emoji, self._client.user)
        except Exception as exc:
            self._logger.warning("Could not remove reaction: %s", exc)

    @staticmethod
    def _build_embed(state: ActivityState) -> Any:
        """Render an activity state as a Discord embed."""

        description = (
            f"**Inquiry : ** {state.prompt}" if state.prompt else "**Inquiry : **"
        )
        embed = discord.Embed(
            title=state.title,
            description=description,
            color=0x00A8A8 if state.is_running else 0x808080,
        )
        embed.add_field(
            name="🤖 Model", value=state.model or "-", inline=True
        )
        embed.add_field(
            name="⚡ Effort", value=state.effort or "-", inline=True
        )
        embed.add_field(
            name="⏱️ Elapsed", value=f"{state.elapsed_seconds}s", inline=True
        )
        embed.set_footer(
            text=f"🌿 {state.branch or '-'} · 🤖 {state.model or '-'}"
        )
        log_text = "\n".join(state.logs) if state.logs else "(no logs yet)"
        embed.add_field(
            name="📋 Latest logs",
            value=f"```\n{log_text}\n```",
            inline=False,
        )
        if state.permission:
            permission = state.permission
            options = "\n".join(
                f"• **{choice.label}** - {choice.description}"
                for choice in permission.choices
            )
            embed.add_field(
                name="⚠️ Permission Required",
                value=f"{permission.summary}\n{options}",
                inline=False,
            )
        return embed

    def _make_view(self, state: ActivityState) -> Any:
        """Build the action buttons for a running card."""

        if not state.is_running or not self._on_cancel:
            return None

        view = discord.ui.View(timeout=None)
        permission = state.permission
        if permission and self._on_permission:
            for choice in permission.choices:
                button = discord.ui.Button(
                    label=choice.label,
                    style=discord.ButtonStyle.primary,
                    custom_id=(
                        f"perm:{state.key}:{permission.request_id}:{choice.decision}"
                    ),
                )

                async def permission_callback(
                    interaction: Any,
                    request_id=permission.request_id,
                    decision=choice.decision,
                ) -> None:
                    await interaction.response.defer()
                    await self._on_permission(state.key, request_id, decision)

                button.callback = permission_callback
                view.add_item(button)
            if self._on_wait:
                wait_button = discord.ui.Button(
                    label="Write it myself",
                    style=discord.ButtonStyle.secondary,
                    custom_id=f"wait:{state.key}",
                )

                async def wait_callback(interaction: Any) -> None:
                    await interaction.response.defer()
                    await self._on_wait(state.key)

                wait_button.callback = wait_callback
                view.add_item(wait_button)

        cancel_button = discord.ui.Button(
            label="Cancel",
            style=discord.ButtonStyle.danger,
            custom_id=f"cancel:{state.key}",
        )

        async def cancel_callback(interaction: Any) -> None:
            await interaction.response.defer()
            await self._on_cancel(state.key)

        cancel_button.callback = cancel_callback
        view.add_item(cancel_button)
        return view

    async def create_activity_card(
        self, channel_id: str, state: ActivityState
    ) -> str:
        """Post a live activity card with a cancel button."""

        if not self._client:
            raise DiscordAdapterError("Discord adapter is not started")
        try:
            channel = await self._client.fetch_channel(int(channel_id))
            view = self._make_view(state)
            message = await channel.send(
                embed=self._build_embed(state), view=view
            )
            if view is not None:
                self._views[str(message.id)] = view
            return str(message.id)
        except Exception as exc:
            raise DiscordAdapterError(
                f"could not create activity card: {exc}"
            ) from exc

    @staticmethod
    def _render_text(state: ActivityState) -> str:
        """Render a card state as plain text for a fallback message."""

        lines = [
            state.title,
            f"Inquiry : {state.prompt}" if state.prompt else "Inquiry :",
            f"Branch : {state.branch or '-'}",
            f"Model : {state.model or '-'}",
            f"Effort : {state.effort or '-'}",
            f"Elapsed : {state.elapsed_seconds}s",
        ]
        if state.logs:
            lines.append("Latest logs:")
            lines.extend(state.logs)
        if state.permission:
            lines.append(f"Permission required: {state.permission.summary}")
        return "\n".join(lines)

    async def edit_activity_card(
        self, channel_id: str, card_id: str, state: ActivityState
    ) -> None:
        """Edit a card to a new state and drop stale views."""

        if not self._client:
            return
        try:
            channel = await self._client.fetch_channel(int(channel_id))
            message = await channel.fetch_message(int(card_id))
            view = self._views.pop(card_id, None)
            if view is not None and not state.is_running:
                view.stop()
            await message.edit(
                embed=self._build_embed(state),
                view=self._make_view(state),
            )
        except Exception as exc:
            self._logger.warning("Could not edit activity card: %s", exc)
            try:
                await self.send_message(channel_id, self._render_text(state))
            except Exception as send_exc:
                self._logger.warning(
                    "Could not repost activity card: %s", send_exc
                )

    @asynccontextmanager
    async def typing(self, channel_id: str) -> AsyncIterator[None]:
        """Show a typing indicator while processing a request."""

        if not self._client:
            yield
            return
        channel = await self._client.fetch_channel(int(channel_id))
        async with channel.typing():
            yield

    async def on_ready(self) -> None:
        """Mark the adapter ready once Discord connects."""

        self._ready.set()
        self._logger.info("Discord adapter connected as %s", self._client.user)

    async def _thread_history(self, raw: Any, is_thread: bool) -> tuple[str, ...]:
        """Read recent prior messages when the trigger is inside a thread."""

        if not is_thread:
            return ()
        history_method = getattr(raw.channel, "history", None)
        if history_method is None:
            return ()
        lines: list[str] = []
        try:
            async for prior in history_method(limit=THREAD_HISTORY_LIMIT):
                if str(prior.id) == str(raw.id):
                    continue
                author = getattr(prior.author, "name", str(prior.author.id))
                content = str(getattr(prior, "content", "")).strip()
                if not content:
                    continue
                lines.append(f"{author}: {content}")
        except Exception as exc:
            self._logger.warning("Could not read thread history: %s", exc)
            return ()
        return tuple(reversed(lines))

    async def on_message(self, raw: Any) -> None:
        """Convert a raw Discord message into the internal model."""

        if getattr(raw.author, "bot", False):
            return
        is_thread = isinstance(raw.channel, discord.Thread)
        history = await self._thread_history(raw, is_thread)
        message = Message(
            message_id=str(raw.id),
            author_id=str(raw.author.id),
            channel_id=str(raw.channel.id),
            content=str(raw.content),
            is_dm=isinstance(raw.channel, discord.DMChannel),
            mentions_bot=self.bot_id in {str(user.id) for user in raw.mentions},
            bot_id=self.bot_id,
            thread_id=str(raw.channel.id) if is_thread else None,
            history=history,
        )
        try:
            await self._on_message(message)
        except Exception as exc:
            self._logger.error(
                "Discord message handler failed: %s", truncate_for_log(str(exc))
            )
