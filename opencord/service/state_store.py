"""Shared JSON state store with atomic, lock-protected writes."""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import os
from pathlib import Path
from typing import Any

from opencord.common.common_helpers import ensure_directory, harden_permissions
from opencord.common.exceptions import ServiceError

DEFAULT_STATE_PATH = "state.json"
LEGACY_SESSIONS_PATH = "sessions.json"
STATE_PATH_ENV = "OPENCORD_STATE"
LEGACY_SESSIONS_ENV = "OPENCORD_LEGACY_SESSIONS"
_UNSET = object()

DEFAULT_SECTIONS: dict[str, Any] = {
    "projects": {},
    "bindings": {},
    "thread_sessions": {},
    "worktree_mappings": {},
    "queue_settings": {},
    "passthrough": {},
    "channel_models": {},
    "allowed_users": [],
    "port_range": {"min": 4096, "max": 4199},
}


def _resolve_path(
    path: str | Path | None, env_name: str, default: str
) -> Path:
    """Accept an explicit path, an environment override, or the default."""

    if path is not None:
        return Path(path).expanduser()
    return Path(os.environ.get(env_name, default)).expanduser()


class StateStore:
    """Persist shared OpenCord state in one JSON document.

    Reads and writes share one async lock. Writes go to a temporary file and
    replace the real file atomically, so a crash cannot truncate the state.
    """

    def __init__(
        self,
        path: str | Path | None = None,
        legacy_sessions_path: Any = _UNSET,
        logger: logging.Logger | None = None,
    ) -> None:
        self.path = _resolve_path(path, STATE_PATH_ENV, DEFAULT_STATE_PATH)
        legacy = (
            os.environ.get(LEGACY_SESSIONS_ENV, LEGACY_SESSIONS_PATH)
            if legacy_sessions_path is _UNSET
            else legacy_sessions_path
        )
        self._legacy_path = Path(legacy).expanduser() if legacy else None
        self._logger = logger or logging.getLogger(__name__)
        self._data: dict[str, Any] = self._default_data()
        self._lock = asyncio.Lock()
        self._loaded = False

    @staticmethod
    def _default_data() -> dict[str, Any]:
        """Return a fresh copy of the empty state document."""

        return copy.deepcopy(DEFAULT_SECTIONS)

    @property
    def is_loaded(self) -> bool:
        """Whether the state file has been read into memory."""

        return self._loaded

    async def load(self) -> None:
        """Read the state file and import legacy sessions on first use."""

        async with self._lock:
            if self._ensure_loaded():
                self._write_locked()

    async def snapshot(self) -> dict[str, Any]:
        """Return a deep copy of the whole state document."""

        async with self._lock:
            self._ensure_loaded()
            return copy.deepcopy(self._data)

    async def get_section(self, name: str) -> Any:
        """Return a deep copy of one top-level section."""

        async with self._lock:
            self._ensure_loaded()
            return copy.deepcopy(self._require_section(name))

    async def set_section(self, name: str, value: Any) -> None:
        """Replace one top-level section and persist the change."""

        async with self._lock:
            self._ensure_loaded()
            default = self._require_section(name)
            if not isinstance(value, type(default)):
                raise ServiceError(
                    f"State section {name!r} must be a {type(default).__name__}"
                )
            self._data[name] = copy.deepcopy(value)
            self._write_locked()

    async def get(self, section: str, key: str, default: Any = None) -> Any:
        """Return one value from a mapping section."""

        async with self._lock:
            self._ensure_loaded()
            values = self._require_section(section)
            if not isinstance(values, dict):
                raise ServiceError(f"State section {section!r} is not a mapping")
            return copy.deepcopy(values.get(key, default))

    async def set(self, section: str, key: str, value: Any) -> None:
        """Store one value in a mapping section and persist the change."""

        async with self._lock:
            self._ensure_loaded()
            values = self._require_section(section)
            if not isinstance(values, dict):
                raise ServiceError(f"State section {section!r} is not a mapping")
            values[key] = copy.deepcopy(value)
            self._write_locked()

    async def delete(self, section: str, key: str) -> bool:
        """Remove one value from a mapping section. Returns whether it existed."""

        async with self._lock:
            self._ensure_loaded()
            values = self._require_section(section)
            if not isinstance(values, dict):
                raise ServiceError(f"State section {section!r} is not a mapping")
            if key not in values:
                return False
            del values[key]
            self._write_locked()
            return True

    def _require_section(self, name: str) -> Any:
        """Return a known section or raise a clear error."""

        if name not in self._data:
            raise ServiceError(f"Unknown state section: {name!r}")
        return self._data[name]

    def _ensure_loaded(self) -> bool:
        """Load state once. Returns True when legacy sessions were imported."""

        if self._loaded:
            return False
        self._data = self._read_state()
        imported = self._import_legacy_sessions()
        self._loaded = True
        return imported

    def _read_state(self) -> dict[str, Any]:
        """Read the state file, resetting malformed sections to defaults."""

        data = self._default_data()
        if not self.path.exists():
            return data
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            self._logger.warning(
                "Ignoring unreadable state file %s: %s", self.path, exc
            )
            return data
        if not isinstance(loaded, dict):
            self._logger.warning(
                "Ignoring state file %s: the root is not an object", self.path
            )
            return data
        for name, default in DEFAULT_SECTIONS.items():
            if name not in loaded:
                continue
            value = loaded[name]
            if isinstance(value, type(default)):
                data[name] = value
            else:
                self._logger.warning(
                    "Resetting state section %r: expected %s",
                    name,
                    type(default).__name__,
                )
        return data

    def _import_legacy_sessions(self) -> bool:
        """Copy sessions.json into thread_sessions on the first load only."""

        if self.path.exists() or self._legacy_path is None:
            return False
        if not self._legacy_path.exists():
            return False
        try:
            legacy = json.loads(self._legacy_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            self._logger.warning(
                "Ignoring unreadable session file %s: %s", self._legacy_path, exc
            )
            return False
        if not isinstance(legacy, dict) or not legacy:
            return False
        sessions = self._data["thread_sessions"]
        imported = 0
        for key, value in legacy.items():
            if isinstance(value, str) and key not in sessions:
                sessions[key] = value
                imported += 1
        if imported:
            self._logger.info(
                "Imported %d session(s) from %s", imported, self._legacy_path
            )
        return imported > 0

    def _write_locked(self) -> None:
        """Write the state document atomically. The caller holds the lock."""

        parent = self.path.parent
        created_parent = not parent.exists()
        ensure_directory(parent)
        if created_parent:
            harden_permissions(parent, is_dir=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(
            json.dumps(self._data, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self.path)
        harden_permissions(self.path, is_dir=False)
