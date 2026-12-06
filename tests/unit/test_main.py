"""CLI entry point and public gateway alias tests."""

import asyncio
import runpy

import pytest

from opencord.common.exceptions import ConfigurationError
from opencord.service.gateway_service import GatewayService

pytestmark = [pytest.mark.unit]


class FakeConsole:
    """Collect styled console output without writing to a terminal."""

    def __init__(self):
        self.messages = []

    def print(self, message, style=None):
        """Record printed text and its style."""

        self.messages.append((str(message), style))


def test_gateway_alias_should_export_gateway_service():
    """The public gateway module re-exports GatewayService."""

    from opencord.gateway import GatewayService as Alias

    assert Alias is GatewayService


def test_print_startup_should_display_banner_and_version(monkeypatch):
    """The startup banner identifies the product and version."""

    import opencord.main as main_module

    console = FakeConsole()

    main_module._print_startup(console, "9.9.9")

    joined = "\n".join(text for text, _ in console.messages)
    assert "OpenCord" in joined
    assert "9.9.9" in joined
    assert "Initializing configuration" in joined


def test_main_should_exit_when_configuration_is_invalid(monkeypatch):
    """Configuration failures end with a non-zero exit code."""

    import opencord.main as main_module

    def fail_load(self):
        raise ConfigurationError("bad config")

    monkeypatch.setattr(main_module, "load_dotenv", lambda: None)
    monkeypatch.setattr(main_module.ConfigReader, "load", fail_load)
    monkeypatch.setattr(main_module, "Console", FakeConsole)

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 2


def test_module_entry_should_call_main(monkeypatch):
    """``python -m opencord`` dispatches to the main function."""

    import opencord.main as main_module

    called = []
    monkeypatch.setattr(main_module, "main", lambda: called.append(True))

    runpy.run_module("opencord.__main__", run_name="__main__")

    assert called == [True]


def test_run_should_start_and_stop_gateway(config, logger, monkeypatch):
    """The async runner starts the gateway and stops it after the wait event."""

    import opencord.main as main_module

    calls = []

    class ImmediateEvent:
        """Event whose wait returns immediately."""

        def set(self):
            calls.append("set")

        async def wait(self):
            calls.append("wait")

    async def fake_start(self):
        calls.append("start")

    async def fake_stop(self):
        calls.append("stop")

    monkeypatch.setattr(main_module.asyncio, "Event", ImmediateEvent)
    monkeypatch.setattr(main_module.GatewayService, "start", fake_start)
    monkeypatch.setattr(main_module.GatewayService, "stop", fake_stop)

    asyncio.run(main_module._run(config, logger))

    assert calls == ["start", "wait", "stop"]


def test_main_should_finish_cleanly_with_valid_config(config, logger, monkeypatch):
    """A valid configuration reaches the success message and exits zero."""

    import opencord.main as main_module

    console = FakeConsole()

    def consume(coroutine):
        coroutine.close()

    monkeypatch.setattr(main_module, "load_dotenv", lambda: None)
    monkeypatch.setattr(main_module.ConfigReader, "load", lambda self: config)
    monkeypatch.setattr(main_module, "configure_logging", lambda **kwargs: logger)
    monkeypatch.setattr(main_module, "Console", lambda: console)
    monkeypatch.setattr(main_module.asyncio, "run", consume)

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 0
    assert any("stopped cleanly" in text for text, _ in console.messages)
