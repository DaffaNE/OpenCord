"""OpenCord command-line entry point."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import signal
import sys
from dataclasses import asdict
from typing import Any

from dotenv import load_dotenv
from rich.console import Console

from opencord.common.common_constants import APP_NAME, APP_VERSION
from opencord.common.common_helpers import apply_proxy_env
from opencord.common.logger import configure_logging, register_secret
from opencord.configuration.config_reader import ConfigReader
from opencord.service.gateway_service import GatewayService
from opencord.setup.wizard import run_wizard

BANNER = r"""

  ___                    ____              _
 / _ \ _ __   ___ _ __  / ___|___  _ __ __| |
| | | | '_ \ / _ \ '_ \| |   / _ \| '__/ _` |
| |_| | |_) |  __/ | | | |__| (_) | | | (_| |
 \___/| .__/ \___|_| |_|\____\___/|_|  \__,_|
      |_|

          OpenCord Gateway
       Discord <-> OpenCode CLI
"""


def _print_startup(console: Console, version: str) -> None:
    """Print the application banner and initialization lines."""

    console.print(BANNER.strip("\n"), style="cyan")
    console.print(f"Version {version}", style="dim")
    console.print("[INFO] Initializing configuration...", style="yellow")
    console.print("[INFO] Initializing Discord adapter...", style="yellow")
    console.print("[INFO] Initializing OpenCode adapter...", style="yellow")
    console.print("[INFO] Starting gateway...", style="yellow")


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser with every subcommand."""

    parser = argparse.ArgumentParser(
        prog="opencord",
        description="A modular Discord to OpenCode CLI gateway.",
    )
    parser.add_argument(
        "--version", action="version", version=f"{APP_NAME} {APP_VERSION}"
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("start", help="Start the gateway (default).")
    subparsers.add_parser("setup", help="Run the interactive setup wizard.")
    subparsers.add_parser(
        "config", help="Print resolved settings with secrets redacted."
    )

    for name, help_text in (
        ("deploy", "Publish slash commands to Discord."),
        ("undeploy", "Remove published slash commands."),
    ):
        sub = subparsers.add_parser(name, help=help_text)
        sub.add_argument(
            "--guild",
            default=None,
            help="Guild ID for an instant update. Defaults to DISCORD_GUILD_ID.",
        )
    return parser


async def _run(config, logger) -> None:
    """Run the gateway until an interrupt or termination signal."""

    gateway = GatewayService(config, logger)
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def request_stop() -> None:
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, request_stop)
        except (NotImplementedError, RuntimeError, ValueError):
            try:
                signal.signal(sig, lambda *_: loop.call_soon_threadsafe(request_stop))
            except (ValueError, OSError):
                pass

    await gateway.start()
    logger.info("OpenCord is running.")
    try:
        await stop_event.wait()
    finally:
        await gateway.stop()
        logger.info("Shutdown complete.")


def _load_config(console: Console):
    """Load configuration or exit with a clear message."""

    load_dotenv()
    apply_proxy_env()
    try:
        return ConfigReader(os.environ.get("OPENCORD_CONFIG") or None).load()
    except Exception as exc:
        console.print(f"[ERROR] {exc}", style="red")
        raise SystemExit(2) from exc


def _start(console: Console) -> None:
    """Load configuration and start the OpenCord gateway."""

    config = _load_config(console)
    register_secret(config.discord.bot_token)
    logger = configure_logging(
        level=config.gateway.log_level,
        log_file=config.gateway.log_file,
    )
    _print_startup(console, config.application.version or APP_VERSION)

    try:
        asyncio.run(_run(config, logger))
    except KeyboardInterrupt:
        console.print("[INFO] Interrupted.", style="yellow")
    except Exception as exc:
        logger.exception("Gateway failed: %s", exc)
        console.print(f"[ERROR] {exc}", style="red")
        raise SystemExit(1) from exc
    console.print("[SUCCESS] OpenCord stopped cleanly.", style="green")
    sys.exit(0)


def _setup(console: Console) -> None:
    """Run the interactive setup wizard."""

    try:
        result = run_wizard(echo=console.print)
    except Exception as exc:
        console.print(f"[ERROR] {exc}", style="red")
        raise SystemExit(2) from exc
    console.print(
        "[SUCCESS] Setup complete. Start the gateway with `opencord start`.",
        style="green",
    )
    console.print(f"Invite URL: {result.invite_url}", style="cyan")


def _redact(value: str) -> str:
    """Hide a secret while showing whether it is set."""

    return "***" if value else "(unset)"


def _config_payload(config) -> dict[str, Any]:
    """Return a JSON-friendly configuration with secrets redacted."""

    discord = asdict(config.discord)
    discord["bot_token"] = _redact(config.discord.bot_token)
    discord["allowed_users"] = sorted(config.discord.allowed_users)
    return {
        "application": asdict(config.application),
        "discord": discord,
        "opencode": asdict(config.opencode),
        "gateway": asdict(config.gateway),
    }


def _show_config(console: Console) -> None:
    """Print resolved settings with secrets redacted."""

    config = _load_config(console)
    console.print(json.dumps(_config_payload(config), indent=2))


async def _publish(
    config, logger, guild_id: str | None, remove: bool
) -> int:
    """Connect, publish or remove commands, then disconnect."""

    gateway = GatewayService(config, logger)
    await gateway.initialize()
    adapter = gateway.discord_adapter
    if adapter is None:
        raise RuntimeError("Discord adapter is not initialized")
    await adapter.start()
    try:
        if remove:
            return await adapter.undeploy_commands(guild_id)
        return await adapter.deploy_commands(guild_id)
    finally:
        await adapter.stop()


def _deploy(console: Console, guild_id: str | None, remove: bool) -> None:
    """Publish or remove slash commands and report the count."""

    config = _load_config(console)
    register_secret(config.discord.bot_token)
    logger = configure_logging(
        level=config.gateway.log_level,
        log_file=config.gateway.log_file,
    )
    target = guild_id or os.environ.get("DISCORD_GUILD_ID") or None
    action = "removed" if remove else "published"
    try:
        count = asyncio.run(_publish(config, logger, target, remove))
    except Exception as exc:
        console.print(f"[ERROR] {exc}", style="red")
        raise SystemExit(1) from exc
    console.print(f"[SUCCESS] {action.capitalize()} {count} command(s).", style="green")
    sys.exit(0)


def main(argv: list[str] | None = None) -> None:
    """Dispatch to the selected command. No command means ``start``."""

    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "start"
    console = Console()
    if command == "setup":
        _setup(console)
    elif command == "config":
        _show_config(console)
    elif command in {"deploy", "undeploy"}:
        _deploy(console, args.guild, command == "undeploy")
    else:
        _start(console)


if __name__ == "__main__":
    main()
