"""Concurrency and per-thread isolation tests."""

import asyncio

import pytest

from opencord.models.response import ExecutionResponse
from opencord.service.discord_service import DiscordService
from opencord.service.message_service import MessageService
from opencord.service.opencode_service import SessionStore

pytestmark = [pytest.mark.unit, pytest.mark.service]


class StubCancellation:
    """Shared cancellation helpers for OpenCode fakes."""

    def __init__(self):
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


class TrackingOpenCode(StubCancellation):
    """Record how many conversations run at the same time."""

    def __init__(self, delay: float = 0.01):
        super().__init__()
        self.delay = delay
        self.active = 0
        self.max_active = 0
        self.keys = []

    async def process(self, key, text):
        self.keys.append(key)
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(self.delay)
        self.active -= 1
        return ExecutionResponse("ses_1", "reply")


class BarrierOpenCode(StubCancellation):
    """Wait until two different conversations have started."""

    def __init__(self):
        super().__init__()
        self.started = 0
        self.ready = asyncio.Event()

    async def process(self, key, text):
        self.started += 1
        if self.started == 2:
            self.ready.set()
        await asyncio.wait_for(self.ready.wait(), timeout=1)
        return ExecutionResponse("ses_1", "reply")


class TestConcurrency:
    """Locks must isolate conversations without blocking unrelated threads."""

    def test_session_store_should_preserve_all_concurrent_writes(self, tmp_path):
        """Concurrent session writes do not overwrite each other."""

        store = SessionStore(tmp_path / "sessions.json")

        async def scenario():
            await asyncio.gather(
                *(store.set(f"key-{index}", f"session-{index}") for index in range(20))
            )
            return await asyncio.gather(
                *(store.get(f"key-{index}") for index in range(20))
            )

        results = asyncio.run(scenario())

        assert results == [f"session-{index}" for index in range(20)]

    def test_same_thread_messages_should_be_serialized(
        self, make_message, fake_sender, logger, config
    ):
        """Two messages in one Discord thread never run at the same time."""

        opencode = TrackingOpenCode()
        service = DiscordService(
            message_service=MessageService(config.gateway.chunk_size, logger),
            opencode_service=opencode,
            sender=fake_sender,
            logger=logger,
        )
        first = make_message(message_id="1", thread_id="thread-1")
        second = make_message(message_id="2", thread_id="thread-1")

        async def scenario():
            await asyncio.gather(
                service.handle_message(first), service.handle_message(second)
            )

        asyncio.run(scenario())

        assert opencode.max_active == 1
        assert len(fake_sender.sent) == 2

    def test_different_threads_should_run_concurrently(
        self, make_message, fake_sender, logger, config
    ):
        """Separate Discord threads are not blocked by each other."""

        opencode = BarrierOpenCode()
        service = DiscordService(
            message_service=MessageService(config.gateway.chunk_size, logger),
            opencode_service=opencode,
            sender=fake_sender,
            logger=logger,
        )
        first = make_message(message_id="1", thread_id="thread-1")
        second = make_message(message_id="2", thread_id="thread-2")

        async def scenario():
            await asyncio.gather(
                service.handle_message(first), service.handle_message(second)
            )

        asyncio.run(scenario())

        assert opencode.started == 2
        assert len(fake_sender.sent) == 2

    def test_message_should_use_thread_id_for_session_key(self, make_message):
        """A thread message is isolated by its thread ID, not its parent channel."""

        message = make_message(thread_id="thread-1")

        assert message.session_key == "ch:thread-1"

    def test_conversation_key_should_use_created_thread(self, sample_message):
        """A channel trigger is keyed by the thread it creates, not the channel."""

        key = DiscordService._conversation_key(sample_message, "thread-9")

        assert key == "ch:thread-9"
        assert key != sample_message.session_key

    def test_conversation_key_should_keep_dm_author(self, dm_message):
        """Direct messages keep their author-scoped key."""

        key = DiscordService._conversation_key(dm_message, dm_message.channel_id)

        assert key == dm_message.session_key
