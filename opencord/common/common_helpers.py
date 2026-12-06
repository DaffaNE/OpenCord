"""Small, focused, reusable helpers."""

from __future__ import annotations

import os
import re
from pathlib import Path

from opencord.common.common_constants import (
    DEFAULT_CHUNK_SIZE,
    SESSION_KEY_CHANNEL,
    SESSION_KEY_DM,
)

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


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
