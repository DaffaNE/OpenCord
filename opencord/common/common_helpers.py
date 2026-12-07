"""Small, focused, reusable helpers."""

from __future__ import annotations

import logging
import os
import re
import subprocess
from pathlib import Path

from opencord.common.common_constants import (
    DEFAULT_CHUNK_SIZE,
    SESSION_KEY_CHANNEL,
    SESSION_KEY_DM,
)

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_SNOWFLAKE_PATTERN = re.compile(r"^\d{17,20}$")
_LOOPBACK_NO_PROXY = ("localhost", "127.0.0.1", "::1")

_logger = logging.getLogger(__name__)
_permission_hardening_skipped = False


def expand_env(value: str) -> str:
    """Replace ``${NAME}`` placeholders with environment values.

    Missing variables expand to an empty string so validation can report the
    problem with a clear message.
    """

    return _ENV_PATTERN.sub(lambda match: os.environ.get(match.group(1), ""), value)


def expand_env_in_tree(value: object) -> object:
    """Recursively expand environment placeholders in strings."""

    if isinstance(value, str):
        return expand_env(value)
    if isinstance(value, dict):
        return {key: expand_env_in_tree(item) for key, item in value.items()}
    if isinstance(value, list):
        return [expand_env_in_tree(item) for item in value]
    return value


def parse_csv(value: str | None) -> frozenset[str]:
    """Parse a comma-separated string into a set of trimmed values."""

    if not value:
        return frozenset()
    return frozenset(part.strip() for part in value.split(",") if part.strip())


def chunk_text(text: str, size: int = DEFAULT_CHUNK_SIZE) -> list[str]:
    """Split text into Discord-sized chunks, preferring line boundaries."""

    if size <= 0:
        raise ValueError("chunk size must be positive")
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= size:
            chunks.append(remaining)
            break
        cut = remaining.rfind("\n", 0, size)
        if cut < size // 2:
            cut = size
        chunks.append(remaining[:cut])
        remaining = remaining[cut:].lstrip("\n")
    return chunks


def ensure_directory(path: str | Path) -> Path:
    """Create a directory if needed and return it as a Path."""

    directory = Path(path).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def coerce_bool(value: object) -> bool:
    """Convert common truthy and falsy representations to bool."""

    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def build_session_key(is_dm: bool, identifier: str) -> str:
    """Build a stable session key for a DM or a guild channel."""

    prefix = SESSION_KEY_DM if is_dm else SESSION_KEY_CHANNEL
    return f"{prefix}:{identifier}"


def truncate_for_log(text: str, limit: int = 200) -> str:
    """Shorten text before writing it to a log."""

    return text if len(text) <= limit else text[:limit] + "..."


def is_snowflake(value: str | None) -> bool:
    """Return True when a value looks like a Discord snowflake ID."""

    return bool(value) and bool(_SNOWFLAKE_PATTERN.fullmatch(str(value).strip()))


def harden_permissions(path: str | Path, is_dir: bool) -> bool:
    """Restrict a state file or directory to its owner.

    Windows ACLs ignore POSIX mode bits, so the call is a no-op there. It logs
    once at debug level to avoid repeating the same message on every write.
    """

    global _permission_hardening_skipped
    if os.name == "nt":
        if not _permission_hardening_skipped:
            _logger.debug("Skipping permission hardening on Windows")
            _permission_hardening_skipped = True
        return False
    target = Path(path).expanduser()
    if not target.exists():
        return False
    mode = 0o700 if is_dir else 0o600
    try:
        os.chmod(target, mode)
    except OSError as exc:
        _logger.warning("Could not harden permissions on %s: %s", target, exc)
        return False
    return True


def _env_value(names: tuple[str, ...]) -> str:
    """Return the first non-empty environment value from a name list."""

    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def _merge_no_proxy(existing: str) -> str:
    """Append loopback hosts to a NO_PROXY value without duplicates."""

    values: list[str] = []
    for part in re.split(r"[,\s]+", existing or ""):
        item = part.strip()
        if item and item not in values:
            values.append(item)
    for item in _LOOPBACK_NO_PROXY:
        if item not in values:
            values.append(item)
    return ",".join(values)


def apply_proxy_env() -> bool:
    """Normalize proxy environment variables for child processes.

    ``ALL_PROXY`` fills the HTTP and HTTPS slots when they are missing. Loopback
    hosts always bypass the proxy so local OpenCode traffic stays direct.
    Returns True when at least one proxy value was applied.
    """

    all_proxy = _env_value(("ALL_PROXY", "all_proxy"))
    http_proxy = _env_value(("HTTP_PROXY", "http_proxy")) or all_proxy
    https_proxy = (
        _env_value(("HTTPS_PROXY", "https_proxy")) or http_proxy or all_proxy
    )
    if not http_proxy and not https_proxy:
        return False

    for upper, lower, value in (
        ("HTTP_PROXY", "http_proxy", http_proxy),
        ("HTTPS_PROXY", "https_proxy", https_proxy),
        ("ALL_PROXY", "all_proxy", all_proxy),
    ):
        if value:
            os.environ[upper] = value
            os.environ[lower] = value

    no_proxy = _merge_no_proxy(_env_value(("NO_PROXY", "no_proxy")))
    os.environ["NO_PROXY"] = no_proxy
    os.environ["no_proxy"] = no_proxy
    return True


def current_branch(directory: str | Path) -> str:
    """Return the current git branch for a directory, or an empty string."""

    target = Path(directory).expanduser()
    if not target.is_dir():
        return ""
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=target,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if completed.returncode != 0:
        return ""
    branch = completed.stdout.strip()
    return "" if branch == "HEAD" else branch
