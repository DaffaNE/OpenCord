# Release Notes

## v0.3.0 - Shared state, slash commands, and setup

This release adds a shared JSON state file, Discord slash commands, and an
interactive setup wizard. New CLI commands turn setup and command deployment
into single steps.

### Highlights

- **One state file.** `state.json` holds thread sessions, the allowlist, and
  room for future settings. Writes use an async lock and an atomic replace, so
  restarts and concurrent writes do not lose entries.
- **Slash commands.** The bot can publish, deploy, and remove slash commands.
  Use `opencord deploy` or `opencord undeploy`, with an optional `--guild ID`
  to target one server.
- **Manage access in Discord.** `/allow add`, `/allow remove`, and `/allow list`
  change the allowlist without editing `.env`. Replies are ephemeral.
- **Guided setup.** `opencord setup` asks for the values the bot needs, writes
  `.env`, validates the result, and prints the invite URL.

### Added

- **Shared state store.** `state.json` keeps the top-level sections the gateway
  needs, including `thread_sessions` and `allowed_users`. The path comes from
  `state.json` next to the project or from `OPENCORD_STATE`. Existing
  `sessions.json` thread sessions are imported on first load.
- **Command tree.** `CommandTree` wraps the Discord command tree and supports
  `sync`, `deploy`, and `undeploy`. Global deployment is the default.
- **`/allow` group.** Three commands manage the allowlist. The last allowed
  user cannot be removed. When the allowlist is empty, `/allow` refuses to run,
  so no one can grant themselves access.
- **Setup wizard.** The wizard asks for the bot token, client ID, guild ID,
  owner user ID, working directory, and executable path. It merges the values
  into `.env` and keeps unrelated lines. The token is never printed.
- **CLI subcommands.** `start`, `setup`, `config`, `deploy`, and `undeploy`.
  `opencord config` prints the resolved settings with the token redacted. A
  bare `opencord` or `python -m opencord` still starts the gateway.

### Changed

- The effective allowlist comes from `state.json` first, then
  `DISCORD_ALLOWED_USERS`. An empty stored list falls back to the environment.
- Slash commands are registered only when the gateway starts with a command
  tree. The mention and direct message triggers are unchanged.

### Fixed

- State writes harden only a folder the store creates. An existing working
  directory keeps its permissions.

### Compatibility

- Python 3.10 or newer.
- `discord.py` 2.4 or newer.
- OpenCode CLI v2, installed and authenticated.
- No breaking changes. Existing installs keep working. `sessions.json` is read
  once on first start and is not modified.

## v0.2.0 - Remote parity, phase one

This release ports the first set of conveniences from `bevibing/remote-opencode`.
It adds reaction feedback, richer activity cards, safer state handling, proxy
support, and container files.

### Added

- **Reaction states.** The trigger message now shows 👀 while the run is active,
  ⏳ when it is queued behind another run, ⚙️ when OpenCode is waiting, ✅ when
  it finishes, ❌ on failure, and 🛑 when cancelled. Only one state shows at a
  time.
- **Branch and model footer.** The activity card footer shows the current git
  branch and the active model as `🌿 branch · 🤖 model`. The branch shows `-`
  outside a git repository.
- **Mobile formatter.** Replies collapse repeated blank lines and normalize line
  endings before they are sent.
- **Tail truncation.** Replies over 12,000 characters keep the first line and
  the tail, with a `...(truncated)...` marker.
- **Usage footer.** Replies show `📊 Tokens: X in / Y out` and `💰 $0.0000` when
  OpenCode reports usage.
- **Proxy support.** `HTTP_PROXY`, `HTTPS_PROXY`, and `ALL_PROXY` are mapped to
  their lowercase forms. Loopback hosts always bypass the proxy.
- **Container files.** `Dockerfile`, `docker-compose.yml`, and `.dockerignore`.
  The image runs as a non-root user. Mount a Linux build of the OpenCode CLI.
- **Docs.** `CHANGELOG.md` and `CONTRIBUTING.md`. Contributions are open to
  everyone.

### Changed

- A failed activity card edit now reposts the card as plain text instead of
  leaving a stale message.
- Receiving a final reaction removes the working reaction.
- The README now leads with installation and usage. The diagrams are removed.
- The built wheel includes `config.yaml`, so non-editable installs start with the
  default configuration.

### Fixed

- Invalid entries in `discord.allowed_users` are dropped with a warning instead
  of being passed to Discord.
- The session state file and its directory use owner-only permissions on POSIX
  hosts.

### Compatibility

- Python 3.10 or newer.
- `discord.py` 2.4 or newer.
- OpenCode CLI v2, installed and authenticated.
- No configuration or session format changes. Existing installs upgrade in
  place.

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
