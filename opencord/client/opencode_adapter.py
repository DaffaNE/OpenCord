"""OpenCode CLI adapter. Execution is isolated from service logic."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Any

from opencord.client.base_adapter import BaseAdapter
from opencord.common.exceptions import OpenCodeAdapterError
from opencord.models.response import ExecutionResult


class OpenCodeAdapter(BaseAdapter):
    """Run ``opencode api`` commands as child processes safely."""

    def __init__(
        self,
        executable: str,
        working_directory: str,
        default_timeout: int,
        logger: logging.Logger,
    ) -> None:
        self.executable = executable
        self.working_directory = str(Path(working_directory).expanduser())
        self.default_timeout = default_timeout
        self._logger = logger

    async def start(self) -> None:
        """Validate that the configured executable can be found."""

        if Path(self.executable).is_absolute():
            if not Path(self.executable).exists():
                raise OpenCodeAdapterError(
                    f"OpenCode executable not found: {self.executable}"
                )
        self._logger.info("OpenCode adapter ready (%s)", self.executable)

    async def stop(self) -> None:
        """No persistent child process is held by this adapter."""

        self._logger.info("OpenCode adapter stopped")

    async def execute(
        self,
        method: str,
        path: str,
        data: dict[str, Any] | None = None,
        timeout: int | None = None,
    ) -> ExecutionResult:
        """Execute one CLI API operation and return a normalized result."""

        command = [self.executable, "api", method, path]
        if data is not None:
            command.extend(["--data", json.dumps(data, ensure_ascii=False)])

        limit = timeout or self.default_timeout
        started = time.monotonic()
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=self.working_directory,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except (OSError, FileNotFoundError) as exc:
            raise OpenCodeAdapterError(f"cannot start OpenCode CLI: {exc}") from exc

        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(), timeout=limit
            )
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            return ExecutionResult(
                success=False,
                returncode=-1,
                error=f"execution timed out after {limit}s",
                duration_ms=int((time.monotonic() - started) * 1000),
            )

        out = stdout.decode("utf-8", errors="replace")
        err = stderr.decode("utf-8", errors="replace")
        duration_ms = int((time.monotonic() - started) * 1000)
        success = process.returncode == 0
        parsed: Any = None
        if success and out.strip():
            try:
                payload = json.loads(out)
                parsed = payload.get("data", payload) if isinstance(payload, dict) else payload
            except json.JSONDecodeError:
                parsed = out.strip()
        return ExecutionResult(
            success=success,
            returncode=int(process.returncode or 0),
            stdout=out,
            stderr=err,
            data=parsed,
            error="" if success else err.strip()[:400],
            duration_ms=duration_ms,
        )
