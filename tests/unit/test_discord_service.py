"""Discord interaction orchestration tests."""

import asyncio
from dataclasses import replace

import pytest

from opencord.models.response import ExecutionResponse
from opencord.service.discord_service import DiscordService
from opencord.service.message_service import MessageService
from opencord.common.common_constants import (
    BUSY_REACTION,
    CANCEL_REACTION,
    DONE_REACTION,
    FAILED_REACTION,
    MENTION_REACTION,
    QUEUED_REACTION,
)
from opencord.service.activity_service import ActivityMonitor
from tests.constants.mock_constants import (
    MOCK_PROMPT,
    MOCK_REPLY,
    MOCK_THREAD_ID,
    MOCK_USER_ID,
)
from tests.constants.test_constants import EXPECTED_MODEL_UNAVAILABLE

pytestmark = [pytest.mark.unit, pytest.mark.service]


class FakeOpenCode:
    """Deterministic stand-in for OpenCodeService."""

    def __init__(self, result=None, error=None):
        """Store the response or error to return from ``process``."""

        self.result = result or ExecutionResponse("ses_1", MOCK_REPLY)
        self.error = error
        self.calls = []
        self._cancelled = set()
        self._waiting = set()

    async def mark_waiting(self, key):
        self._waiting.add(key)

    async def is_waiting(self, key):
        return key in self._waiting

    async def clear_cancel(self, key):
        self._cancelled.discard(key)

    async def is_cancelled(self, key):
        return key in self._cancelled

    async def cancel(self, key):
        self._cancelled.add(key)
        return True

    async def process(self, key, text):
        """Record the request and return the configured result."""

        self.calls.append((key, text))
        if self.error:
            raise self.error
        return self.result


class TestDiscordService:
    """Trigger rules and reply dispatch behavior."""

    @staticmethod
    def _activity(logger):
        """Build an activity monitor backed by the fake sender."""

        def no_logs(key, limit):
            return []

        return ActivityMonitor(
            sender=None, logger=logger, get_logs=no_logs,
            refresh_seconds=60, effort="medium",
        )

    @staticmethod
    def _service(
        fake_sender, logger, config, opencode, allowed=frozenset(), activity=None,
        access=None,
    ):
        """Build a service with injected fakes."""

        if activity is not None:
            activity._sender = fake_sender
        return DiscordService(
            message_service=MessageService(config.gateway.chunk_size, logger),
            opencode_service=opencode,
            sender=fake_sender,
            logger=logger,
            allowed_users=allowed,
            activity=activity,
            access=access,
        )

    def test_handle_message_should_react_and_manage_activity(
        self, sample_message, fake_sender, logger, config
    ):
        """A mention adds a reaction, posts a card, and closes it when done."""

        activity = self._activity(logger)
        opencode = FakeOpenCode()
        service = self._service(
            fake_sender, logger, config, opencode, activity=activity
        )

        asyncio.run(service.handle_message(sample_message))

        assert fake_sender.reactions[0][2] == MENTION_REACTION
        assert fake_sender.reactions[1][2] == DONE_REACTION
        assert MENTION_REACTION in {item[2] for item in fake_sender.removed_reactions}
        assert len(fake_sender.cards) == 1
        assert fake_sender.cards[0][1].prompt == "hey"
        assert "Discord" in opencode.calls[0][1]
        assert fake_sender.card_edits[0][2].status == "done"

    def test_handle_message_should_mark_cancelled_run(
        self, sample_message, fake_sender, logger, config
    ):
        """A cancelled run closes the card as cancelled."""

        activity = self._activity(logger)
        opencode = FakeOpenCode()
        gate = asyncio.Event()

        async def slow_process(key, text):
            await gate.wait()
            return opencode.result

        opencode.process = slow_process
        service = self._service(
            fake_sender, logger, config, opencode, activity=activity
        )

        async def scenario():
            task = asyncio.create_task(service.handle_message(sample_message))
            await asyncio.sleep(0)
            await service.request_cancel(f"ch:{MOCK_THREAD_ID}")
            gate.set()
            await task

        asyncio.run(scenario())

        assert fake_sender.card_edits[0][2].status == "cancelled"
        assert CANCEL_REACTION in {item[2] for item in fake_sender.reactions}
        assert MENTION_REACTION in {item[2] for item in fake_sender.removed_reactions}

    def test_cancel_should_not_affect_other_threads(
        self, make_message, fake_sender, logger, config
    ):
        """Cancelling one thread leaves a different thread's run active."""

        activity = self._activity(logger)
        first = make_message(message_id="1", thread_id="thread-a")
        second = make_message(message_id="2", thread_id="thread-b")
        opencode = FakeOpenCode()
        gates = {first.session_key: asyncio.Event(), second.session_key: asyncio.Event()}

        async def gated_process(key, text):
            await gates[key].wait()
            return opencode.result

        opencode.process = gated_process
        service = self._service(
            fake_sender, logger, config, opencode, activity=activity
        )

        async def scenario():
            tasks = [
                asyncio.create_task(service.handle_message(first)),
                asyncio.create_task(service.handle_message(second)),
            ]
            await asyncio.sleep(0)
            await service.request_cancel(first.session_key)
            gates[first.session_key].set()
            gates[second.session_key].set()
            await asyncio.gather(*tasks)

        asyncio.run(scenario())

        edits = {edit[2].key: edit[2].status for edit in fake_sender.card_edits}
        assert edits[first.session_key] == "cancelled"
        assert edits[second.session_key] == "done"

    def test_handle_message_should_reply_when_bot_is_mentioned(
        self, sample_message, fake_sender, logger, config
    ):
        """A mentioned guild message sends a prompt and returns the reply."""

        opencode = FakeOpenCode()
        service = self._service(fake_sender, logger, config, opencode)

        asyncio.run(service.handle_message(sample_message))

        assert fake_sender.sent == [(MOCK_THREAD_ID, MOCK_REPLY)]
        assert fake_sender.threads == [
            (sample_message.channel_id, sample_message.message_id, "Topic : hey")
        ]
        assert len(opencode.calls) == 1
        assert opencode.calls[0][0] == f"ch:{MOCK_THREAD_ID}"
        assert "Discord" in opencode.calls[0][1]
        assert "hey" in opencode.calls[0][1]

    def test_handle_message_should_reuse_existing_thread(
        self, make_message, fake_sender, logger, config
    ):
        """A message already in a thread is answered in that same thread."""

        message = make_message(thread_id="888999000")
        opencode = FakeOpenCode()
        service = self._service(fake_sender, logger, config, opencode)

        asyncio.run(service.handle_message(message))

        assert fake_sender.threads == []
        assert fake_sender.sent == [("888999000", MOCK_REPLY)]
        assert opencode.calls[0][1] == "hello bridge"

    def test_handle_message_should_reply_in_dm_channel(
        self, dm_message, fake_sender, logger, config
    ):
        """Direct messages have no threads and are answered in place."""

        service = self._service(fake_sender, logger, config, FakeOpenCode())

        asyncio.run(service.handle_message(dm_message))

        assert fake_sender.threads == []
        assert fake_sender.sent == [(dm_message.channel_id, MOCK_REPLY)]

    def test_handle_message_should_ignore_guild_message_without_mention(
        self, sample_message, fake_sender, logger, config
    ):
        """Plain guild messages never trigger an OpenCode run."""

        message = replace(sample_message, mentions_bot=False)
        service = self._service(fake_sender, logger, config, FakeOpenCode())

        asyncio.run(service.handle_message(message))

        assert fake_sender.sent == []

    def test_handle_message_should_reply_to_dm_without_mention(
        self, dm_message, fake_sender, logger, config
    ):
        """Direct messages are handled without an explicit mention."""

        opencode = FakeOpenCode()
        service = self._service(fake_sender, logger, config, opencode)

        asyncio.run(service.handle_message(dm_message))

        assert len(fake_sender.sent) == 1
        assert opencode.calls[0][0] == dm_message.session_key
        assert opencode.calls[0][1] == MOCK_PROMPT

    def test_handle_message_should_ignore_users_outside_allow_list(
        self, sample_message, fake_sender, logger, config
    ):
        """An allow-list blocks users who are not listed."""

        service = self._service(
            fake_sender,
            logger,
            config,
            FakeOpenCode(),
            allowed=frozenset({"999"}),
        )

        asyncio.run(service.handle_message(sample_message))

        assert fake_sender.sent == []

    def test_handle_message_should_allow_users_inside_allow_list(
        self, sample_message, fake_sender, logger, config
    ):
        """An allow-list still admits listed users."""

        service = self._service(
            fake_sender,
            logger,
            config,
            FakeOpenCode(),
            allowed=frozenset({MOCK_USER_ID}),
        )

        asyncio.run(service.handle_message(sample_message))

        assert len(fake_sender.sent) == 1

    def test_handle_message_should_use_injected_access_service(
        self, sample_message, fake_sender, logger, config, tmp_path
    ):
        """A stored allowlist wins over the static configuration list."""

        from opencord.service.access_service import AccessService
        from opencord.service.state_store import StateStore

        store = StateStore(
            path=tmp_path / "state.json", legacy_sessions_path=None
        )
        asyncio.run(store.set_section("allowed_users", ["999"]))
        access = AccessService(store=store)

        service = self._service(
            fake_sender,
            logger,
            config,
            FakeOpenCode(),
            allowed=frozenset({MOCK_USER_ID}),
            access=access,
        )

        asyncio.run(service.handle_message(sample_message))

        assert fake_sender.sent == []

    def test_handle_message_should_allow_when_access_list_is_empty(
        self, sample_message, fake_sender, logger, config, tmp_path
    ):
        """An empty stored list and fallback keeps the bot open."""

        from opencord.service.access_service import AccessService
        from opencord.service.state_store import StateStore

        store = StateStore(
            path=tmp_path / "state.json", legacy_sessions_path=None
        )

        service = self._service(
            fake_sender,
            logger,
            config,
            FakeOpenCode(),
            access=AccessService(store=store),
        )

        asyncio.run(service.handle_message(sample_message))

        assert len(fake_sender.sent) == 1

    def test_handle_message_should_ignore_empty_prompt(
        self, make_message, fake_sender, logger, config
    ):
        """A mention with no other text does not start a session."""

        message = make_message(content="<@123456789>")
        opencode = FakeOpenCode()
        service = self._service(fake_sender, logger, config, opencode)

        asyncio.run(service.handle_message(message))

        assert opencode.calls == []
        assert fake_sender.sent == []

    def test_handle_message_should_send_error_message_when_processing_fails(
        self, sample_message, fake_sender, logger, config
    ):
        """Processing failures produce a safe Discord error message."""

        service = self._service(
            fake_sender, logger, config, FakeOpenCode(error=RuntimeError("boom"))
        )

        asyncio.run(service.handle_message(sample_message))

        assert fake_sender.sent[0][1] == EXPECTED_MODEL_UNAVAILABLE
        assert MENTION_REACTION in {item[2] for item in fake_sender.removed_reactions}

    def test_handle_message_should_chunk_long_replies(
        self, sample_message, fake_sender, logger, config
    ):
        """Long responses are split into multiple Discord messages."""

        long_reply = "line\n" * 1000
        service = self._service(
            fake_sender,
            logger,
            config,
            FakeOpenCode(result=ExecutionResponse("ses_1", long_reply)),
        )

        asyncio.run(service.handle_message(sample_message))

        assert len(fake_sender.sent) > 1

    def test_handle_message_should_mark_queued_run(
        self, make_message, fake_sender, logger, config
    ):
        """A message that waits on a busy thread shows the queued reaction."""

        opencode = FakeOpenCode()
        gate = asyncio.Event()
        calls = {"count": 0}

        async def gated_process(key, text):
            calls["count"] += 1
            if calls["count"] == 1:
                await gate.wait()
            return opencode.result

        opencode.process = gated_process
        service = self._service(fake_sender, logger, config, opencode)
        first = make_message(message_id="1", thread_id="thread-q")
        second = make_message(message_id="2", thread_id="thread-q")

        async def scenario():
            task_one = asyncio.create_task(service.handle_message(first))
            await asyncio.sleep(0)
            task_two = asyncio.create_task(service.handle_message(second))
            await asyncio.sleep(0)
            gate.set()
            await asyncio.gather(task_one, task_two)

        asyncio.run(scenario())

        added = {item[2] for item in fake_sender.reactions}
        removed = {item[2] for item in fake_sender.removed_reactions}
        assert QUEUED_REACTION in added
        assert QUEUED_REACTION in removed

    def test_handle_message_should_mark_waiting_run(
        self, sample_message, fake_sender, logger, config
    ):
        """A run the user paused shows the busy reaction instead of done."""

        opencode = FakeOpenCode()
        gate = asyncio.Event()

        async def slow_process(key, text):
            await gate.wait()
            return opencode.result

        opencode.process = slow_process
        service = self._service(fake_sender, logger, config, opencode)

        async def scenario():
            task = asyncio.create_task(service.handle_message(sample_message))
            await asyncio.sleep(0)
            await service.request_wait(f"ch:{MOCK_THREAD_ID}")
            gate.set()
            await task

        asyncio.run(scenario())

        added = {item[2] for item in fake_sender.reactions}
        assert BUSY_REACTION in added
        assert DONE_REACTION not in added

    def test_handle_message_should_mark_failed_run(
        self, sample_message, fake_sender, logger, config
    ):
        """A failed response shows the failed reaction instead of done."""

        service = self._service(
            fake_sender,
            logger,
            config,
            FakeOpenCode(
                result=ExecutionResponse("ses_1", "boom", failed=True)
            ),
        )

        asyncio.run(service.handle_message(sample_message))

        added = {item[2] for item in fake_sender.reactions}
        assert FAILED_REACTION in added
        assert DONE_REACTION not in added

    def test_handle_message_should_mark_failed_exception(
        self, sample_message, fake_sender, logger, config
    ):
        """An exception during processing shows the failed reaction."""

        service = self._service(
            fake_sender, logger, config, FakeOpenCode(error=RuntimeError("boom"))
        )

        asyncio.run(service.handle_message(sample_message))

        added = {item[2] for item in fake_sender.reactions}
        assert FAILED_REACTION in added

    def test_handle_message_should_append_usage_footer(
        self, sample_message, fake_sender, logger, config
    ):
        """Token and cost values are appended to the reply."""

        result = ExecutionResponse(
            "ses_1",
            MOCK_REPLY,
            input_tokens=120,
            output_tokens=45,
            cost=0.0012,
        )
        service = self._service(
            fake_sender, logger, config, FakeOpenCode(result=result)
        )

        asyncio.run(service.handle_message(sample_message))

        assert "120 in" in fake_sender.sent[-1][1]
        assert "45 out" in fake_sender.sent[-1][1]
