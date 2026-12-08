"""Shared state store tests.

The store writes to temporary paths only, so tests never touch repository
state or the real ``sessions.json``.
"""

import asyncio
import json

import pytest

from opencord.common.exceptions import ServiceError
from opencord.service.state_store import DEFAULT_SECTIONS, StateStore

pytestmark = [pytest.mark.unit, pytest.mark.service]


def _run(coroutine):
    """Run one coroutine to completion."""

    return asyncio.run(coroutine)


class TestStateStore:
    """Loading, reading, and atomic writing of the shared state file."""

    def test_defaults_should_expose_every_section(self, tmp_path):
        """A fresh store exposes all documented top-level keys."""

        store = StateStore(path=tmp_path / "state.json")

        snapshot = _run(store.snapshot())

        assert set(snapshot) == set(DEFAULT_SECTIONS)
        assert snapshot["port_range"] == {"min": 4096, "max": 4199}

    def test_set_and_get_should_persist_to_disk(self, tmp_path):
        """A write survives a new store instance and leaves no temp file."""

        path = tmp_path / "state.json"
        first = StateStore(path=path, legacy_sessions_path=None)

        _run(first.set_section("allowed_users", ["111222333444555666"]))
        second = StateStore(path=path, legacy_sessions_path=None)

        assert _run(second.get_section("allowed_users")) == [
            "111222333444555666"
        ]
        assert not (tmp_path / "state.json.tmp").exists()

    def test_legacy_sessions_should_import_once(self, tmp_path):
        """The first load copies sessions.json into thread_sessions."""

        legacy = tmp_path / "sessions.json"
        legacy.write_text(json.dumps({"ch:1": "ses_one"}), encoding="utf-8")
        path = tmp_path / "state.json"

        store = StateStore(path=path, legacy_sessions_path=legacy)
        _run(store.load())

        assert _run(store.get_section("thread_sessions")) == {
            "ch:1": "ses_one"
        }
        assert path.exists()

    def test_legacy_sessions_should_not_override_existing_state(self, tmp_path):
        """An existing state file wins over the legacy session file."""

        legacy = tmp_path / "sessions.json"
        legacy.write_text(json.dumps({"ch:2": "ses_legacy"}), encoding="utf-8")
        path = tmp_path / "state.json"
        path.write_text(
            json.dumps({"thread_sessions": {"ch:2": "ses_state"}}),
            encoding="utf-8",
        )

        store = StateStore(path=path, legacy_sessions_path=legacy)
        _run(store.load())

        assert _run(store.get_section("thread_sessions")) == {
            "ch:2": "ses_state"
        }

    def test_malformed_state_should_reset_to_defaults(self, tmp_path):
        """Invalid JSON is ignored instead of crashing the gateway."""

        path = tmp_path / "state.json"
        path.write_text("{not json", encoding="utf-8")

        store = StateStore(path=path, legacy_sessions_path=None)

        assert _run(store.snapshot()) == DEFAULT_SECTIONS

    def test_wrong_section_type_should_reset(self, tmp_path):
        """A section with the wrong type falls back to its default."""

        path = tmp_path / "state.json"
        path.write_text(
            json.dumps({"allowed_users": {"bad": "shape"}}), encoding="utf-8"
        )

        store = StateStore(path=path, legacy_sessions_path=None)

        assert _run(store.get_section("allowed_users")) == []

    def test_unknown_section_should_raise(self, tmp_path):
        """An unknown section name is a clear error."""

        store = StateStore(path=tmp_path / "state.json")

        with pytest.raises(ServiceError):
            _run(store.get_section("missing"))

    def test_get_should_return_default_for_missing_key(self, tmp_path):
        """A missing key returns the value the caller supplied."""

        store = StateStore(path=tmp_path / "state.json")

        assert _run(store.get("projects", "absent", "fallback")) == "fallback"

    def test_set_should_reject_list_section(self, tmp_path):
        """Key helpers refuse sections that are not mappings."""

        store = StateStore(path=tmp_path / "state.json")

        with pytest.raises(ServiceError):
            _run(store.set("allowed_users", "x", "y"))

    def test_delete_should_reject_list_section(self, tmp_path):
        """Deleting from a list section is a clear error."""

        store = StateStore(path=tmp_path / "state.json")

        with pytest.raises(ServiceError):
            _run(store.delete("allowed_users", "x"))

    def test_non_object_root_should_reset_to_defaults(self, tmp_path):
        """A JSON array at the root is ignored."""

        path = tmp_path / "state.json"
        path.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")

        store = StateStore(path=path, legacy_sessions_path=None)

        assert _run(store.snapshot()) == DEFAULT_SECTIONS

    def test_unreadable_legacy_file_should_be_ignored(self, tmp_path):
        """A corrupt sessions file does not stop startup."""

        legacy = tmp_path / "sessions.json"
        legacy.write_text("{oops", encoding="utf-8")
        path = tmp_path / "state.json"

        store = StateStore(path=path, legacy_sessions_path=legacy)
        _run(store.load())

        assert _run(store.get_section("thread_sessions")) == {}
        assert not path.exists()

    def test_empty_legacy_file_should_be_ignored(self, tmp_path):
        """An empty sessions object imports nothing."""

        legacy = tmp_path / "sessions.json"
        legacy.write_text(json.dumps({}), encoding="utf-8")
        path = tmp_path / "state.json"

        store = StateStore(path=path, legacy_sessions_path=legacy)
        _run(store.load())

        assert _run(store.get_section("thread_sessions")) == {}
        assert not path.exists()

    def test_set_section_should_reject_wrong_type(self, tmp_path):
        """Replacing a mapping with a list is rejected."""

        store = StateStore(path=tmp_path / "state.json")

        with pytest.raises(ServiceError):
            _run(store.set_section("projects", []))

    def test_get_and_set_should_work_on_mappings(self, tmp_path):
        """The key helpers read and write mapping sections."""

        store = StateStore(path=tmp_path / "state.json")

        _run(store.set("projects", "demo", {"path": "/tmp/demo"}))
        assert _run(store.get("projects", "demo")) == {"path": "/tmp/demo"}

        _run(store.delete("projects", "demo"))
        assert _run(store.get("projects", "demo")) is None

    def test_delete_should_report_missing_key(self, tmp_path):
        """Deleting an unknown key returns False."""

        store = StateStore(path=tmp_path / "state.json")

        assert _run(store.delete("projects", "missing")) is False

    def test_snapshot_should_be_a_copy(self, tmp_path):
        """Mutating a snapshot does not change the store."""

        store = StateStore(path=tmp_path / "state.json")

        snapshot = _run(store.snapshot())
        snapshot["allowed_users"].append("111222333444555666")

        assert _run(store.get_section("allowed_users")) == []

    def test_load_should_use_environment_paths(self, tmp_path, monkeypatch):
        """Environment variables select the state and legacy paths."""

        state_path = tmp_path / "env-state.json"
        legacy_path = tmp_path / "env-sessions.json"
        legacy_path.write_text(
            json.dumps({"dm:1": "ses_env"}), encoding="utf-8"
        )
        monkeypatch.setenv("OPENCORD_STATE", str(state_path))
        monkeypatch.setenv("OPENCORD_LEGACY_SESSIONS", str(legacy_path))

        store = StateStore()
        _run(store.load())

        assert store.path == state_path
        assert _run(store.get_section("thread_sessions")) == {
            "dm:1": "ses_env"
        }


class TestStatePermissions:
    """Permission hardening applies to the file, not an existing folder."""

    def test_write_should_harden_only_the_state_file(self, tmp_path, monkeypatch):
        """An existing parent folder keeps its current mode."""

        calls = []
        monkeypatch.setattr(
            "opencord.service.state_store.harden_permissions",
            lambda path, is_dir: calls.append((path, is_dir)) or True,
        )
        path = tmp_path / "state.json"

        _run(StateStore(path=path, legacy_sessions_path=None).set_section(
            "allowed_users", []
        ))

        assert (path, False) in calls
        assert all(is_dir is False for _, is_dir in calls)

    def test_write_should_harden_a_created_folder(self, tmp_path, monkeypatch):
        """A folder the store creates is restricted to its owner."""

        calls = []
        monkeypatch.setattr(
            "opencord.service.state_store.harden_permissions",
            lambda path, is_dir: calls.append((path, is_dir)) or True,
        )
        folder = tmp_path / "new-state"
        path = folder / "state.json"

        _run(StateStore(
            path=path, legacy_sessions_path=None
        ).set_section("allowed_users", []))

        assert (folder, True) in calls
        assert (path, False) in calls
