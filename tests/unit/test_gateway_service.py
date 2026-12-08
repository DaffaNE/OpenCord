"""Gateway lifecycle and dependency wiring tests."""

import asyncio

import pytest

from opencord.client.discord_adapter import DiscordAdapter
from opencord.client.opencode_adapter import OpenCodeAdapter
from opencord.service.gateway_service import GatewayService

pytestmark = [pytest.mark.unit, pytest.mark.gateway]


async def _noop():
    """Async no-op used to patch adapter lifecycle methods."""

    return None


class TestGatewayService:
    """Startup, shutdown, and adapter delegation."""

    def test_initialize_should_create_adapters_and_services(self, config, logger):
        """Initialization wires concrete adapters and the Discord service."""

        gateway = GatewayService(config, logger)

        asyncio.run(gateway.initialize())

        assert isinstance(gateway.opencode_adapter, OpenCodeAdapter)
        assert isinstance(gateway.discord_adapter, DiscordAdapter)
        assert gateway.discord_service is not None

    def test_initialize_should_create_state_and_access_services(self, config, logger):
        """Initialization loads state and shares the allowlist service."""

        gateway = GatewayService(config, logger)

        asyncio.run(gateway.initialize())

        assert gateway.state_store is not None
        assert gateway.state_store.is_loaded is True
        assert gateway.access_service is not None
        assert gateway.discord_service._access is gateway.access_service

    def test_register_commands_should_add_allow_group(self, config, logger):
        """The gateway registers the allow group on the command tree."""

        added = []

        class FakeTree:
            """Minimal command tree recorder."""

            def add_command(self, command):
                added.append(command)

        gateway = GatewayService(config, logger)
        asyncio.run(gateway.initialize())

        count = gateway._register_commands(FakeTree())

        assert count == 1
        assert added[0].name == "allow"

    def test_start_and_stop_should_toggle_running_state(
        self, config, logger, monkeypatch
    ):
        """Starting and stopping flips the running flag without real connections."""

        monkeypatch.setattr(DiscordAdapter, "start", lambda self: _noop())
        monkeypatch.setattr(DiscordAdapter, "stop", lambda self: _noop())
        monkeypatch.setattr(OpenCodeAdapter, "start", lambda self: _noop())
        monkeypatch.setattr(OpenCodeAdapter, "stop", lambda self: _noop())
        gateway = GatewayService(config, logger)

        async def scenario():
            await gateway.start()
            assert gateway.is_running is True
            await gateway.stop()
            assert gateway.is_running is False

        asyncio.run(scenario())

    def test_send_message_should_delegate_to_discord_adapter(
        self, config, logger, monkeypatch
    ):
        """Service sends are forwarded to the adapter after initialization."""

        calls = []

        async def fake_send(self, channel_id, content):
            calls.append((channel_id, content))

        monkeypatch.setattr(DiscordAdapter, "send_message", fake_send)
        gateway = GatewayService(config, logger)

        asyncio.run(gateway.initialize())
        asyncio.run(gateway.send_message("1", "hello"))

        assert calls == [("1", "hello")]

    def test_send_message_should_raise_when_adapter_missing(self, config, logger):
        """Sending before initialization is rejected."""

        gateway = GatewayService(config, logger)

        with pytest.raises(RuntimeError):
            asyncio.run(gateway.send_message("1", "hello"))

    def test_typing_should_delegate_to_adapter(self, config, logger):
        """Typing requests are forwarded to the Discord adapter."""

        gateway = GatewayService(config, logger)

        asyncio.run(gateway.initialize())

        context = gateway.typing("1")

        assert context is not None

    def test_typing_should_raise_when_adapter_missing(self, config, logger):
        """Typing before initialization is rejected."""

        gateway = GatewayService(config, logger)

        with pytest.raises(RuntimeError):
            gateway.typing("1")

    def test_stop_without_initialize_should_be_safe(self, config, logger):
        """Stopping an uninitialized gateway does not raise."""

        gateway = GatewayService(config, logger)

        asyncio.run(gateway.stop())

        assert gateway.is_running is False
