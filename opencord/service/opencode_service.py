"""OpenCode execution orchestration and session management."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from opencord.client.base_adapter import OpenCodeExecutor
from opencord.common.common_constants import (
    FALLBACK_REPLY_TEXT,
    NO_REPLY_TEXT,
)
from opencord.common.activity_feed import extract_activity
from opencord.common.permission_feed import parse_permission
from opencord.common.common_helpers import ensure_directory, harden_permissions
from opencord.common.exceptions import ExecutionError
from opencord.configuration.config_reader import OpenCodeConfig
from opencord.models.request import ModelRef
from opencord.models.response import ExecutionResponse


class SessionStore:
    """Persist the session ID associated with each conversation key."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        self._data: dict[str, str] = self._load()
        self._lock = asyncio.Lock()

    def _load(self) -> dict[str, str]:
        """Read the session map, tolerating missing or invalid files."""

        if not self.path.exists():
            return {}
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    async def get(self, key: str) -> str | None:
        """Return the stored session ID for a key."""

        async with self._lock:
            return self._data.get(key)

    async def set(self, key: str, session_id: str) -> None:
        """Store and persist a session ID atomically."""

        async with self._lock:
            self._data[key] = session_id
            ensure_directory(self.path.parent)
            harden_permissions(self.path.parent, is_dir=True)
            temporary = self.path.with_name(self.path.name + ".tmp")
            temporary.write_text(
                json.dumps(self._data, indent=2), encoding="utf-8"
            )
            os.replace(temporary, self.path)
            harden_permissions(self.path, is_dir=False)


class OpenCodeService:
    """Create sessions, send prompts, and select fallback models."""

    def __init__(
        self,
        executor: OpenCodeExecutor,
        config: OpenCodeConfig,
        logger: logging.Logger,
        store: SessionStore | None = None,
    ) -> None:
        self._executor = executor
        self._config = config
        self._logger = logger
        self._store = store or SessionStore("sessions.json")
        self._locks: dict[str, asyncio.Lock] = {}
        self._cancelled: set[str] = set()
        self._waiting: set[str] = set()

    async def recent_activity(self, key: str, limit: int = 5) -> list[str]:
        """Return recent tool/thinking lines for the current turn only."""

        session_id = await self._current_session(key)
        if not session_id:
            return []
        result = await self._executor.execute(
            "GET", f"/api/session/{session_id}/message"
        )
        if not result.success or not isinstance(result.data, list):
            return []
        return extract_activity(self._current_turn(result.data), limit)

    @staticmethod
    def _current_turn(messages: list[Any]) -> list[Any]:
        """Return the messages newer than the latest user prompt.

        OpenCode returns session messages newest-first and keeps one session
        per conversation across turns. Reading the whole history would replay
        tool calls from earlier turns on the live card.
        """

        for index, item in enumerate(messages):
            if isinstance(item, dict) and item.get("type") == "user":
                return list(messages[:index])
        return []

    async def pending_permission(self, key: str) -> Any:
        """Return the raw pending permission data for a session."""

        session_id = await self._current_session(key)
        if not session_id:
            return None
        result = await self._executor.execute(
            "GET", f"/api/session/{session_id}/permission"
        )
        if not result.success:
            return None
        return result.data

    async def reply_permission(
        self, key: str, request_id: str, decision: str
    ) -> bool:
        """Reply to a pending permission request."""

        session_id = await self._current_session(key)
        if not session_id:
            return False
        result = await self._executor.execute(
            "POST",
            f"/api/session/{session_id}/permission/{request_id}/reply",
            {"decision": decision},
        )
        self._logger.info(
            "Permission %s replied with %s: %s", request_id, decision, result.success
        )
        return result.success

    async def mark_cancelled(self, key: str) -> None:
        """Record that a run was cancelled by the user."""

        self._cancelled.add(key)

    async def clear_cancel(self, key: str) -> None:
        """Clear cancellation and waiting flags before a new run."""

        self._cancelled.discard(key)
        self._waiting.discard(key)

    async def mark_waiting(self, key: str) -> None:
        """Record that the user chose to write the action themselves."""

        self._waiting.add(key)
        session_id = await self._current_session(key)
        if session_id:
            await self._executor.execute(
                "POST", f"/api/session/{session_id}/interrupt"
            )

    async def is_waiting(self, key: str) -> bool:
        """Return True when the run is waiting for user confirmation."""

        return key in self._waiting

    async def is_cancelled(self, key: str) -> bool:
        """Return True when the run was cancelled."""

        return key in self._cancelled

    async def cancel(self, key: str) -> bool:
        """Interrupt the active OpenCode run for a conversation key."""

        await self.mark_cancelled(key)
        session_id = await self._current_session(key)
        if not session_id:
            return False
        result = await self._executor.execute(
            "POST", f"/api/session/{session_id}/interrupt"
        )
        self._logger.info("Interrupt sent for %s: %s", key, result.success)
        return result.success

    async def process(self, key: str, text: str) -> ExecutionResponse:
        """Run one conversation with per-key isolation."""

        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            return await self._process_unlocked(key, text)

    async def _process_unlocked(self, key: str, text: str) -> ExecutionResponse:
        """Run a prompt in a persisted session, falling back when needed."""

        session_id = await self._current_session(key)
        primary = self._config.primary_model
        if not session_id:
            session_id = await self._create_session(primary)
            await self._save_session(key, session_id)
        try:
            result = await self._run_in_session(session_id, text)
            if not result.failed:
                return result
        except ExecutionError as exc:
            self._logger.warning("Primary execution failed: %s", exc)

        self._logger.info(
            "Using fallback model %s/%s",
            self._config.fallback_model.provider_id,
            self._config.fallback_model.model_id,
        )
        fallback = self._config.fallback_model
        fallback_session = await self._create_session(fallback)
        await self._save_session(key, fallback_session)
        try:
            response = await self._run_in_session(fallback_session, text)
            fallback_text = (
                FALLBACK_REPLY_TEXT
                if response.failed and not response.text.strip()
                else response.text
            )
            return ExecutionResponse(
                session_id=response.session_id,
                text=fallback_text,
                failed=response.failed,
                model_used=self._model_name(fallback),
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                cost=response.cost,
            )
        except ExecutionError as exc:
            self._logger.error("Fallback execution failed: %s", exc)
            return ExecutionResponse(
                session_id=fallback_session,
                text=FALLBACK_REPLY_TEXT,
                failed=True,
                model_used=self._model_name(fallback),
            )
        return response

    async def _current_session(self, key: str) -> str | None:
        """Return a stored session ID when persistence is enabled."""

        if not self._config.session_persistence:
            return None
        return await self._store.get(key)

    async def _save_session(self, key: str, session_id: str) -> None:
        """Persist a session ID when configured to do so."""

        if self._config.session_persistence:
            await self._store.set(key, session_id)

    async def _create_session(self, model: ModelRef) -> str:
        """Create a new OpenCode session for the configured directory."""

        result = await self._executor.execute(
            "POST",
            "/api/session",
            {
                "location": {"directory": self._config.working_directory},
                "model": model.to_payload(),
            },
        )
        if not result.success or not isinstance(result.data, dict):
            raise ExecutionError(f"cannot create session: {result.error}")
        session_id = result.data.get("id")
        if not session_id:
            raise ExecutionError("session create response has no id")
        return str(session_id)

    async def _run_in_session(
        self, session_id: str, text: str
    ) -> ExecutionResponse:
        """Send a prompt and wait for the assistant reply."""

        prompt = await self._executor.execute(
            "POST", f"/api/session/{session_id}/prompt", {"text": text}
        )
        if not prompt.success or not isinstance(prompt.data, dict):
            raise ExecutionError(f"cannot send prompt: {prompt.error}")
        user_id = prompt.data.get("id")
        if not user_id:
            raise ExecutionError("prompt response has no message id")
        reply, failed, usage = await self._wait_reply(session_id, str(user_id))
        text = reply or (FALLBACK_REPLY_TEXT if failed else NO_REPLY_TEXT)
        return ExecutionResponse(
            session_id=session_id,
            text=text,
            failed=failed,
            model_used=self._model_name(self._config.primary_model),
            input_tokens=usage[0],
            output_tokens=usage[1],
            cost=usage[2],
        )

    async def _wait_reply(
        self, session_id: str, user_id: str
    ) -> tuple[str, bool, tuple[int, int, float]]:
        """Poll session messages until the current turn reaches idle."""

        deadline = asyncio.get_running_loop().time() + self._config.timeout
        while asyncio.get_running_loop().time() < deadline:
            result = await self._executor.execute(
                "GET", f"/api/session/{session_id}/message"
            )
            if result.success and isinstance(result.data, list):
                messages = list(reversed(result.data))
                start = next(
                    (
                        index
                        for index, item in enumerate(messages)
                        if str(item.get("id")) == user_id
                    ),
                    None,
                )
                if start is not None:
                    after = messages[start + 1 :]
                    idle = [item for item in after if item.get("type") == "idle"]
                    if idle:
                        reply, failed, usage = self._extract_reply(after, idle[-1])
                        if failed:
                            error = idle[-1].get("error")
                            reason = (
                                error.get("message", "")
                                if isinstance(error, dict)
                                else str(error or "unknown")
                            )
                            self._logger.warning(
                                "Session %s turn failed: %s", session_id, reason
                            )
                        return reply, failed, usage
            await asyncio.sleep(self._config.api_retry_interval)
        raise ExecutionError("session did not finish before timeout")

    @staticmethod
    def _extract_reply(
        messages: list[dict[str, Any]], idle: dict[str, Any]
    ) -> tuple[str, bool, tuple[int, int, float]]:
        """Collect assistant text, detect a failure, and read token usage."""

        failed = idle.get("outcome") == "failed"
        parts: list[str] = []
        for item in messages:
            if item.get("type") != "assistant":
                continue
            if item.get("finish") == "error" or item.get("error"):
                failed = True
            for content in item.get("content", []):
                if content.get("type") == "text":
                    parts.append(str(content.get("text", "")))
        usage = OpenCodeService._extract_usage(messages, idle)
        return "\n\n".join(parts).strip(), failed, usage

    @staticmethod
    def _extract_usage(
        messages: list[dict[str, Any]], idle: dict[str, Any]
    ) -> tuple[int, int, float]:
        """Sum token counts and cost across one turn's records."""

        input_tokens = 0
        output_tokens = 0
        cost = 0.0
        records = list(messages)
        if not any(item is idle for item in records):
            records.append(idle)
        for item in records:
            if not isinstance(item, dict):
                continue
            tokens = item.get("tokens")
            if isinstance(tokens, dict):
                input_tokens += OpenCodeService._as_int(tokens.get("input"))
                output_tokens += OpenCodeService._as_int(tokens.get("output"))
            cost += OpenCodeService._as_float(item.get("cost"))
        return input_tokens, output_tokens, cost

    @staticmethod
    def _as_int(value: Any) -> int:
        """Convert a token count to int, defaulting to zero."""

        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _as_float(value: Any) -> float:
        """Convert a cost value to float, defaulting to zero."""

        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _model_name(model: ModelRef) -> str:
        """Return a readable model label."""

        return f"{model.provider_id}/{model.model_id}"
