# OpenCord

**An open-source bridge between Discord and the [OpenCode](https://opencode.ai) CLI.**

OpenCord lets your Discord server talk to OpenCode directly. Mention the bot in a channel or send it a direct message, and it creates a persistent OpenCode session, streams live progress back to Discord, and posts the final answer in a dedicated thread.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Open Source](https://img.shields.io/badge/Open%20Source-Yes-brightgreen.svg)](https://github.com/DaffaNE/OpenCord)
[![Discord.py](https://img.shields.io/badge/discord.py-2.4%2B-5865F2.svg)](https://github.com/Rapptz/discord.py)

## What OpenCord does

- **Mention or DM to start.** `@bot` in a server channel, or any direct message.
- **Thread-based conversations.** The first mention opens a Discord thread named after the prompt. Follow-up messages in that thread continue the same context.
- **One OpenCode session per conversation.** Sessions are keyed by thread, channel, or DM, and persisted in `sessions.json`.
- **Live activity card.** A Discord embed shows the model, reasoning effort, elapsed time, and the latest OpenCode logs while the run is active.
- **Interactive controls.** Cancel a run with a button. Approve or reject OpenCode permission requests with the same card.
- **Automatic model fallback.** If the primary model fails, OpenCord retries with the configured fallback model.
- **Discord-safe output.** Long answers are split into chunks below Discord's 2000-character limit.
- **Secret redaction.** Bot tokens and other registered secrets are redacted from logs.
- **Per-conversation concurrency.** Messages in the same thread are serialized. Different threads run in parallel.
- **Optional access control.** Restrict the bot to a list of Discord user IDs.

## Architecture

```mermaid
flowchart LR
    D[Discord] --> DA[DiscordAdapter]
    DA --> DS[DiscordService]
    DS --> MS[MessageService]
    DS --> OS[OpenCodeService]
    OS --> OA[OpenCodeAdapter]
    OA --> CLI[OpenCode CLI]
    CLI --> OA
    OA --> OS
    OS --> DS
    DS --> MS
    MS --> DA
    DA --> D
```

Request lifecycle:

```text
Discord → DiscordAdapter → DiscordService → MessageService → OpenCodeService
        → OpenCodeAdapter → OpenCode CLI
```

Response lifecycle:

```text
OpenCode CLI → OpenCodeAdapter → OpenCodeService → DiscordService
             → MessageService → DiscordAdapter → Discord
```

## Repository structure

```text
OpenCord/
├── opencord/
│   ├── __init__.py
│   ├── __main__.py
│   ├── main.py
│   ├── gateway.py
│   ├── client/          # Discord and OpenCode adapters
│   ├── configuration/   # YAML loading, env overrides, validation
│   ├── service/         # Access rules, sessions, orchestration, formatting
│   ├── common/          # Constants, helpers, exceptions, logging
│   └── models/          # SDK-independent dataclasses
├── tests/
├── scripts/
├── .env.example
├── .gitignore
├── requirements.txt
├── pyproject.toml
├── README.md
└── LICENSE
```

### Layers

| Layer | Responsibility |
| --- | --- |
| `client/` | Discord SDK and OpenCode CLI adapters. No business logic. |
| `configuration/` | YAML loading, environment overrides, validation. |
| `service/` | Access rules, session management, execution orchestration, formatting. |
| `common/` | Constants, helpers, exceptions, logging. |
| `models/` | SDK-independent dataclasses. |

## Prerequisites

- Python 3.10 or newer.
- OpenCode CLI v2 installed and authenticated.
- A Discord application with a bot token.

## Quick start

```bash
git clone https://github.com/DaffaNE/OpenCord.git
cd OpenCord
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -e ".[dev]"
```

Copy `.env.example` to `.env`, then fill in `DISCORD_BOT_TOKEN` and the paths for your machine.

```bash
python -m opencord
```

On Windows you can also use the helper scripts:

```bat
scripts\run.bat
python scripts\run.py
```

Stop the gateway with `Ctrl+C` or `SIGTERM`. Shutdown is graceful.

## Discord bot setup

1. Open the [Discord Developer Portal](https://discord.com/developers/applications).
2. Create an application and open the **Bot** section.
3. Enable **Message Content Intent**.
4. Copy the bot token.
5. Invite the bot with the `bot` scope and permission to read and send messages.
6. Put the token in `.env`, never in `config.yaml`.

## OpenCode CLI requirements

OpenCord calls the OpenCode HTTP API through `opencode api`. On Windows, set `OPENCORD_EXECUTABLE` to the full path of `opencode.exe` if the bare command is not resolvable from Python.

```text
OPENCORD_EXECUTABLE=C:\Users\you\AppData\Roaming\npm\node_modules\@opencode\cli\bin\opencode.exe
```

## Environment variables

Copy `.env.example` to `.env` and fill in the values.

| Variable | Purpose |
| --- | --- |
| `DISCORD_BOT_TOKEN` | Bot token. Required. |
| `DISCORD_ALLOWED_USERS` | Optional comma-separated user IDs. Empty allows everyone. |
| `OPENCORD_WORKING_DIRECTORY` | Folder for all OpenCode sessions. |
| `OPENCORD_EXECUTABLE` | OpenCode CLI path or command name. |
| `OPENCORD_TIMEOUT` | Seconds to wait for a session turn. |
| `OPENCORD_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, or `ERROR`. |
| `OPENCORD_CHUNK_SIZE` | Maximum characters per Discord message. |
| `OPENCORD_CONFIG` | Optional path to a different config file. |

## Configuration

`opencord/configuration/config.yaml` holds non-secret settings. `${NAME}` placeholders are replaced from the environment. Flat environment variables also override the matching fields.

The model pair lives in the same file:

```yaml
opencode:
  primary_model:
    provider_id: opencode
    model_id: Big Pickle
  fallback_model:
    provider_id: opencode
    model_id: iceman-free
```

## Usage

- In a server channel, mention the bot: `@OpenCord explain this repo`.
- The bot opens a thread. Continue the conversation there.
- In a DM, send a message normally.
- Watch the activity card for logs, elapsed time, and progress.
- Use **Cancel** to stop a run, or the permission buttons when OpenCode asks for approval.
- Longer replies are split automatically.

## Concurrency model

- Every Discord message is normalized with an explicit `thread_id` when it comes from a thread.
- `Message.session_key` uses the thread ID for thread messages and the channel ID for channel messages. DMs use the author ID.
- `DiscordService` holds one `asyncio.Lock` per session key. Two messages in the same thread are serialized.
- `OpenCodeService` has a second per-key lock, so direct service calls are isolated too. Different threads can run at the same time.
- `SessionStore` uses an async lock and an atomic temp-file replace. Concurrent writes from different conversations cannot lose entries.

## Testing

```bash
python scripts/setup.py
pytest tests/ -v
```

Or:

```bash
python scripts/test.py
```

Unit tests mock Discord and OpenCode. No token, network, or running OpenCode instance is required.

### Test design

The suite follows pytest guidance from <https://docs.pytest.org/en/stable/>:

- Shared setup lives in `tests/conftest.py` as function-scoped fixtures.
- Reusable data builders use the factory-as-fixture pattern.
- Tests are grouped in `Test*` classes with one behavior per test.
- Every test has a descriptive name and a one-line docstring.
- A collection hook copies each docstring into a structured `description` marker.
- `@pytest.mark.parametrize` covers multiple inputs with readable test IDs.
- Registered markers support selective runs: `unit`, `config`, `adapter`, `service`, `gateway`.

Examples:

```bash
pytest -m unit -v
pytest -m "adapter and not service" -v
pytest -m description -q
pytest --collect-only -q
```

### Coverage

```bash
pytest tests/ --cov=opencord --cov-report=term-missing
pytest tests/ --cov=opencord --cov-report=annotate:cov_annotate
```

The annotated report writes one file per source module. Lines starting with `!` are uncovered.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `discord.bot_token is required` | Set `DISCORD_BOT_TOKEN` in `.env`. |
| Bot online but silent in channels | Mention it explicitly; plain channel messages are ignored. |
| DMs silent | Check `DISCORD_ALLOWED_USERS`. |
| `cannot start OpenCode CLI` | Set `OPENCORD_EXECUTABLE` to the full executable path. |
| Replies truncated | Raise `OPENCORD_CHUNK_SIZE`, staying below Discord's 2000-character limit. |
| Both models fail | Check OpenCode authentication and model availability. |

## Contributing

Contributions are welcome. This project is open source under the MIT license.

1. Fork the repository.
2. Create a feature branch.
3. Add tests for new behavior.
4. Run `pytest tests/ -v`.
5. Open a pull request describing the change.

Please keep changes small, focused, and covered by tests.

## License

MIT. See [LICENSE](LICENSE).
