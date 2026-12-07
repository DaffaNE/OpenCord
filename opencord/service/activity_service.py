"""Live activity card lifecycle management."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from opencord.client.base_adapter import DiscordSender
from opencord.common.common_constants import ACTIVITY_LOG_LIMIT
from opencord.common.common_helpers import current_branch
from opencord.common.permission_feed import parse_permission
from opencord.models.activity import ActivityState, ActivityStatus


class ActivityMonitor:
    """Post and periodically refresh a live activity card.

    A single monitor can track several concurrent operations. Each operation
    is identified by its session key so card state never leaks between runs.
    """

    def __init__(
        self,
        sender: DiscordSender,
        logger: logging.Logger,
        get_logs: Callable[[str, int], list[str]],
        refresh_seconds: int,
        effort: str,
        clear_logs: Callable[[str], None] | None = None,
        get_activity: Callable[[str, int], Any] | None = None,
        get_permission: Callable[[str], Any] | None = None,
        working_directory: str = "",
    ) -> None:
        self._sender = sender
        self._logger = logger
        self._get_logs = get_logs
        self._clear_logs = clear_logs
        self._get_activity = get_activity
        self._get_permission = get_permission
        self._refresh_seconds = refresh_seconds
        self._effort = effort
        self._working_directory = working_directory
        self._states: dict[str, ActivityState] = {}
        self._started: dict[str, float] = {}
        self._cards: dict[str, str] = {}
        self._channels: dict[str, str] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    async def start(
        self,
        channel_id: str,
        key: str,
        prompt: str,
        model: str,
    ) -> str:
        """Post the initial card and begin the refresh loop."""

        self._channels[key] = channel_id
        self._started[key] = time.monotonic()
        branch = ""
        if self._working_directory:
            branch = await asyncio.to_thread(
                current_branch, self._working_directory
            )
        state = ActivityState(
            key=key,
            prompt=prompt,
            status="running",
            model=model,
            effort=self._effort,
            elapsed_seconds=0,
            logs=(),
            branch=branch,
        )
        self._states[key] = state
        card_id = await self._sender.create_activity_card(channel_id, state)
        self._cards[key] = card_id
        self._tasks[key] = asyncio.create_task(self._refresh(key))
        return card_id

    def clear_logs(self, key: str) -> None:
        """Drop old log records before a new run."""

        if self._clear_logs:
            self._clear_logs(key)

    async def _activity_lines(self, key: str) -> tuple[str, ...]:
        """Read OpenCode activity, falling back to local log lines."""

        if self._get_activity:
            try:
                result = self._get_activity(key, ACTIVITY_LOG_LIMIT)
                if asyncio.iscoroutine(result):
                    result = await result
                lines = result if isinstance(result, list) else []
                if lines:
                    return tuple(lines)
            except Exception as exc:
                self._logger.warning("Activity feed failed for %s: %s", key, exc)
        return tuple(self._get_logs(key, ACTIVITY_LOG_LIMIT))

    async def _permission(self, key: str) -> Any:
        """Read a pending permission request, if any."""

        if not self._get_permission:
            return None
        try:
            result = self._get_permission(key)
            if asyncio.iscoroutine(result):
                result = await result
            return parse_permission(result)
        except Exception as exc:
            self._logger.warning("Permission feed failed for %s: %s", key, exc)
            return None

    async def _snapshot(
        self, key: str, status: ActivityStatus, model: str
    ) -> ActivityState:
        """Build a fresh snapshot for a key."""

        previous = self._states[key]
        permission = await self._permission(key) if status in ("running", "waiting") else None
        return ActivityState(
            key=key,
            prompt=previous.prompt,
            status=status,
            model=model or previous.model,
            effort=self._effort,
            elapsed_seconds=max(
                0, int(time.monotonic() - self._started.get(key, time.monotonic()))
            ),
            logs=await self._activity_lines(key),
            permission=permission,
            branch=previous.branch,
        )

    async def _refresh(self, key: str) -> None:
        """Edit the card on a fixed interval while running."""

        try:
            while True:
                await asyncio.sleep(self._refresh_seconds)
                state = self._states.get(key)
                if state is None or not state.is_running:
                    return
                snapshot = await self._snapshot(key, "running", state.model)
                self._states[key] = snapshot
                await self._sender.edit_activity_card(
                    self._channels.get(key, ""),
                    self._cards.get(key, ""),
                    snapshot,
                )
        except asyncio.CancelledError:
            return
        except Exception as exc:
            self._logger.warning("Activity refresh failed for %s: %s", key, exc)

    async def finish(
        self, key: str, status: ActivityStatus, model: str = ""
    ) -> None:
        """Stop refreshing and render the final card state."""

        task = self._tasks.pop(key, None)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        if key not in self._states or key not in self._cards:
            return
        snapshot = await self._snapshot(key, status, model)
        self._states[key] = snapshot
        await self._sender.edit_activity_card(
            self._channels.get(key, ""), self._cards.get(key, ""), snapshot
        )
        self._logger.info("Activity card finished for %s: %s", key, status)
