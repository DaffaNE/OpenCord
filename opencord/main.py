"""OpenCord command-line entry point."""

from __future__ import annotations

import asyncio
import os
import signal
import sys

from dotenv import load_dotenv
from rich.console import Console

from opencord.common.common_constants import APP_NAME, APP_VERSION
from opencord.common.common_helpers import apply_proxy_env
from opencord.common.logger import configure_logging, register_secret
from opencord.configuration.config_reader import ConfigReader
from opencord.service.gateway_service import GatewayService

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


def main() -> None:
    """Load configuration and start the OpenCord gateway."""

    console = Console()
    load_dotenv()
    apply_proxy_env()
    try:
        config = ConfigReader(os.environ.get("OPENCORD_CONFIG") or None).load()
    except Exception as exc:
        console.print(f"[ERROR] {exc}", style="red")
        raise SystemExit(2) from exc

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


if __name__ == "__main__":
    main()
