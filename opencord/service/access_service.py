"""Allowlist management backed by the shared state store."""

from __future__ import annotations

import logging

from opencord.common.common_helpers import is_snowflake
from opencord.common.exceptions import ServiceError
from opencord.service.state_store import StateStore

ALLOWED_USERS_SECTION = "allowed_users"


class AccessService:
    """Resolve, extend, and shrink the set of users who may use the bot.

    A stored allowlist wins over the environment value. When both are empty the
    bot is open to every user, which keeps the first-run behaviour unchanged.
    """

    def __init__(
        self,
        store: StateStore,
        fallback: frozenset[str] = frozenset(),
        logger: logging.Logger | None = None,
    ) -> None:
        self._store = store
        self._fallback = frozenset(fallback)
        self._logger = logger or logging.getLogger(__name__)

    async def allowed_users(self) -> tuple[str, ...]:
        """Return the effective allowlist, sorted for stable output."""

        stored = await self._stored_users()
        if stored:
            return tuple(sorted(stored))
        return tuple(sorted(self._fallback))

    async def is_allowed(self, user_id: str) -> bool:
        """Return True when the user may use the bot."""

        effective = await self.allowed_users()
        if not effective:
            return True
        return str(user_id) in effective

    async def add(self, user_id: str) -> bool:
        """Add a user to the stored allowlist. False when already present."""

        cleaned = self._validate(user_id)
        effective = list(await self._effective_users())
        if cleaned in effective:
            return False
        effective.append(cleaned)
        await self._store.set_section(ALLOWED_USERS_SECTION, effective)
        self._logger.info("Allowed user %s", cleaned)
        return True

    async def remove(self, user_id: str) -> bool:
        """Remove a user. The last remaining user cannot be removed."""

        cleaned = self._validate(user_id)
        effective = list(await self._effective_users())
        if cleaned not in effective:
            raise ServiceError(f"{cleaned} is not in the allowlist.")
        if len(effective) <= 1:
            raise ServiceError(
                "Cannot remove the last allowed user. Add another user first."
            )
        effective.remove(cleaned)
        await self._store.set_section(ALLOWED_USERS_SECTION, effective)
        self._logger.info("Removed allowed user %s", cleaned)
        return True

    async def _stored_users(self) -> list[str]:
        """Return the allowlist saved in the state store."""

        raw = await self._store.get_section(ALLOWED_USERS_SECTION)
        if not isinstance(raw, list):
            return []
        return [str(value) for value in raw]

    async def _effective_users(self) -> tuple[str, ...]:
        """Return the stored list, or the environment fallback when empty."""

        stored = await self._stored_users()
        if stored:
            return tuple(stored)
        return tuple(sorted(self._fallback))

    @staticmethod
    def _validate(user_id: str) -> str:
        """Return a trimmed Discord ID or raise a clear error."""

        cleaned = str(user_id).strip()
        if not is_snowflake(cleaned):
            raise ServiceError(
                f"{cleaned!r} is not a Discord user ID. "
                "Enable Developer Mode in Discord and copy the user ID."
            )
        return cleaned
