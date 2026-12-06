# Release Notes

## v0.1.1 - Project site and message polish

A small follow-up release. It adds a project landing page, replaces the themed
error text with neutral wording, and aligns every version string.

### Added

- **Project landing page.** `index.html` is a static, dependency-free page that
  explains what OpenCord is, shows the Discord activity card and the request
  flow, and links to the GitHub repository. It is published through GitHub
  Pages from the repository root.
- **PHP entry point.** `index.php` serves the same page on PHP-capable hosts.
  GitHub Pages does not execute PHP, so `index.html` remains the live entry.

### Changed

- Both fallback messages now use neutral, playful text. The previous text
  referenced a game setting and has been removed from the source and tests.
- README usage example refers to the bot as `@OpenCord`.

### Fixed

- Version strings in `pyproject.toml`, `config.yaml`, and the config reader
  fallback now match `APP_VERSION`.

### Compatibility

No API, configuration, or session format changes. Existing installs upgrade
in place.

## v0.1.0 - Initial public release

OpenCord is now open source under the MIT license. This is the first public
release of the bridge between Discord and the OpenCode CLI.

### Highlights

- **Discord to OpenCode bridge.** Mention the bot in a server channel or send
  a direct message. OpenCord turns the message into an OpenCode prompt and
  posts the answer back to Discord.
- **Thread-based conversations.** The first mention creates a thread named
  after the prompt. Later messages in that thread reuse the same context.
- **Persistent sessions.** Each thread, channel, or DM keeps its own OpenCode
  session. Session IDs are stored in `sessions.json` with an atomic
  temp-file replace, so restarts and concurrent writes do not lose entries.
- **Live activity card.** A Discord embed refreshes every 5 seconds and shows
  the model, reasoning effort, elapsed time, and the latest 5 log lines.
- **Interactive controls.** Buttons on the activity card let users cancel a
  run or answer an OpenCode permission request. A "Write it myself" option
  interrupts the run and hands control back to the user.
- **Automatic model fallback.** If the primary model fails, OpenCord retries
  with the configured fallback model.
- **Discord-safe replies.** Long answers are split into chunks below the
  2000-character Discord limit (default 1900).
- **Secret redaction.** Registered secrets, including the bot token, are
  removed from log output.
- **Optional access control.** A comma-separated allowlist restricts the bot
  to known Discord user IDs.
- **Graceful shutdown.** `Ctrl+C` and `SIGTERM` stop the gateway cleanly.

### Added

- Adapter and service architecture: `client/`, `configuration/`, `service/`,
  `common/`, and `models/` layers.
- YAML configuration with `${ENV_VAR}` placeholders and flat environment
  overrides.
- Configuration validation with clear startup errors.
- Per-conversation concurrency using `asyncio.Lock`, so messages in one thread
  are serialized while different threads run in parallel.
- Thread history forwarding, up to 10 prior messages, for better context.
- Discord Markdown guidance injected into OpenCode prompts.
- Log tail support that isolates log lines per conversation key.
- Windows helper scripts: `run.bat`, `scripts/run.py`, `scripts/setup.py`, and
  `scripts/test.py`.
- Test suite with 126 unit tests, coverage support, and pytest markers for
  `unit`, `config`, `adapter`, `service`, and `gateway`.
- MIT license, README, `.gitignore`, and `.gitattributes`.

### Compatibility

- Python 3.10 or newer.
- `discord.py` 2.4 or newer.
- OpenCode CLI v2, installed and authenticated.
- Discord bot with the **Message Content Intent** enabled.

### Installation

```bash
git clone https://github.com/DaffaNE/OpenCord.git
cd OpenCord
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -e ".[dev]"
```

Copy `.env.example` to `.env`, set `DISCORD_BOT_TOKEN` and the local paths,
then run:

```bash
python -m opencord
```

### Known limitations

- The bot relies on message events, not slash commands.
- Attachments and images in Discord messages are not forwarded to OpenCode.
- All sessions share one configured working directory.
- The gateway runs as a single bot process; sharding is not implemented.
- Channel messages require an explicit mention. Plain channel messages are
  ignored by design.
- Session state lives on local disk, not in a database.

### Notes

- No breaking changes. This is the first release.
- No migration steps are required.

### License

MIT. See [LICENSE](LICENSE).
