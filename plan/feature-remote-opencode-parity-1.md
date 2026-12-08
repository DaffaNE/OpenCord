---
goal: Port high-value remote-opencode features into OpenCord, ordered easiest to hardest, and restructure README around installation
version: 1.0
date_created: 2026-12-06
last_updated: 2026-12-07
owner: OpenCord maintainers
status: 'In Progress'
tags: [feature, documentation, roadmap, discord, opencode]
---

# Introduction

![Status: Planned](https://img.shields.io/badge/status-Planned-blue)

This plan ports the useful parts of `bevibing/remote-opencode` into OpenCord and rewrites `README.md` around installation and user guidance. Work is ordered from easiest to hardest. Dependency-blocked items wait for their enabler. The current mention/DM flow, thread model, activity card, and permission buttons stay intact.

## 1. Requirements & Constraints

- **REQ-001**: Execute features in the rank order in Section 2, easiest first, except where a dependency forces an earlier enabler.
- **REQ-002**: Keep the current mention and DM trigger working at all times.
- **REQ-003**: Implement all new Discord commands with `discord.py` `app_commands` and sync them per guild.
- **REQ-004**: Persist new state atomically and never corrupt `sessions.json`.
- **REQ-005**: README must lead with installation and usage. Code explanation stays short and diagram-free.
- **REQ-006**: Every feature lands with pytest coverage and passes `pytest tests/ -v`.
- **SEC-001**: Initial allowlist setup happens through CLI or environment only. Discord `/allow` is disabled while the list is empty.
- **SEC-002**: Config directory uses mode 0700 and config files use mode 0600 on POSIX hosts.
- **SEC-003**: Never bind the OpenCode server to `0.0.0.0`. Use loopback only.
- **SEC-004**: Proxy environment variables must never proxy `localhost`, `127.0.0.1`, or `::1`.
- **CON-001**: Python 3.10 or newer. `discord.py` 2.4 or newer.
- **CON-002**: Keep the `client/`, `service/`, `configuration/`, `common/`, `models/` layering.
- **CON-003**: One OpenCode session per Discord conversation unless the user explicitly attaches another session.
- **CON-004**: No feature may require a paid third-party key except voice transcription, which stays optional.
- **GUD-001**: Use Simple English in docs and messages. Short sentences, active voice.
- **GUD-002**: Prefer surgical edits that match existing patterns over rewrites.
- **PAT-001**: New stores follow the `SessionStore` pattern: async lock, temp file, `os.replace`.
- **PAT-002**: New Discord calls go through the `DiscordSender` protocol in `opencord/client/base_adapter.py`.
- **PAT-003**: New tests use `Test*` classes, one behavior per test, and a one-line docstring.

## 2. Implementation Steps

### Priority Backlog

Ranks are execution order. Effort scale: S = under one day, M = one to three days, L = one week or more.

| Rank | Feature | Effort | Depends on | Phase |
|------|---------|--------|------------|-------|
| 1 | Reaction state feedback | S | none | 1 |
| 2 | Card edit failure fallback | S | none | 1 |
| 3 | Context header with branch and model | S | none | 1 |
| 4 | Mobile formatter and tail truncation | S | none | 1 |
| 5 | Token and cost footer | S | none | 1 |
| 6 | Snowflake validation for allowlist IDs | S | none | 1 |
| 7 | Config permission hardening | S | none | 1 |
| 8 | Proxy environment support | S | none | 1 |
| 9 | CHANGELOG and CONTRIBUTING | S | none | 1 |
| 10 | Dockerfile and compose | S | none | 1 |
| 11 | Persistent state store | M | none | 2 |
| 12 | Slash command framework with deploy and undeploy | M | none | 2 |
| 13 | Passthrough mode per thread | S | 11, 12 | 3 |
| 14 | Auto passthrough per project | S | 11, 12, 13 | 3 |
| 15 | Diff command | S | 12 | 3 |
| 16 | Model cache with TTL and startup pre-warm | S | 12 | 3 |
| 17 | CLI allow commands | S | 11 | 3 |
| 18 | Discord allow command with bootstrap guards | M | 11, 12, 17 | 4 |
| 19 | Interactive setup wizard | M | 11, 12 | 4 |
| 20 | CLI subcommands | M | 12 | 4 |
| 21 | Project registry | M | 11, 12 | 5 |
| 22 | Channel to project binding | S | 21 | 5 |
| 23 | Per-run working directory | S | 21 | 5 |
| 24 | Auto worktree per project | M | 21, 23 | 5 |
| 25 | Queue service and queue command | M | 11, 12 | 6 |
| 26 | Continue on failure setting | S | 25 | 6 |
| 27 | Fresh context setting | M | 25 | 6 |
| 28 | Model list and set with autocomplete | M | 11, 12, 16 | 6 |
| 29 | Session list, detach, and info | M | 11, 12, 21 | 6 |
| 30 | Voice message transcription | L | 11 | 7 |
| 31 | Voice command and CLI voice management | S | 30 | 7 |
| 32 | Worktree per thread | L | 21, 23 | 8 |
| 33 | Delete worktree button | M | 32 | 8 |
| 34 | Create PR button | M | 32 | 8 |
| 35 | Worktree-aware diff | S | 32 | 8 |
| 36 | Persistent OpenCode server per project and model | L | 21, 23 | 9 |
| 37 | Port range command | S | 36 | 9 |
| 38 | SSE streaming and live updates | L | 36 | 9 |
| 39 | OpenCode server password passthrough | M | 36 | 9 |
| 40 | Stale session recovery | M | 36 | 9 |
| 41 | Session attach with select menu | L | 29, 36, 38 | 9 |
| 42 | README restructure | S | none | 10 |

### Implementation Phase 1

- GOAL-001: Land low-risk quick wins on the current architecture with no new infrastructure.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-001 | Add reaction constants for queued, busy, and failed states in `opencord/common/common_constants.py`. Emit them from `opencord/service/discord_service.py` on the queue, waiting, cancel, and failure paths. Add `tests/test_discord_service.py` cases. | Yes | 2026-12-07 |
| TASK-002 | In `opencord/client/discord_adapter.py`, make `edit_activity_card` fall back to `send_message` with the rendered state when the edit raises. Log at warning level. Test with a mocked channel that raises on `edit`. | Yes | 2026-12-07 |
| TASK-003 | Add `current_branch(directory)` to `opencord/common/common_helpers.py` using `git rev-parse --abbrev-ref HEAD`. Add a `branch` field to `ActivityState` in `opencord/models/activity.py`. Render `🌿 <branch> · 🤖 <model>` in `_build_embed`. Show `-` when the directory is not a git repo. | Yes | 2026-12-07 |
| TASK-004 | Add `format_mobile(text)` and `truncate_tail(text, limit)` to `opencord/service/message_service.py`. For output over the limit, keep the first line and the last `limit - 40` characters with a `...(truncated)...` marker. Use it in `format_response`. | Yes | 2026-12-07 |
| TASK-005 | Extend `ExecutionResponse` in `opencord/models/response.py` with `input_tokens`, `output_tokens`, and `cost`. Parse them in `OpenCodeService._extract_reply`. Append `📊 Tokens: X in / Y out` and `💰 $Z` only when values exist. | Yes | 2026-12-07 |
| TASK-006 | Add `is_snowflake(value)` to `opencord/common/common_helpers.py` with pattern `^\d{17,20}$`. Filter `discord.allowed_users` in `opencord/configuration/config_reader.py` and log each dropped value at warning level. | Yes | 2026-12-07 |
| TASK-007 | Add `harden_permissions(path, is_dir)` to `opencord/common/common_helpers.py`. Apply mode 0700 to the state directory and 0600 to state files after every write. Skip on Windows and log once at debug level. | Yes | 2026-12-07 |
| TASK-008 | Add `apply_proxy_env()` in `opencord/common/common_helpers.py`. Map `HTTP_PROXY`, `HTTPS_PROXY`, and `ALL_PROXY`. Always append `localhost,127.0.0.1,::1` to `NO_PROXY`. Call it from `opencord/main.py` before the gateway starts. | Yes | 2026-12-07 |
| TASK-009 | Create `CHANGELOG.md` using Keep a Changelog and `CONTRIBUTING.md` stating that contributions are open to everyone. Include branch, test, and pull request steps. | Yes | 2026-12-07 |
| TASK-010 | Create `Dockerfile`, `docker-compose.yml`, and `.dockerignore`. Use `python:3.12-slim`, a non-root user, and volumes for `sessions.json`, `state.json`, and `logs/`. Document the OpenCode CLI mount requirement. | Yes | 2026-12-07 |

### Implementation Phase 2

- GOAL-002: Add the shared state store and the slash command foundation that later phases depend on.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-011 | Create `opencord/service/state_store.py` with a `StateStore` class. Persist JSON with an async lock, temp file, and `os.replace`. Top-level keys: `projects`, `bindings`, `thread_sessions`, `worktree_mappings`, `queue_settings`, `passthrough`, `channel_models`, `allowed_users`, `port_range`. Default path `state.json`. Import existing `sessions.json` entries into `thread_sessions` on first load. Add `tests/test_state_store.py`. | Yes | 2026-12-07 |
| TASK-012 | Create `opencord/client/discord_commands.py` with a `CommandTree` wrapper around `discord.app_commands.CommandTree`. Add `sync`, `deploy`, and `undeploy`. Wire the tree in `opencord/client/discord_adapter.py` and `opencord/service/gateway_service.py`. Keep `on_message` unchanged. Add `tests/test_commands.py`. | Yes | 2026-12-07 |

### Implementation Phase 3

- GOAL-003: Ship small user-facing commands on top of the new foundation.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-013 | Add `/code` as a thread-scoped toggle. Store the flag in `StateStore.passthrough`. In `DiscordService._should_handle`, accept plain thread messages when the flag is on. Ignore bot authors. Reply ephemerally with the new state. | | |
| TASK-014 | Add `/autocode` as a per-project toggle in `StateStore.projects[alias].autocode`. When on, new threads created from that project start with passthrough enabled. | | |
| TASK-015 | Add `/diff` with options `target` (`unstaged`, `staged`, `branch`), `stat`, and `base`. Validate `base` with `^[a-zA-Z0-9._/-]+$`. Run git through `asyncio.create_subprocess_exec` with no shell. Format output in a `diff` fence and truncate with `truncate_tail`. | | |
| TASK-016 | Create `opencord/service/model_service.py` with a `ModelCatalog` class. Run `opencode models`, cache results for 30 seconds, refresh asynchronously, and pre-warm at startup. Expose `all()` and `match(prefix)` for autocomplete. | | |
| TASK-017 | Add CLI `allow add|remove|list|reset` through `argparse` in `opencord/main.py`. Validate snowflake format. Store entries in `StateStore.allowed_users`. Block removing the last entry with a clear error. | | |

### Implementation Phase 4

- GOAL-004: Add access control management, the setup wizard, and CLI subcommands.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-018 | Add `/allow add|remove|list`. Require a non-empty allowlist before the command is usable. Block removing the last user. Use ephemeral replies. Read the effective allowlist from `StateStore` first, then the environment. | Yes | 2026-12-07 |
| TASK-019 | Create `opencord/setup/wizard.py`. Prompt for bot token, client ID, guild ID, owner user ID, working directory, and executable path. Write `.env` and validate with `ConfigReader`. Print the Discord invite URL. Never print the token back. | Yes | 2026-12-07 |
| TASK-020 | Add CLI subcommands `start`, `setup`, `deploy`, `undeploy`, and `config` with `argparse` in `opencord/main.py`. Keep `python -m opencord` equivalent to `start`. `config` prints resolved settings with secrets redacted. | Yes | 2026-12-07 |

### Implementation Phase 5

- GOAL-005: Support multiple projects, channel bindings, and per-run directories.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-021 | Add `/setpath alias path` and `/projects`. Validate that `path` exists and is a directory. Store `{alias, path, autocode, autoworktree}` in `StateStore.projects`. Reject duplicate aliases with a clear message. | | |
| TASK-022 | Add `/use alias`. Bind the current channel to the project. When run inside a thread, bind the parent channel. Store in `StateStore.bindings`. | | |
| TASK-023 | Add an optional `directory` argument to `OpenCodeAdapter.execute` and `OpenCodeService._create_session`. Default to the configured working directory. Update the `OpenCodeExecutor` protocol in `opencord/client/base_adapter.py`. | | |
| TASK-024 | Add `/autowork` as a per-project toggle in `StateStore.projects[alias].autoworktree`. When on, new threads create a worktree automatically. | | |

### Implementation Phase 6

- GOAL-006: Add the message queue, per-channel model selection, and session inspection.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-025 | Create `opencord/service/queue_service.py`. Provide `enqueue`, `pop`, `list`, `clear`, `pause`, and `resume` per thread. Add the `📥` reaction on enqueue. Run the next job after the current one finishes. Add `/queue list|clear|pause|resume`. | | |
| TASK-026 | Add `continue_on_failure` to queue settings, default `false`. Extend `/queue settings`. When true, a failed job does not stop the queue. | | |
| TASK-027 | Add `fresh_context` to queue settings. When true, create a new OpenCode session per queued job in the same directory. Keep the thread mapping pointing at the newest session. | | |
| TASK-028 | Add `/model list|set` with autocomplete from `ModelCatalog`. Store the choice in `StateStore.channel_models`. Validate against the cache. Split lists longer than 1800 characters across messages. | | |
| TASK-029 | Add `/session list|detach|info`. Merge `GET /api/session` results with `StateStore.thread_sessions`. Add a relative time helper. `detach` clears the mapping. `info` shows session ID, directory, created time, and last used time. | | |

### Implementation Phase 7

- GOAL-007: Add optional voice message transcription.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-030 | Create `opencord/service/voice_service.py`. Detect Discord voice messages, download the attachment with a 30-second timeout, reject files over 25 MB, and call Whisper with a 60-second timeout. Read the key from `OPENAI_API_KEY`, then config. Add the `openai` dependency to `pyproject.toml`. Queue voice jobs when the bot is busy. | | |
| TASK-031 | Add `/voice status|remove` and CLI `voice set|remove|status`. Never accept the API key in a Discord message. Report clear errors for a missing key or a failed transcription. | | |

### Implementation Phase 8

- GOAL-008: Add git worktree isolation and review buttons.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-032 | Create `opencord/service/worktree_service.py` with `sanitize_branch_name`, `branch_exists`, `create_worktree`, and `remove_worktree`. Add `/work branch description`. Create the worktree under `<project>/worktrees/<branch>`, store the mapping, create a thread, and pass the worktree path as the per-run directory. | | |
| TASK-033 | Add a Delete button to the worktree card. Run `git worktree remove --force`, optionally delete the branch, archive the thread, and clear the mapping. | | |
| TASK-034 | Add a Create PR button. Run `git push -u origin <branch>` and `gh pr create` when `gh` is available. Otherwise reply with the compare URL. Never run shell strings. | | |
| TASK-035 | Make `/diff` resolve the worktree path first, then the channel project. Add a test for both resolution paths. | | |

### Implementation Phase 9

- GOAL-009: Move to a persistent OpenCode server, add streaming, and finish session features.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-036 | Create `opencord/service/serve_manager.py`. Spawn `opencode serve --port <p> --hostname 127.0.0.1` per project and model. Instance key is `project_path + model`. Add a readiness probe, a process registry, and shutdown on gateway stop. Add `tests/test_serve_manager.py` with a mocked process. | | |
| TASK-037 | Add `/setports min max`. Persist the range in `StateStore.port_range`. Validate that the range is free before saving. | | |
| TASK-038 | Create `opencord/client/sse_client.py` using `aiohttp`. Subscribe to `/event`. Forward part updates to the activity card at most once per second. Complete the turn on session idle. Add `aiohttp` to `pyproject.toml`. | | |
| TASK-039 | Forward `OPENCODE_SERVER_PASSWORD` and `OPENCODE_SERVER_USERNAME` as HTTP Basic auth on session calls, the SSE stream, and readiness probes. Return a clear 401 message. | | |
| TASK-040 | Add stale session recovery. When the runtime session is missing, recreate it in the same directory and update the mapping without losing thread metadata. | | |
| TASK-041 | Add `/session attach` with a select menu. List sessions for the project. Warn when a session is already mapped to another thread. Set `fresh_context` to false on attach. | | |

### Implementation Phase 10

- GOAL-010: Rewrite the README so installation comes first and the code explanation stays short.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-042 | Rewrite `README.md` using the outline below. Remove the Mermaid diagrams and the long request/response lifecycle block. Keep one short code explanation section. | Yes | 2026-12-07 |

Target README outline, in order:

1. Title, one-line pitch, and badges.
2. **Install** first: prerequisites, clone, virtual environment, `pip install -e ".[dev]"`, `.env` setup, and run. Give Windows and macOS/Linux commands.
3. **Discord bot setup**: numbered steps from the Developer Portal to the invite.
4. **OpenCode setup**: install, authenticate, and set `OPENCORD_EXECUTABLE` on Windows.
5. **Configuration**: environment variable table and `config.yaml` example.
6. **Usage**: mention, DM, threads, activity card, Cancel, permission buttons, and the slash commands added by this plan.
7. **Commands reference**: one table, one row per command.
8. **Troubleshooting**: symptom and check table.
9. **How it works**: short prose only, no diagrams. Explain the Discord to adapter to service to `opencode api` or `opencode serve` flow in a few sentences.
10. **Project structure**: directory tree with one line per module.
11. **Contributing**: state that contributions are open to everyone, then list the steps.
12. **License**: MIT, last section.

## 3. Alternatives

- **ALT-001**: Use text prefix commands such as `!diff` instead of slash commands. Rejected because slash commands give validation, autocomplete, and ephemeral replies.
- **ALT-002**: Post a separate prompt echo message before each run. Rejected because the activity card already shows the inquiry.
- **ALT-003**: Keep only per-call `opencode api` and skip a persistent server. Rejected for the long term because it blocks SSE streaming and session attach. Phases 1 to 8 still work on the current architecture.
- **ALT-004**: Copy the TypeScript and npm stack from remote-opencode. Rejected because OpenCord stays Python and `discord.py`.
- **ALT-005**: Bind the OpenCode server to `0.0.0.0` to simplify access. Rejected for security. Loopback only.

## 4. Dependencies

- **DEP-001**: `discord.py` 2.4 or newer for `app_commands` and select menus.
- **DEP-002**: OpenCode CLI with `opencode api` for phases 1 to 8 and `opencode serve` for phase 9.
- **DEP-003**: Git CLI on the host for worktrees and diff.
- **DEP-004**: `gh` CLI for the Create PR button. Optional, with a compare URL fallback.
- **DEP-005**: OpenAI API key for voice transcription. Optional.
- **DEP-006**: `aiohttp` for the SSE client in phase 9.
- **DEP-007**: Docker for container deployment. Optional.

## 5. Files

- **FILE-001**: `README.md`, rewritten in phase 10.
- **FILE-002**: `CHANGELOG.md`, new.
- **FILE-003**: `CONTRIBUTING.md`, new.
- **FILE-004**: `Dockerfile`, new.
- **FILE-005**: `docker-compose.yml`, new.
- **FILE-006**: `.dockerignore`, new.
- **FILE-007**: `opencord/service/state_store.py`, new shared JSON store.
- **FILE-008**: `opencord/client/discord_commands.py`, new command tree.
- **FILE-009**: `opencord/service/queue_service.py`, new queue.
- **FILE-010**: `opencord/service/project_service.py`, new project and binding logic.
- **FILE-011**: `opencord/service/worktree_service.py`, new git worktree logic.
- **FILE-012**: `opencord/service/voice_service.py`, new Whisper client.
- **FILE-013**: `opencord/service/model_service.py`, new model catalog.
- **FILE-014**: `opencord/service/serve_manager.py`, new server process manager.
- **FILE-015**: `opencord/client/sse_client.py`, new SSE client.
- **FILE-016**: `opencord/setup/wizard.py`, new interactive setup.
- **FILE-017**: `opencord/service/discord_service.py`, trigger rules and reactions.
- **FILE-018**: `opencord/service/opencode_service.py`, sessions, fallback, token footer.
- **FILE-019**: `opencord/service/message_service.py`, formatting and truncation.
- **FILE-020**: `opencord/service/activity_service.py`, card state and branch header.
- **FILE-021**: `opencord/client/discord_adapter.py`, embed, buttons, edit fallback.
- **FILE-022**: `opencord/client/opencode_adapter.py`, per-run directory and server mode.
- **FILE-023**: `opencord/client/base_adapter.py`, protocols for new adapter calls.
- **FILE-024**: `opencord/configuration/config_reader.py`, new settings and validation.
- **FILE-025**: `opencord/configuration/config.yaml`, new settings.
- **FILE-026**: `opencord/common/common_constants.py`, new constants.
- **FILE-027**: `opencord/common/common_helpers.py`, branch, proxy, permissions, snowflake helpers.
- **FILE-028**: `opencord/models/activity.py`, branch field.
- **FILE-029**: `opencord/models/response.py`, token and cost fields.
- **FILE-030**: `opencord/main.py`, CLI subcommands and proxy setup.
- **FILE-031**: `opencord/service/gateway_service.py`, wiring for commands, queue, voice, server.
- **FILE-032**: `pyproject.toml`, new dependencies.
- **FILE-033**: `.env.example`, new variables.

## 6. Testing

- **TEST-001**: `tests/test_discord_service.py` covers reaction states for queued, busy, cancel, and failure paths.
- **TEST-002**: `tests/test_discord_adapter.py` covers card edit failure falling back to a new message.
- **TEST-003**: `tests/test_message_service.py` covers mobile formatting and tail truncation boundaries.
- **TEST-004**: `tests/test_opencode_service.py` covers token and cost footer parsing with and without values.
- **TEST-005**: `tests/test_config_reader.py` covers snowflake filtering and proxy environment setup.
- **TEST-006**: `tests/test_state_store.py` covers atomic writes, concurrent writes, and migration from `sessions.json`.
- **TEST-007**: `tests/test_commands.py` covers command registration, sync, and passthrough trigger rules.
- **TEST-008**: `tests/test_queue_service.py` covers FIFO order, pause, resume, clear, and both settings.
- **TEST-009**: `tests/test_project_service.py` covers alias validation, duplicate rejection, and channel binding.
- **TEST-010**: `tests/test_worktree_service.py` covers branch sanitization and create and remove calls with mocked git.
- **TEST-011**: `tests/test_voice_service.py` covers size rejection, timeouts, missing key, and empty transcript.
- **TEST-012**: `tests/test_serve_manager.py` covers port selection, readiness failure, and shutdown.
- **TEST-013**: `tests/test_sse_client.py` covers event parsing, idle completion, and auth headers.

## 7. Risks & Assumptions

- **RISK-001**: Discord rate limits may throttle frequent card edits during SSE streaming. Mitigation: cap edits at one per second and coalesce updates.
- **RISK-002**: Long worktree paths may exceed Windows path limits. Mitigation: validate path length and document short project roots.
- **RISK-003**: Spawned `opencode serve` processes may leak on crash. Mitigation: process registry plus shutdown hooks and a startup orphan sweep.
- **RISK-004**: Voice transcription sends audio to a third party. Mitigation: keep it opt-in and document the privacy impact.
- **RISK-005**: Concurrent state writes may corrupt JSON. Mitigation: single `StateStore` instance, async lock, and atomic replace.
- **RISK-006**: Guild slash command sync can take time to propagate. Mitigation: deploy per guild and document the delay.
- **ASSUMPTION-001**: The OpenCode API shapes for session messages, idle, and models stay stable.
- **ASSUMPTION-002**: Users run OpenCord on a machine with git installed.
- **ASSUMPTION-003**: The bot has thread creation and message history permissions in target channels.
- **ASSUMPTION-004**: Existing users keep `sessions.json`; the migration must preserve it.

## 8. Related Specifications / Further Reading

- [remote-opencode README](https://github.com/bevibing/remote-opencode)
- [remote-opencode CHANGELOG](https://github.com/bevibing/remote-opencode/blob/main/CHANGELOG.md)
- [discord.py app_commands documentation](https://discordpy.readthedocs.io/en/stable/interactions/api.html)
- [Diátaxis documentation framework](https://diataxis.fr/)
- [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
