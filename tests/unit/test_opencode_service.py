"""OpenCode execution orchestration tests."""

import asyncio
from dataclasses import replace

import pytest

from opencord.common.exceptions import ExecutionError
from opencord.models.response import ExecutionResult
from opencord.service.opencode_service import OpenCodeService, SessionStore
from tests.constants.mock_constants import MOCK_REPLY, MOCK_SESSION_ID
from tests.constants.test_constants import (
    EXPECTED_FALLBACK_LABEL,
    EXPECTED_FALLBACK_TEXT,
)

pytestmark = [pytest.mark.unit, pytest.mark.service]


class TestOpenCodeService:
    """Session management, polling, and model fallback behavior."""

    @staticmethod
    def _service(config, executor, logger, tmp_path, **overrides):
        """Build a service with a temporary session store."""

        settings = replace(config.opencode, **overrides)
        return OpenCodeService(
            executor, settings, logger, SessionStore(tmp_path / "sessions.json")
        )

    def test_process_should_create_session_and_return_reply(
        self, config, fake_executor, logger, tmp_path, make_execution_result,
        make_session_messages,
    ):
        """A new conversation creates a primary session and returns its reply."""

        fake_executor.queue(
            "POST",
            make_execution_result({"id": MOCK_SESSION_ID}),
            make_execution_result({"id": "msg_user"}),
        )
        fake_executor.queue("GET", make_session_messages(MOCK_REPLY))
        service = self._service(config, fake_executor, logger, tmp_path)

        response = asyncio.run(service.process("ch:1", "hello"))

        assert response.text == MOCK_REPLY
        assert response.failed is False
        assert response.session_id == MOCK_SESSION_ID

    def test_process_should_reuse_existing_session(
        self, config, fake_executor, logger, tmp_path, make_execution_result,
        make_session_messages,
    ):
        """A stored session is reused instead of creating a new one."""

        store = SessionStore(tmp_path / "sessions.json")
        asyncio.run(store.set("ch:1", MOCK_SESSION_ID))
        fake_executor.queue("POST", make_execution_result({"id": "msg_user"}))
        fake_executor.queue("GET", make_session_messages(MOCK_REPLY))
        service = OpenCodeService(fake_executor, config.opencode, logger, store)

        response = asyncio.run(service.process("ch:1", "hello"))

        assert response.session_id == MOCK_SESSION_ID
        assert [call[0] for call in fake_executor.calls] == ["POST", "GET"]

    def test_process_should_use_fallback_when_primary_run_fails(
        self, config, fake_executor, logger, tmp_path, make_execution_result,
        make_session_messages,
    ):
        """A failed primary turn switches to the fallback model."""

        fallback_session = "ses_fallback"
        fake_executor.queue(
            "POST",
            make_execution_result({"id": MOCK_SESSION_ID}),
            make_execution_result({"id": "msg_user"}),
            make_execution_result({"id": fallback_session}),
            make_execution_result({"id": "msg_fallback"}),
        )
        fake_executor.queue(
            "GET",
            make_session_messages(reply="", failed=True),
            make_session_messages(MOCK_REPLY, message_id="msg_fallback"),
        )
        service = self._service(config, fake_executor, logger, tmp_path)

        response = asyncio.run(service.process("ch:1", "hello"))

        assert response.text == MOCK_REPLY
        assert response.model_used == EXPECTED_FALLBACK_LABEL
        assert response.session_id == fallback_session

    def test_process_should_fall_back_when_primary_prompt_fails(
        self, config, fake_executor, logger, tmp_path, make_execution_result,
        make_session_messages,
    ):
        """A failed prompt request also triggers the fallback model."""

        fake_executor.queue(
            "POST",
            make_execution_result({"id": MOCK_SESSION_ID}),
            ExecutionResult(success=False, error="bad prompt"),
            make_execution_result({"id": "ses_fallback"}),
            make_execution_result({"id": "msg_fallback"}),
        )
        fake_executor.queue(
            "GET", make_session_messages(MOCK_REPLY, message_id="msg_fallback")
        )
        service = self._service(config, fake_executor, logger, tmp_path)

        response = asyncio.run(service.process("ch:1", "hello"))

        assert response.text == MOCK_REPLY
        assert response.model_used == EXPECTED_FALLBACK_LABEL

    def test_process_should_use_fallback_text_when_run_fails_without_reply(
        self, config, fake_executor, logger, tmp_path, make_execution_result,
        make_session_messages,
    ):
        """A failed turn with no assistant text yields a readable fallback."""

        fake_executor.queue(
            "POST",
            make_execution_result({"id": MOCK_SESSION_ID}),
            make_execution_result({"id": "ses_fallback"}),
            make_execution_result({"id": "msg_fallback"}),
        )
        fake_executor.queue(
            "GET",
            make_session_messages(reply="", failed=True, message_id="msg_fallback"),
        )
        service = self._service(
            config, fake_executor, logger, tmp_path, timeout=0.05
        )

        response = asyncio.run(service.process("ch:1", "hello"))

        assert response.failed is True
        assert response.text == EXPECTED_FALLBACK_TEXT
        assert "(No text reply.)" not in response.text

    def test_process_should_create_new_session_when_persistence_disabled(
        self, config, fake_executor, logger, tmp_path, make_execution_result,
        make_session_messages,
    ):
        """Disabling persistence forces a fresh session every turn."""

        fake_executor.queue(
            "POST",
            make_execution_result({"id": MOCK_SESSION_ID}),
            make_execution_result({"id": "msg_user"}),
        )
        fake_executor.queue("GET", make_session_messages(MOCK_REPLY))
        service = self._service(
            config, fake_executor, logger, tmp_path, session_persistence=False
        )

        response = asyncio.run(service.process("ch:1", "hello"))

        assert response.session_id == MOCK_SESSION_ID

    def test_recent_activity_should_keep_only_current_turn(
        self, config, fake_executor, logger, tmp_path, make_execution_result
    ):
        """Tool lines from earlier turns are not returned for a new turn."""

        store = SessionStore(tmp_path / "sessions.json")
        asyncio.run(store.set("ch:1", MOCK_SESSION_ID))
        fake_executor.queue(
            "GET",
            make_execution_result(
                [
                    {"id": "idle-2", "type": "idle"},
                    {
                        "id": "assistant-2",
                        "type": "assistant",
                        "content": [
                            {
                                "type": "tool-call",
                                "tool": "bash",
                                "title": "run tests",
                                "state": {"status": "running"},
                            }
                        ],
                    },
                    {"id": "user-2", "type": "user", "text": "second"},
                    {
                        "id": "assistant-1",
                        "type": "assistant",
                        "content": [{"type": "text", "text": "old turn"}],
                    },
                    {"id": "user-1", "type": "user", "text": "first"},
                ]
            ),
        )
        service = OpenCodeService(fake_executor, config.opencode, logger, store)

        lines = asyncio.run(service.recent_activity("ch:1"))

        assert lines == ["🔧 run tests [running]"]

    def test_recent_activity_should_be_empty_before_first_prompt(
        self, config, fake_executor, logger, tmp_path, make_execution_result
    ):
        """A session with no user prompt yields no activity lines."""

        store = SessionStore(tmp_path / "sessions.json")
        asyncio.run(store.set("ch:1", MOCK_SESSION_ID))
        fake_executor.queue(
            "GET",
            make_execution_result(
                [
                    {
                        "id": "assistant-1",
                        "type": "assistant",
                        "content": [{"type": "text", "text": "orphan"}],
                    }
                ]
            ),
        )
        service = OpenCodeService(fake_executor, config.opencode, logger, store)

        assert asyncio.run(service.recent_activity("ch:1")) == []

    def test_wait_reply_should_raise_when_timeout_reaches_zero(
        self, config, fake_executor, logger, tmp_path
    ):
        """A zero timeout stops polling and raises a service error."""

        service = self._service(config, fake_executor, logger, tmp_path, timeout=0)

        with pytest.raises(ExecutionError):
            asyncio.run(service._wait_reply("ses_1", "msg_1"))

    def test_extract_reply_should_mark_error_assistant_as_failed(self):
        """An assistant error result sets the failed flag."""

        messages = [
            {
                "type": "assistant",
                "content": [{"type": "text", "text": "partial"}],
                "finish": "error",
            }
        ]

        text, failed, usage = OpenCodeService._extract_reply(messages, {})

        assert text == "partial"
        assert failed is True
        assert usage == (0, 0, 0.0)

    def test_extract_reply_should_sum_tokens_and_cost(self):
        """Token counts and cost are summed across the current turn."""

        messages = [
            {
                "type": "assistant",
                "content": [{"type": "text", "text": "done"}],
                "tokens": {"input": 120, "output": 45},
                "cost": 0.0012,
            },
            {
                "type": "assistant",
                "content": [{"type": "text", "text": "more"}],
                "tokens": {"input": 80, "output": 5},
                "cost": 0.0008,
            },
        ]
        idle = {"type": "idle", "outcome": "succeeded", "cost": 0.0001}

        text, failed, usage = OpenCodeService._extract_reply(messages, idle)

        assert text == "done\n\nmore"
        assert failed is False
        assert usage == (200, 50, 0.0021)

    def test_extract_reply_should_tolerate_missing_usage(self):
        """Missing token fields yield zero usage instead of failing."""

        messages = [
            {
                "type": "assistant",
                "content": [{"type": "text", "text": "ok"}],
                "tokens": {"input": "n/a"},
            }
        ]

        _, _, usage = OpenCodeService._extract_reply(messages, {"type": "idle"})

        assert usage == (0, 0, 0.0)

    def test_extract_reply_should_not_double_count_idle_record(self):
        """The idle record is counted once even when it is in the turn list."""

        idle = {"type": "idle", "outcome": "succeeded", "cost": 0.0005}
        messages = [
            {
                "type": "assistant",
                "content": [{"type": "text", "text": "done"}],
                "tokens": {"input": 10, "output": 3},
                "cost": 0.0002,
            },
            idle,
        ]

        _, _, usage = OpenCodeService._extract_reply(messages, idle)

        assert usage == (10, 3, 0.0007)

    def test_process_should_return_placeholder_when_fallback_fails(
        self, config, fake_executor, logger, tmp_path, make_execution_result
    ):
        """A total failure returns a readable placeholder."""

        fake_executor.queue(
            "POST",
            make_execution_result({"id": MOCK_SESSION_ID}),
            ExecutionResult(success=False, error="bad prompt"),
            make_execution_result({"id": "ses_fallback"}),
            ExecutionResult(success=False, error="also bad"),
        )
        service = self._service(config, fake_executor, logger, tmp_path)

        response = asyncio.run(service.process("ch:1", "hello"))

        assert response.failed is True
        assert response.text == EXPECTED_FALLBACK_TEXT
