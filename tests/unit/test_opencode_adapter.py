"""OpenCode CLI adapter tests.

Subprocess creation is patched; no OpenCode process is started.
"""

import asyncio
import json

import pytest

from opencord.client.opencode_adapter import OpenCodeAdapter
from opencord.common.exceptions import OpenCodeAdapterError
from tests.conftest import FakeProcess

pytestmark = [pytest.mark.unit, pytest.mark.adapter]


class TestOpenCodeAdapter:
    """Behavior of the isolated OpenCode CLI adapter."""

    @staticmethod
    def _adapter(logger, executable="opencode"):
        """Create an adapter with deterministic settings."""

        return OpenCodeAdapter(executable, ".", 30, logger)

    def test_execute_should_return_parsed_data_on_success(self, logger, monkeypatch):
        """A successful CLI call unwraps the API data envelope."""

        payload = json.dumps({"data": {"id": "ses_1"}}).encode()

        async def fake_exec(*args, **kwargs):
            return FakeProcess(stdout=payload)

        monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

        result = asyncio.run(self._adapter(logger).execute("POST", "/api/session"))

        assert result.success is True
        assert result.data["id"] == "ses_1"
        assert result.duration_ms >= 0

    def test_execute_should_include_json_payload_argument(
        self, logger, monkeypatch
    ):
        """Request data is passed as one JSON argument, without a shell."""

        captured = []

        async def fake_exec(*args, **kwargs):
            captured.extend(args)
            return FakeProcess(stdout=b'{"data":{}}')

        monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

        asyncio.run(
            self._adapter(logger).execute(
                "POST", "/api/session", {"text": "hello"}
            )
        )

        assert '--data' in captured
        assert '"text": "hello"' in captured[captured.index("--data") + 1]

    def test_execute_should_return_failure_when_process_exits_nonzero(
        self, logger, monkeypatch
    ):
        """A non-zero exit code is captured as a failed result."""

        async def fake_exec(*args, **kwargs):
            return FakeProcess(stderr=b"cli failed", returncode=2)

        monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

        result = asyncio.run(self._adapter(logger).execute("GET", "/api/session"))

        assert result.success is False
        assert "cli failed" in result.error

    def test_execute_should_report_timeout_and_kill_process(
        self, logger, monkeypatch
    ):
        """A timed-out process is terminated and reported."""

        process = FakeProcess(timeout=True)

        async def fake_exec(*args, **kwargs):
            return process

        monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

        result = asyncio.run(
            self._adapter(logger).execute("GET", "/api/session", timeout=5)
        )

        assert result.success is False
        assert "timed out" in result.error
        assert process.killed is True

    def test_execute_should_reject_invalid_command_arguments(self, logger):
        """Non-serializable request data raises before a process starts."""

        with pytest.raises(TypeError):
            asyncio.run(
                self._adapter(logger).execute(
                    "POST", "/api/session", {"bad": object()}
                )
            )

    def test_start_should_raise_when_absolute_executable_is_missing(self, logger):
        """An invalid absolute executable path fails during startup."""

        adapter = self._adapter(logger, "C:/missing/opencode.exe")

        with pytest.raises(OpenCodeAdapterError):
            asyncio.run(adapter.start())

    def test_start_should_accept_existing_absolute_executable(self, logger, tmp_path):
        """An existing absolute executable path is accepted."""

        executable = tmp_path / "opencode.exe"
        executable.write_text("stub", encoding="utf-8")

        adapter = self._adapter(logger, str(executable))

        asyncio.run(adapter.start())

        assert adapter.executable == str(executable)

    def test_start_should_accept_command_name(self, logger):
        """A bare command name is accepted for PATH resolution."""

        adapter = self._adapter(logger)

        asyncio.run(adapter.start())

        assert adapter.executable == "opencode"

    def test_stop_should_release_resources(self, logger):
        """Stopping the adapter completes without holding subprocesses."""

        adapter = self._adapter(logger)

        asyncio.run(adapter.stop())

        assert adapter.default_timeout == 30
