"""Reusable helper unit tests."""

import os
from pathlib import Path

import pytest

from opencord.common.common_helpers import (
    apply_proxy_env,
    build_session_key,
    chunk_text,
    coerce_bool,
    current_branch,
    ensure_directory,
    expand_env,
    expand_env_in_tree,
    harden_permissions,
    is_snowflake,
    parse_csv,
    truncate_for_log,
)
from tests.constants.test_constants import (
    EXPECTED_SESSION_KEY_CHANNEL,
    EXPECTED_SESSION_KEY_DM,
)

pytestmark = [pytest.mark.unit]


class TestCommonHelpers:
    """Focused helpers used across all layers."""

    def test_expand_env_should_replace_known_variable(self, monkeypatch):
        """Known placeholders resolve from the environment."""

        monkeypatch.setenv("OPENCORD_TEST_VALUE", "resolved")

        assert expand_env("prefix-${OPENCORD_TEST_VALUE}") == "prefix-resolved"

    def test_expand_env_should_blank_unknown_variable(self, monkeypatch):
        """Unknown placeholders resolve to an empty string."""

        monkeypatch.delenv("OPENCORD_MISSING", raising=False)

        assert expand_env("x${OPENCORD_MISSING}y") == "xy"

    def test_expand_env_in_tree_should_handle_nested_values(self, monkeypatch):
        """Nested mappings and lists are expanded recursively."""

        monkeypatch.setenv("OPENCORD_TEST_VALUE", "v")

        result = expand_env_in_tree(
            {"a": ["${OPENCORD_TEST_VALUE}", 2], "b": {"c": "${OPENCORD_TEST_VALUE}"}}
        )

        assert result == {"a": ["v", 2], "b": {"c": "v"}}

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("a,b,c", {"a", "b", "c"}), (" a , , b ", {"a", "b"}), ("", set())],
        ids=["simple", "trimmed", "empty"],
    )
    def test_parse_csv_should_return_trimmed_set(self, raw, expected):
        """Comma-separated strings become trimmed sets."""

        assert parse_csv(raw) == expected

    def test_parse_csv_should_accept_none(self):
        """A missing value produces an empty set."""

        assert parse_csv(None) == frozenset()

    def test_chunk_text_should_prefer_line_boundary(self):
        """Chunks break at newlines when possible."""

        text = "aaaa\nbbbb\ncccc"

        assert chunk_text(text, 5) == ["aaaa", "bbbb", "cccc"]

    def test_ensure_directory_should_create_missing_directory(self, tmp_path):
        """Missing directories are created on demand."""

        target = tmp_path / "nested" / "dir"

        result = ensure_directory(target)

        assert result == target
        assert result.is_dir()

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("true", True), ("1", True), ("yes", True), ("no", False), ("0", False)],
    )
    def test_coerce_bool_should_convert_common_values(self, value, expected):
        """Common truthy and falsy strings map to booleans."""

        assert coerce_bool(value) is expected

    @pytest.mark.parametrize(
        ("is_dm", "identifier", "expected"),
        [
            (False, "987654321", EXPECTED_SESSION_KEY_CHANNEL),
            (True, "111222333", EXPECTED_SESSION_KEY_DM),
        ],
    )
    def test_build_session_key_should_prefix_conversation_type(
        self, is_dm, identifier, expected
    ):
        """Session keys are namespaced by DM versus channel."""

        assert build_session_key(is_dm, identifier) == expected

    def test_truncate_for_log_should_limit_long_text(self):
        """Long text is shortened before logging."""

        assert truncate_for_log("abcdef", 3) == "abc..."

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("123456789012345678", True),
            ("1234567890123456789", True),
            ("12345", False),
            ("abc", False),
            ("", False),
            (None, False),
        ],
    )
    def test_is_snowflake_should_validate_discord_ids(self, value, expected):
        """Only 17 to 20 digit IDs count as snowflakes."""

        assert is_snowflake(value) is expected

    def test_harden_permissions_should_ignore_missing_path(self, tmp_path):
        """A missing path is reported as not hardened."""

        assert harden_permissions(tmp_path / "missing", is_dir=False) is False

    def test_apply_proxy_env_should_map_uppercase_names(self, monkeypatch):
        """Uppercase proxy names fill both cases and bypass loopback."""

        for name in (
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "NO_PROXY",
            "http_proxy",
            "https_proxy",
            "all_proxy",
            "no_proxy",
        ):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("HTTP_PROXY", "http://proxy:8080")
        monkeypatch.setenv("NO_PROXY", "example.com")

        applied = apply_proxy_env()

        assert applied is True
        assert os.environ["https_proxy"] == "http://proxy:8080"
        no_proxy = os.environ["NO_PROXY"]
        assert "example.com" in no_proxy
        assert "localhost" in no_proxy
        assert "127.0.0.1" in no_proxy
        assert "::1" in no_proxy

    def test_apply_proxy_env_should_return_false_without_proxy(self, monkeypatch):
        """No proxy settings leaves the environment untouched."""

        for name in (
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "http_proxy",
            "https_proxy",
            "all_proxy",
        ):
            monkeypatch.delenv(name, raising=False)

        assert apply_proxy_env() is False

    def test_current_branch_should_return_empty_outside_git(
        self, tmp_path, monkeypatch
    ):
        """A plain directory has no branch."""

        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))

        assert current_branch(tmp_path) == ""

    def test_current_branch_should_return_empty_for_missing_path(self, tmp_path):
        """A missing directory has no branch."""

        assert current_branch(tmp_path / "nope") == ""
