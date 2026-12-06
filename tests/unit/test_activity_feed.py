"""OpenCode activity extraction tests."""

import pytest

from opencord.common.activity_feed import extract_activity

pytestmark = [pytest.mark.unit]


class TestActivityFeed:
    """Tool calls and reasoning become short one-line entries."""

    def test_extract_activity_should_read_tool_call_headers(self):
        """Only the tool-call title is kept, not raw arguments."""

        messages = [
            {
                "type": "assistant",
                "content": [
                    {
                        "type": "tool-call",
                        "tool": "bash",
                        "title": "run tests",
                        "state": {"status": "running"},
                        "input": {"command": "pytest -q" * 100},
                    }
                ],
            }
        ]

        lines = extract_activity(messages)

        assert lines == ["🔧 run tests [running]"]

    def test_extract_activity_should_include_thinking(self):
        """Reasoning parts are collapsed to a single line."""

        messages = [
            {
                "type": "assistant",
                "content": [
                    {"type": "reasoning", "text": "checking\n the code\n first"}
                ],
            }
        ]

        assert extract_activity(messages) == ["💭 checking the code first"]

    def test_extract_activity_should_limit_lines(self):
        """At most the requested number of lines are returned."""

        messages = [
            {
                "type": "assistant",
                "content": [
                    {"type": "text", "text": str(index)} for index in range(10)
                ],
            }
        ]

        assert len(extract_activity(messages, limit=5)) == 5

    def test_extract_activity_should_ignore_non_assistant_messages(self):
        """User and idle messages do not appear in the feed."""

        messages = [
            {"type": "user", "content": [{"type": "text", "text": "hello"}]},
            {"type": "idle"},
        ]

        assert extract_activity(messages) == []
