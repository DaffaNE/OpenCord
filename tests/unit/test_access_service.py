"""Allowlist service tests.

Every test uses a temporary state file, so stored allowlists never leak
between tests or into the working directory.
"""

import asyncio

import pytest

from opencord.common.exceptions import ServiceError
from opencord.service.access_service import AccessService
from opencord.service.state_store import StateStore

pytestmark = [pytest.mark.unit, pytest.mark.service]

USER_A = "111222333444555666"
USER_B = "777888999000111222"
USER_C = "333444555666777888"


def _run(coroutine):
    """Run one coroutine to completion."""

    return asyncio.run(coroutine)


@pytest.fixture
def store(tmp_path):
    """Return a state store backed by a temporary file."""

    return StateStore(path=tmp_path / "state.json", legacy_sessions_path=None)


class TestAccessService:
    """Stored allowlist precedence, validation, and mutation rules."""

    def test_empty_everything_should_allow_anyone(self, store):
        """No stored users and no fallback means open access."""

        access = AccessService(store=store)

        assert _run(access.allowed_users()) == ()
        assert _run(access.is_allowed(USER_A)) is True

    def test_fallback_should_apply_when_store_is_empty(self, store):
        """The environment allowlist applies until a user is stored."""

        access = AccessService(store=store, fallback=frozenset({USER_A}))

        assert _run(access.allowed_users()) == (USER_A,)
        assert _run(access.is_allowed(USER_A)) is True
        assert _run(access.is_allowed(USER_B)) is False

    def test_stored_users_should_win_over_fallback(self, store):
        """A stored allowlist replaces the environment value."""

        _run(store.set_section("allowed_users", [USER_B]))
        access = AccessService(store=store, fallback=frozenset({USER_A}))

        assert _run(access.allowed_users()) == (USER_B,)
        assert _run(access.is_allowed(USER_A)) is False

    def test_add_should_persist_and_keep_fallback(self, store):
        """Adding a user copies the fallback into the stored list."""

        access = AccessService(store=store, fallback=frozenset({USER_A}))

        assert _run(access.add(USER_B)) is True
        assert _run(access.allowed_users()) == (USER_A, USER_B)
        assert _run(store.get_section("allowed_users")) == [USER_A, USER_B]

    def test_add_should_report_duplicate(self, store):
        """Adding a listed user returns False and writes nothing."""

        access = AccessService(store=store, fallback=frozenset({USER_A}))

        assert _run(access.add(USER_A)) is False
        assert _run(store.get_section("allowed_users")) == []

    def test_add_should_reject_invalid_id(self, store):
        """A non-snowflake is refused with a clear error."""

        access = AccessService(store=store)

        with pytest.raises(ServiceError):
            _run(access.add("not-an-id"))

    def test_add_should_trim_whitespace(self, store):
        """Surrounding whitespace is removed before validation."""

        access = AccessService(store=store)

        assert _run(access.add(f"  {USER_A}  ")) is True
        assert _run(access.allowed_users()) == (USER_A,)

    def test_remove_should_delete_user(self, store):
        """Removing one of two users keeps the other."""

        _run(store.set_section("allowed_users", [USER_A, USER_B]))
        access = AccessService(store=store)

        assert _run(access.remove(USER_A)) is True
        assert _run(access.allowed_users()) == (USER_B,)

    def test_remove_should_refuse_last_user(self, store):
        """The last user cannot be removed."""

        _run(store.set_section("allowed_users", [USER_A]))
        access = AccessService(store=store)

        with pytest.raises(ServiceError):
            _run(access.remove(USER_A))
        assert _run(access.allowed_users()) == (USER_A,)

    def test_remove_should_refuse_unknown_user(self, store):
        """Removing a user who is not listed is an error."""

        _run(store.set_section("allowed_users", [USER_A, USER_B]))
        access = AccessService(store=store)

        with pytest.raises(ServiceError):
            _run(access.remove(USER_C))

    def test_remove_should_seed_from_fallback(self, store):
        """Removing with only a fallback writes the reduced list to state."""

        access = AccessService(store=store, fallback=frozenset({USER_A, USER_B}))

        assert _run(access.remove(USER_A)) is True
        assert _run(access.allowed_users()) == (USER_B,)
        assert _run(store.get_section("allowed_users")) == [USER_B]
