"""Live activity monitor tests."""

import asyncio

import pytest

from opencord.service.activity_service import ActivityMonitor

pytestmark = [pytest.mark.unit, pytest.mark.service]


def _noop(key, limit):
    return [f"log {index}" for index in range(limit)]


class TestActivityMonitor:
    """Card creation, refresh, and final-state rendering."""

    def test_start_posts_card_and_finish_closes_it(self, fake_sender, logger):
        """A run posts a running card then edits it to done."""

        monitor = ActivityMonitor(
            fake_sender, logger, _noop, refresh_seconds=60, effort="medium"
        )

        async def scenario():
            await monitor.start("1", "ch:1", "hello", "opencode/test")
            await monitor.finish("ch:1", "done", "opencode/test")

        asyncio.run(scenario())

        assert len(fake_sender.cards) == 1
        assert fake_sender.cards[0][1].status == "running"
        assert fake_sender.cards[0][1].effort == "medium"
        assert fake_sender.card_edits[0][2].status == "done"
        assert fake_sender.card_edits[0][2].logs == ("log 0", "log 1", "log 2", "log 3", "log 4")

    def test_activity_feed_replaces_log_tail(self, fake_sender, logger):
        """OpenCode activity lines are used when available."""

        async def feed(key, limit):
            return ["🔧 run tests", "💭 thinking"]

        monitor = ActivityMonitor(
            fake_sender, logger, _noop, refresh_seconds=60, effort="medium",
            get_activity=feed,
        )

        async def scenario():
            await monitor.start("1", "ch:1", "hello", "model")
            await monitor.finish("ch:1", "done", "model")

        asyncio.run(scenario())

        assert fake_sender.card_edits[0][2].logs == ("🔧 run tests", "💭 thinking")

    def test_start_should_not_replay_previous_activity(self, fake_sender, logger):
        """A new card opens empty so the previous run cannot leak into it."""

        async def feed(key, limit):
            return ["🔧 old turn"]

        monitor = ActivityMonitor(
            fake_sender, logger, _noop, refresh_seconds=60, effort="medium",
            get_activity=feed,
        )

        asyncio.run(monitor.start("1", "ch:1", "hello", "model"))

        assert fake_sender.cards[0][1].logs == ()

    def test_finish_cancelled_renders_cancelled_state(self, fake_sender, logger):
        """A cancelled run renders the cancelled card state."""

        monitor = ActivityMonitor(
            fake_sender, logger, _noop, refresh_seconds=60, effort="high"
        )

        async def scenario():
            await monitor.start("1", "ch:1", "hello", "model")
            await monitor.finish("ch:1", "cancelled")

        asyncio.run(scenario())

        assert fake_sender.card_edits[0][2].status == "cancelled"
        assert fake_sender.card_edits[0][2].title == "Activity Cancelled"

    def test_start_should_capture_branch_for_the_card(
        self, fake_sender, logger, monkeypatch
    ):
        """The current git branch is captured and kept on finish."""

        monkeypatch.setattr(
            "opencord.service.activity_service.current_branch",
            lambda directory: "feature/demo",
        )
        monitor = ActivityMonitor(
            fake_sender,
            logger,
            _noop,
            refresh_seconds=60,
            effort="medium",
            working_directory="/repo",
        )

        async def scenario():
            await monitor.start("1", "ch:1", "hello", "model")
            await monitor.finish("ch:1", "done", "model")

        asyncio.run(scenario())

        assert fake_sender.cards[0][1].branch == "feature/demo"
        assert fake_sender.card_edits[0][2].branch == "feature/demo"
