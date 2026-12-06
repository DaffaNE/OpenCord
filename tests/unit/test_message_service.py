"""Message normalization and response formatting tests."""

import pytest

from opencord.service.message_service import MessageService
from tests.constants.mock_constants import LONG_TEXT
from tests.constants.test_constants import EXPECTED_MODEL_UNAVAILABLE, EXPECTED_NO_REPLY

pytestmark = [pytest.mark.unit, pytest.mark.service]


class TestMessageService:
    """Formatting rules applied between Discord and OpenCode."""

    def test_normalize_should_remove_bot_mention(self, sample_message, logger):
        """Bot mentions are stripped from the prompt text."""

        service = MessageService(100, logger)

        assert service.normalize(sample_message) == "hey"

    def test_normalize_should_preserve_text_when_no_bot_id(self, make_message, logger):
        """Messages without a bot ID keep their original content."""

        message = make_message(content="plain text", bot_id="")
        service = MessageService(100, logger)

        assert service.normalize(message) == "plain text"

    @pytest.mark.parametrize("text", ["", "   ", "\n\t"])
    def test_format_response_should_use_placeholder_for_empty_text(
        self, logger, text
    ):
        """Blank replies are replaced with a readable placeholder."""

        service = MessageService(100, logger)

        assert service.format_response(text) == EXPECTED_NO_REPLY

    @pytest.mark.parametrize("size", [20, 100, 500])
    def test_chunk_should_split_long_text_within_requested_size(
        self, logger, size
    ):
        """Every chunk respects the configured Discord size limit."""

        service = MessageService(size, logger)

        chunks = service.chunk(LONG_TEXT)

        assert len(chunks) > 1
        assert all(len(chunk) <= size for chunk in chunks)

    def test_chunk_should_reject_non_positive_size(self, logger):
        """A non-positive chunk size is a programming error."""

        service = MessageService(0, logger)

        with pytest.raises(ValueError):
            service.chunk("text")

    def test_with_discord_context_should_mention_discord_rules(self, logger):
        """The prompt tells the model to use plain Discord Markdown."""

        service = MessageService(100, logger)

        result = service.with_discord_context("hello")

        assert "```text" in result
        assert "no table" in result
        assert "**bold**" in result
        assert "||spoiler||" in result

    def test_with_discord_context_should_include_thread_history(self, logger):
        """Prior thread messages are passed to the model as context."""

        service = MessageService(100, logger)

        result = service.with_discord_context(
            "current", ("alice: earlier", "bob: reply")
        )

        assert "Previous thread messages:" in result
        assert "alice: earlier" in result
        assert "bob: reply" in result
        assert result.endswith("current")

    def test_thread_name_should_use_topic_prefix(self, logger):
        """Thread titles start with the Topic prefix."""

        service = MessageService(100, logger)

        assert service.thread_name("hello world") == "Topic : hello world"

    def test_thread_name_should_respect_length_limit(self, logger):
        """The Topic prefix is included in the Discord length limit."""

        service = MessageService(100, logger)

        result = service.thread_name("x" * 500)

        assert result.startswith("Topic : ")
        assert len(result) == 100

    def test_format_error_should_use_persona_fallback(self, logger):
        """Errors sent to Discord use a friendly persona fallback."""

        service = MessageService(100, logger)

        assert service.format_error(ValueError("bad")) == EXPECTED_MODEL_UNAVAILABLE
