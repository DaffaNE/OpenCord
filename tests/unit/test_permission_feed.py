"""Permission prompt parsing tests."""

import pytest

from opencord.common.permission_feed import parse_permission

pytestmark = [pytest.mark.unit]


class TestPermissionFeed:
    """Pending permission requests become card prompts."""

    def test_parse_permission_should_build_choices(self):
        """The first request yields three selectable decisions."""

        data = [
            {
                "id": "perm_1",
                "sessionID": "ses_1",
                "action": "bash",
                "resources": ["pytest -q"],
                "message": "run tests",
            }
        ]

        prompt = parse_permission(data)

        assert prompt is not None
        assert prompt.request_id == "perm_1"
        assert prompt.summary == "bash: pytest -q"
        assert [choice.decision for choice in prompt.choices] == [
            "once", "always", "reject"
        ]

    def test_parse_permission_should_support_wrapped_response(self):
        """Wrapped permission list responses are accepted."""

        prompt = parse_permission({"data": [{"id": "p1", "action": "edit"}]})

        assert prompt is not None
        assert prompt.request_id == "p1"

    def test_parse_permission_should_return_none_when_empty(self):
        """No pending requests produce no prompt."""

        assert parse_permission([]) is None
