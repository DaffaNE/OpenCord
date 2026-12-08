"""Slash command tree management and command registration."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import discord

from opencord.common.exceptions import DiscordAdapterError, ServiceError
from opencord.service.access_service import AccessService

ALLOWLIST_REPLY_LIMIT = 1800
_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class CommandContext:
    """Services that slash command callbacks need."""

    access: AccessService


class CommandTree:
    """Small wrapper around ``discord.app_commands.CommandTree``.

    ``sync`` publishes the registered commands, ``deploy`` publishes them to one
    guild, and ``undeploy`` removes the published commands again.
    """

    def __init__(self, client: Any = None, tree: Any = None) -> None:
        if tree is None:
            if client is None:
                raise DiscordAdapterError(
                    "A Discord client or a command tree is required"
                )
            tree = discord.app_commands.CommandTree(client)
        self._tree = tree

    @property
    def tree(self) -> Any:
        """Return the wrapped command tree."""

        return self._tree

    def command(self, **kwargs: Any) -> Any:
        """Return the wrapped ``command`` decorator."""

        return self._tree.command(**kwargs)

    def add_command(self, command: Any) -> None:
        """Register a command or command group."""

        self._tree.add_command(command)

    def commands(self, guild_id: str | int | None = None) -> list[Any]:
        """Return the registered commands for a guild or for global use."""

        return list(self._tree.get_commands(guild=_guild(guild_id)))

    async def sync(self) -> int:
        """Publish global commands and return how many Discord accepted."""

        synced = await self._tree.sync()
        return len(synced)

    async def deploy(self, guild_id: str | int | None = None) -> int:
        """Publish commands globally, or to one guild for an instant update."""

        if guild_id is None:
            return await self.sync()
        guild = _guild(guild_id)
        self._tree.copy_global_to(guild=guild)
        synced = await self._tree.sync(guild=guild)
        return len(synced)

    async def undeploy(self, guild_id: str | int | None = None) -> int:
        """Remove published commands and return how many were removed."""

        guild = _guild(guild_id)
        removed = len(self._tree.get_commands(guild=guild))
        self._tree.clear_commands(guild=guild)
        await self._tree.sync(guild=guild)
        return removed


def _guild(guild_id: str | int | None) -> Any:
    """Return a Discord snowflake object, or None for global commands."""

    if guild_id is None or str(guild_id).strip() == "":
        return None
    try:
        return discord.Object(id=int(guild_id))
    except (TypeError, ValueError) as exc:
        raise DiscordAdapterError(f"Invalid guild ID: {guild_id!r}") from exc


def register_commands(tree: CommandTree, context: CommandContext) -> int:
    """Register every OpenCord command on a tree. Returns the count added."""

    tree.add_command(_build_allow_group(context.access))
    return 1


async def _deny(interaction: Any, text: str) -> None:
    """Send an ephemeral refusal or error reply."""

    await interaction.response.send_message(text, ephemeral=True)


async def _check_access(interaction: Any, access: AccessService) -> bool:
    """Refuse the caller unless a non-empty allowlist includes them."""

    users = await access.allowed_users()
    if not users:
        await _deny(
            interaction,
            "The allowlist is empty. Set DISCORD_ALLOWED_USERS or use the "
            "`opencord allow add` command before using /allow.",
        )
        return False
    if str(interaction.user.id) in users:
        return True
    await _deny(interaction, "You are not allowed to manage the allowlist.")
    return False


def _build_allow_group(access: AccessService) -> discord.app_commands.Group:
    """Build the ``/allow`` command group."""

    group = discord.app_commands.Group(
        name="allow",
        description="Manage who may use OpenCord.",
    )

    @group.command(name="add", description="Allow a Discord user by ID.")
    async def allow_add(interaction: discord.Interaction, user_id: str) -> None:
        if not await _check_access(interaction, access):
            return
        try:
            added = await access.add(user_id)
        except ServiceError as exc:
            await _deny(interaction, str(exc))
            return
        if added:
            text = f"Added <@{user_id.strip()}> to the allowlist."
        else:
            text = f"<@{user_id.strip()}> is already allowed."
        await _deny(interaction, text)

    @group.command(name="remove", description="Remove a user from the allowlist.")
    async def allow_remove(
        interaction: discord.Interaction, user_id: str
    ) -> None:
        if not await _check_access(interaction, access):
            return
        try:
            await access.remove(user_id)
        except ServiceError as exc:
            await _deny(interaction, str(exc))
            return
        await _deny(interaction, f"Removed <@{user_id.strip()}> from the allowlist.")

    @group.command(name="list", description="Show the effective allowlist.")
    async def allow_list(interaction: discord.Interaction) -> None:
        if not await _check_access(interaction, access):
            return
        users = await access.allowed_users()
        lines = [f"Allowed users ({len(users)}):"]
        lines.extend(f"- <@{user_id}>" for user_id in users)
        text = "\n".join(lines)
        if len(text) > ALLOWLIST_REPLY_LIMIT:
            text = text[:ALLOWLIST_REPLY_LIMIT] + "\n...(truncated)"
        await _deny(interaction, text)

    return group
