# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-08

### Added

- Shared JSON state store (`state.json`) with an async lock, atomic replace, and
  import of legacy `sessions.json` thread sessions on first load.
- Slash command tree with `sync`, `deploy`, and `undeploy`, plus `opencord
  deploy` and `opencord undeploy` CLI commands.
- `/allow add`, `/allow remove`, and `/allow list` slash commands with ephemeral
  replies. The last allowed user cannot be removed.
- Interactive setup wizard that writes `.env`, validates the result, and prints
  the Discord invite URL without echoing the token.
- CLI subcommands `start`, `setup`, `config`, `deploy`, and `undeploy`. A bare
  `python -m opencord` still starts the gateway.

### Fixed

- State writes harden only a folder the store creates. An existing working
  directory keeps its permissions.

## [0.2.0] - 2026-12-07

### Added

- Reaction states on the trigger message. Queued, busy, failed, done, and cancel
  states each use a distinct emoji.
- Branch and model footer on the live activity card.
- Mobile formatter that collapses blank lines and normalizes line endings.
- Tail truncation for long replies. The first line and the end of the reply are
  kept with a `...(truncated)...` marker.
- Token and cost footer on replies when OpenCode reports usage.
- Snowflake validation for `discord.allowed_users`. Invalid entries are dropped
  with a warning.
- Permission hardening for the session state file and its directory on POSIX
  hosts.
- Proxy environment support. Loopback hosts always bypass the proxy.
- `Dockerfile`, `docker-compose.yml`, and `.dockerignore`.
- `CONTRIBUTING.md` and `CHANGELOG.md`.

### Changed

- A failed activity card edit now reposts the card as plain text instead of
  leaving a stale message.
- The README now leads with installation and usage. Diagrams are removed.

### Fixed

- The built wheel now includes `config.yaml`, so non-editable installs and the
  container image start with the default configuration.

## [0.1.2] - 2026-12-06

### Fixed

- The activity card no longer shows log lines from earlier sessions.

## [0.1.1] - 2026-12-06

### Added

- Project landing page in `index.html`, with `index.php` for PHP hosts.

### Changed

- Fallback messages use neutral wording.
- Version strings in `pyproject.toml`, `config.yaml`, and the config reader
  match `APP_VERSION`.

## [0.1.0] - 2026-12-05

### Added

- Initial Discord to OpenCode CLI gateway.
- Mention and direct message triggers.
- Access control through `discord.allowed_users`.
- YAML configuration with environment variable overrides.

[0.3.0]: https://github.com/DaffaNE/OpenCord/compare/0.2.0...0.3.0
[0.2.0]: https://github.com/DaffaNE/OpenCord/compare/0.1.2...0.2.0
[0.1.2]: https://github.com/DaffaNE/OpenCord/releases/tag/0.1.2
[0.1.1]: https://github.com/DaffaNE/OpenCord/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/DaffaNE/OpenCord/releases/tag/v0.1.0
