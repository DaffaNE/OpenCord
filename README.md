# OpenCord

**A Discord bridge for the [OpenCode](https://opencode.ai) CLI.**

Mention the bot in a channel or send it a direct message. OpenCord opens an
OpenCode session, shows live progress on an activity card, and posts the answer
in a thread.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Discord.py](https://img.shields.io/badge/discord.py-2.4%2B-5865F2.svg)](https://github.com/Rapptz/discord.py)

## Install

You need three things before you start:

- Python 3.10 or newer.
- The OpenCode CLI, installed and logged in.
- A Discord application with a bot token. See the next section.

### 1. Clone the repository

```bash
git clone https://github.com/DaffaNE/OpenCord.git
cd OpenCord
```

### 2. Create a virtual environment

Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS and Linux:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install OpenCord

```bash
pip install -e ".[dev]"
```

The `dev` extra adds pytest and coverage. Drop it if you only want to run the
bot.

### 4. Create the environment file

Run the setup wizard to answer a few prompts. It writes `.env`, checks the
result, and prints the invite URL:

```bash
opencord setup
```

To write the file by hand, copy `.env.example` to `.env`.

Windows:

```powershell
Copy-Item .env.example .env
```

macOS and Linux:

```bash
cp .env.example .env
```

Open `.env` and set at least these two values:

```dotenv
DISCORD_BOT_TOKEN=your_bot_token
OPENCORD_WORKING_DIRECTORY=C:\Projects
```

`OPENCORD_WORKING_DIRECTORY` is the folder where OpenCode sessions run. Use a
folder you want the bot to edit.

### 5. Start the bot

```bash
opencord start
```

A bare `opencord` command or `python -m opencord` also starts the gateway.

On Windows you can also run `run.bat` or `python scripts\run.py`. Stop the bot
with `Ctrl+C`. Shutdown is graceful.

### Run with Docker

The container does not include the OpenCode CLI. Mount a Linux build of the CLI
into the container.

1. Copy `opencord/configuration/config.yaml` to the repository root as
   `config.yaml`.
2. Fill in `.env` as above.
3. Put the CLI on the host and set `OPENCORD_HOST_EXECUTABLE` to its path. The
   default is `./bin/opencode`.
4. Set `OPENCORD_HOST_PROJECT` to the project folder the bot should edit. The
   default is `./workspace`.
5. Start the stack.

   ```bash
   docker compose up --build
   ```

Sessions live in `./state`. Logs live in `./logs`. The container runs as a
non-root user, so the bind mounts must be writable by UID 10001.

## Set up the Discord bot

1. Open the [Discord Developer Portal](https://discord.com/developers/applications).
2. Create a new application.
3. Open **Bot** and copy the token. Put it in `.env` as `DISCORD_BOT_TOKEN`.
4. Keep **Message Content Intent** enabled. OpenCord reads plain message text.
5. Open **OAuth2** and add the `bot` scope.
6. Grant these permissions: Read Messages, Send Messages, Create Public Threads,
   Send Messages in Threads, Read Message History, Add Reactions.
7. Open the generated invite URL and add the bot to your server.

Treat the token as a password. Never commit `.env` and never paste the token
into `config.yaml`.

## Set up OpenCode

Install the CLI and log in once on the same machine that runs OpenCord.

```bash
opencode auth login
```

Check that the CLI answers:

```bash
opencode --version
```

On Windows the bare `opencode` command may not resolve from Python. If startup
fails, set the full path in `.env`:

```text
OPENCORD_EXECUTABLE=C:\Users\you\AppData\Roaming\npm\node_modules\@opencode\cli\bin\opencode.exe
```

## Configure

`opencord/configuration/config.yaml` holds the non-secret settings. The file
accepts `${NAME}` placeholders from the environment.

```yaml
opencode:
  executable: ${OPENCORD_EXECUTABLE}
  working_directory: ${OPENCORD_WORKING_DIRECTORY}
  timeout: ${OPENCORD_TIMEOUT}
  reasoning_effort: medium
  primary_model:
    provider_id: opencode
    model_id: Big Pickle
  fallback_model:
    provider_id: opencode
    model_id: iceman-free

gateway:
  log_level: ${OPENCORD_LOG_LEVEL}
  chunk_size: ${OPENCORD_CHUNK_SIZE}
```

Environment variables override matching fields:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DISCORD_BOT_TOKEN` | none | Bot token. Required when Discord is enabled. |
| `DISCORD_ALLOWED_USERS` | empty | Comma-separated Discord user IDs. Empty allows everyone. Invalid IDs are dropped. |
| `OPENCORD_WORKING_DIRECTORY` | current directory | Folder where sessions run. |
| `OPENCORD_EXECUTABLE` | `opencode` | CLI path or command name. |
| `OPENCORD_TIMEOUT` | `300` | Seconds to wait for one session turn. |
| `OPENCORD_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, or `ERROR`. |
| `OPENCORD_CHUNK_SIZE` | `1900` | Characters per Discord message. |
| `OPENCORD_CONFIG` | package default | Path to a different `config.yaml`. |
| `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` | none | Proxy for outbound calls. Loopback addresses always bypass it. |

## Use OpenCord

**Start a conversation.** In a server channel, mention the bot:
`@OpenCord explain this repo`. The bot opens a thread named after your prompt.
Send follow-up messages in that thread. They keep the same context.

**Direct messages.** Send any message to the bot. The reply comes back in the
same DM.

**Watch the activity card.** The card shows the branch, the model, the reasoning
effort, the elapsed time, and the last log lines. It updates every few seconds.

**Stop a run.** Press **Cancel**. The card switches to the cancelled state.

**Answer a permission request.** When OpenCode asks for approval, the card shows
one button per choice. Press a button to approve or reject. Press **Write it
myself** to take over the prompt yourself.

**Read the reaction.** The bot reacts to your message to show the run state:

| Reaction | Meaning |
| --- | --- |
| 👀 | The bot is working. It swaps this for the final reaction. |
| ⏳ | The run waits for an earlier message in the same thread. |
| ⚙️ | The run waits for your input, such as a permission prompt. |
| ✅ | The run finished. |
| ❌ | The run failed. |
| 🛑 | The run was cancelled. |

**Reply limits.** Long replies keep the first line and the end of the text. A
`...(truncated)...` marker shows where text was cut. Remaining text is split
into messages below Discord's 2000-character limit.

**Usage footer.** When OpenCode reports usage, the reply ends with a token and
cost line. The line is omitted when no values are reported.

## Commands

### Discord

| Command | Where | Action |
| --- | --- | --- |
| `@OpenCord <prompt>` | Server channel | Start a run and open a thread. |
| `<any message>` | Direct message | Start a run in the DM. |
| `<any message>` | Thread | Continue the conversation. |
| `/allow add <user_id>` | Server channel | Allow one user to use the bot. |
| `/allow remove <user_id>` | Server channel | Remove a user. The last user cannot be removed. |
| `/allow list` | Server channel | Show the effective allowlist. |
| **Cancel** | Activity card | Stop the current run. |
| **Write it myself** | Activity card | Pause the run and take over. |
| Permission buttons | Activity card | Approve or reject one OpenCode request. |

`/allow` refuses to run while the allowlist is empty. Set
`DISCORD_ALLOWED_USERS` first so the bot knows who may manage it.

### Terminal

| Command | Action |
| --- | --- |
| `opencord` or `opencord start` | Start the gateway. |
| `opencord setup` | Run the interactive setup wizard. |
| `opencord config` | Print resolved settings with the bot token redacted. |
| `opencord deploy [--guild ID]` | Publish slash commands. Global by default. |
| `opencord undeploy [--guild ID]` | Remove published slash commands. |

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `discord.bot_token is required` | Set `DISCORD_BOT_TOKEN` in `.env`. |
| The bot is online but ignores channels | Mention it. Plain channel messages are ignored on purpose. |
| Direct messages are ignored | Check `DISCORD_ALLOWED_USERS`. Remove your ID or add it correctly. |
| `cannot start OpenCode CLI` | Set `OPENCORD_EXECUTABLE` to the full executable path. |
| The bot starts but every run fails | Run `opencode auth login` and check the model name in `config.yaml`. |
| Replies stop mid-sentence | The reply hit the truncation limit. Ask for a shorter answer or split the task. |
| Both models fail | Check OpenCode authentication and model availability. |
| The activity card stops updating | Check the log file for errors. The bot reposts the card as text if an edit fails. |
| Docker cannot find `config.yaml` | Copy it to the repository root. The compose file mounts `./config.yaml`. |

## How it works

Discord delivers each message to the adapter in `client/`. The adapter turns the
raw message into a `Message` model. `DiscordService` applies the access rules and
takes one lock per conversation. It then hands the prompt to `MessageService`,
which adds Discord formatting guidance and recent thread history.

`OpenCodeService` owns the session for that conversation. It calls the
`opencode api` subprocess through `OpenCodeAdapter` and reads the event stream
back. Each event updates the activity card. When the turn goes idle, the service
extracts the text, the token counts, and the cost. If the primary model fails,
it retries once with the fallback model.

`MessageService` cleans the text, applies the truncation rule, and splits it into
Discord-sized chunks. The adapter posts the chunks and sets the final reaction.

State lives in `sessions.json` next to the working directory. Writes use a lock
and an atomic replace, so two conversations cannot corrupt the file.

## Project structure

```text
OpenCord/
├── opencord/
│   ├── main.py                  CLI subcommands, config load, signal handling
│   ├── gateway.py               Small compatibility wrapper
│   ├── client/
│   │   ├── base_adapter.py      Protocols shared by the adapters
│   │   ├── discord_commands.py  Slash command tree and /allow group
│   │   ├── discord_adapter.py   Discord client, embeds, buttons, reactions
│   │   └── opencode_adapter.py  OpenCode CLI subprocess and event parsing
│   ├── configuration/
│   │   ├── config_reader.py     YAML load, env overrides, validation
│   │   └── config.yaml          Default non-secret settings
│   ├── service/
│   │   ├── gateway_service.py   Wires adapters and services together
│   │   ├── discord_service.py   Triggers, locks, reactions, card lifecycle
│   │   ├── message_service.py   Normalization, formatting, chunking
│   │   ├── opencode_service.py  Sessions, fallback, reply extraction
│   │   ├── activity_service.py  Card state and refresh timer
│   │   ├── state_store.py       Shared JSON state with atomic writes
│   │   └── access_service.py    Allowlist resolution and mutation
│   ├── setup/
│   │   └── wizard.py            Interactive .env setup
│   ├── common/
│   │   ├── common_constants.py  Shared values and Discord prompt text
│   │   ├── common_helpers.py    Env, proxy, permissions, branch, chunking
│   │   ├── activity_feed.py     Event to card update mapping
│   │   ├── permission_feed.py   Permission request parsing
│   │   ├── log_tail.py          Recent log lines for the card
│   │   ├── logger.py            Log setup and secret redaction
│   │   └── exceptions.py        Typed exceptions per layer
│   └── models/                  SDK-independent dataclasses
├── tests/                       Pytest suite with mocked adapters
├── scripts/                     run, setup, and test helpers
├── Dockerfile                   Container image
├── docker-compose.yml           Local container stack
├── pyproject.toml               Package metadata and pytest config
└── .env.example                 Environment template
```

## Contributing

Contributions are open to everyone. You do not need an invitation. Bug reports,
documentation fixes, tests, and features are all welcome.

1. Fork the repository and clone your fork.
2. Create a branch: `git switch -c feature/short-name`.
3. Install the development dependencies: `pip install -e ".[dev]"`.
4. Add a test for the behavior you change.
5. Run the full suite: `pytest tests/ -v`. All tests must pass.
6. Open a pull request against `main` and describe the change.

Read [CONTRIBUTING.md](CONTRIBUTING.md) for the full setup, test, and review
steps.

## License

MIT. See [LICENSE](LICENSE).

---

Built with [discord.py](https://github.com/Rapptz/discord.py) and the
[OpenCode CLI](https://opencode.ai).
